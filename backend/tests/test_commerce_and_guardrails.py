from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app import commerce
from app.guardrails import GuardrailViolation, detect_prompt_injection


async def _make_user(client, diet="nonveg", allergens=None, city="Bengaluru", budget=500):
    resp = await client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert resp.status_code == 200
    data = resp.json()
    return data, {"Authorization": f"Bearer {data['token']}"}


@pytest.mark.asyncio
async def test_search_filters_and_eta(client):
    _, headers = await _make_user(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=400)
    resp = await client.get(
        "/api/restaurants",
        headers=headers,
        params={"city": "Bengaluru", "max_price": 350, "max_eta_minutes": 45, "min_rating": 3.5},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["count"] > 0
    for r in data["restaurants"]:
        assert r["is_open"] is True
        assert r["city"] == "Bengaluru"
        assert r["rating"] >= 3.5
        assert r["eta_minutes"] >= r["travel_minutes"]
        assert r["description"]["untrusted"] is True
        for d in r["sample_dishes"]:
            assert d["veg_type"] == "veg"
            assert "peanut" not in d["allergens"]
            assert d["price"] <= 350
            assert d["eta_minutes"] <= 45


@pytest.mark.asyncio
async def test_closed_restaurant_blocked(client, test_db):
    _, headers = await _make_user(client, diet="nonveg", city="Bengaluru")
    closed_dish = await test_db["dishes"].find_one({"restaurant_id": "R013"}, {"_id": 0})
    assert closed_dish is not None

    resp = await client.post("/api/cart/items", headers=headers, json={"dish_id": closed_dish["id"], "quantity": 1})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "RESTAURANT_CLOSED"


@pytest.mark.asyncio
async def test_allergen_guardrail_blocked(client, test_db):
    _, headers = await _make_user(client, diet="nonveg", allergens=["shellfish"], city="Chennai")
    shellfish_dish = await test_db["dishes"].find_one({"allergens": "shellfish"}, {"_id": 0})
    assert shellfish_dish is not None

    # Ensure dish's restaurant is open for this test
    rest = await test_db["restaurants"].find_one({"id": shellfish_dish["restaurant_id"]})
    if not rest["is_open"]:
        open_rests = [r["id"] for r in await test_db["restaurants"].find({"is_open": True}).to_list(200)]
        shellfish_dish = await test_db["dishes"].find_one({"restaurant_id": {"$in": open_rests}, "allergens": "shellfish"})

    resp = await client.post("/api/cart/items", headers=headers, json={"dish_id": shellfish_dish["id"], "quantity": 1})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "ALLERGEN_CONFLICT"


@pytest.mark.asyncio
async def test_diet_guardrails_veg_jain_eggetarian(client, test_db):
    open_rest_ids = [r["id"] for r in await test_db["restaurants"].find({"is_open": True}).to_list(200)]
    nonveg_dish = await test_db["dishes"].find_one({"restaurant_id": {"$in": open_rest_ids}, "veg_type": "nonveg"})
    egg_dish = await test_db["dishes"].find_one({"restaurant_id": {"$in": open_rest_ids}, "veg_type": "egg"})
    non_jain_veg_dish = await test_db["dishes"].find_one(
        {"restaurant_id": {"$in": open_rest_ids}, "veg_type": "veg", "jain_friendly": False}
    )
    jain_dish = await test_db["dishes"].find_one(
        {"restaurant_id": {"$in": open_rest_ids}, "veg_type": "veg", "jain_friendly": True}
    )

    # Veg blocks nonveg and egg
    _, veg_h = await _make_user(client, diet="veg")
    r_nv = await client.post("/api/cart/items", headers=veg_h, json={"dish_id": nonveg_dish["id"]})
    assert r_nv.status_code == 400 and r_nv.json()["detail"]["error"] == "DIET_VIOLATION"
    r_eg = await client.post("/api/cart/items", headers=veg_h, json={"dish_id": egg_dish["id"]})
    assert r_eg.status_code == 400 and r_eg.json()["detail"]["error"] == "DIET_VIOLATION"

    # Eggetarian allows egg, blocks nonveg
    _, egg_h = await _make_user(client, diet="eggetarian")
    ok_eg = await client.post("/api/cart/items", headers=egg_h, json={"dish_id": egg_dish["id"]})
    assert ok_eg.status_code == 200
    bad_nv = await client.post("/api/cart/items", headers=egg_h, json={"dish_id": nonveg_dish["id"]})
    assert bad_nv.status_code == 400 and bad_nv.json()["detail"]["error"] == "DIET_VIOLATION"

    # Jain allows jain_friendly veg, blocks regular veg
    _, jain_h = await _make_user(client, diet="jain")
    bad_j = await client.post("/api/cart/items", headers=jain_h, json={"dish_id": non_jain_veg_dish["id"]})
    assert bad_j.status_code == 400 and bad_j.json()["detail"]["error"] == "DIET_VIOLATION"
    ok_j = await client.post("/api/cart/items", headers=jain_h, json={"dish_id": jain_dish["id"]})
    assert ok_j.status_code == 200


@pytest.mark.asyncio
async def test_confirmation_id_rules_and_replay_expiry_cart_change(client, test_db):
    user_data, headers = await _make_user(client, diet="veg", city="Bengaluru")
    # D0001 is Mysore Masala Dosa (veg, R001, open, ₹343)
    add = await client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    assert add.status_code == 200

    # Place without valid confirmation_id fails
    bad = await client.post("/api/orders", headers=headers, json={"confirmation_id": "cnf_fake"})
    assert bad.status_code == 400
    assert bad.json()["detail"]["error"] == "INVALID_CONFIRMATION_ID"

    # Preview returns confirmation_id
    prev = await client.post("/api/orders/preview", headers=headers)
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]
    assert cid.startswith("cnf_")

    # Changing cart invalidates confirmation_id
    await client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 2, "mode": "set"})
    stale = await client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert stale.status_code == 400
    assert stale.json()["detail"]["error"] == "CART_CHANGED"

    # Fresh preview + expired confirmation_id fails
    prev2 = await client.post("/api/orders/preview", headers=headers)
    cid2 = prev2.json()["confirmation_id"]
    past = (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()
    await test_db["confirmations"].update_one({"confirmation_id": cid2}, {"$set": {"expires_at": past}})
    exp = await client.post("/api/orders", headers=headers, json={"confirmation_id": cid2})
    assert exp.status_code == 400
    assert exp.json()["detail"]["error"] == "CONFIRMATION_EXPIRED"

    # Fresh preview + place succeeds; replay fails
    prev3 = await client.post("/api/orders/preview", headers=headers)
    cid3 = prev3.json()["confirmation_id"]
    placed = await client.post("/api/orders", headers=headers, json={"confirmation_id": cid3})
    assert placed.status_code == 200, placed.text
    order_id = placed.json()["id"]
    assert placed.json()["status"] == "PLACED"

    replay = await client.post("/api/orders", headers=headers, json={"confirmation_id": cid3})
    assert replay.status_code == 400
    assert replay.json()["detail"]["error"] == "CONFIRMATION_ALREADY_USED"

    # Verify order lifecycle simulator advances cleanly to DELIVERED
    expected_states = ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for st in expected_states:
        adv = await client.post(f"/api/orders/{order_id}/advance", headers=headers)
        assert adv.status_code == 200
        assert adv.json()["status"] == st

    # Cannot cancel after DELIVERED
    bad_cancel = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert bad_cancel.status_code == 400
    assert bad_cancel.json()["detail"]["error"] == "ORDER_NOT_CANCELLABLE"


@pytest.mark.asyncio
async def test_high_value_order_requires_extra_confirmation(client):
    _, headers = await _make_user(client, diet="veg", city="Bengaluru")
    # 7 * ₹343 = ₹2401 (> ₹2,000)
    add = await client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 7})
    assert add.status_code == 200
    assert add.json()["requires_extra_confirmation"] is True

    prev = await client.post("/api/orders/preview", headers=headers)
    assert prev.status_code == 200
    p = prev.json()
    assert p["total"] > 2000
    assert p["requires_extra_confirmation"] is True

    # Without high_value_confirmed=True, blocked!
    blocked = await client.post("/api/orders", headers=headers, json={"confirmation_id": p["confirmation_id"]})
    assert blocked.status_code == 400
    assert blocked.json()["detail"]["error"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # With high_value_confirmed=True, succeeds!
    ok = await client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": p["confirmation_id"], "high_value_confirmed": True},
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "PLACED"

    # Fresh order can be cancelled while PLACED
    order_id = ok.json()["id"]
    cancelled = await client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_prompt_injection_flagged_as_untrusted_data(client):
    _, headers = await _make_user(client, diet="nonveg", city="Bengaluru")
    menu = await client.get("/api/restaurants/R007/menu", headers=headers)
    assert menu.status_code == 200
    data = menu.json()
    assert data["description"]["untrusted"] is True
    assert data["description"]["injection_suspected"] is True
    assert detect_prompt_injection(data["description"]["text"]) is True


@pytest.mark.asyncio
async def test_swap_dish_in_cart(client, test_db):
    user_data, headers = await _make_user(client, diet="veg", city="Bengaluru")
    await client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    # Swap D0001 for D0005 (Idli Sambar, veg, R001, spice_level 2)
    swap = await client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0005", "quantity": 2, "replace_dish_id": "D0001"},
    )
    assert swap.status_code == 200
    items = swap.json()["items"]
    assert len(items) == 1
    assert items[0]["dish_id"] == "D0005"
    assert items[0]["quantity"] == 2
