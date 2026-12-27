from __future__ import annotations

import pytest

from app.mcp_server import call_mcp_tool_for_user, mcp_server

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@pytest.mark.asyncio
async def test_mcp_exposes_exact_8_tools():
    tools = await mcp_server.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == EXPECTED_TOOLS
    for t in tools:
        assert t.description
        assert t.input_schema is not None


@pytest.mark.asyncio
async def test_mcp_http_requires_bearer_auth(client):
    resp = await client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        headers={"Accept": "application/json, text/event-stream"},
    )
    assert resp.status_code == 401

    bad = await client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        headers={
            "Authorization": "Bearer not-a-valid-jwt",
            "Accept": "application/json, text/event-stream",
        },
    )
    assert bad.status_code == 401


@pytest.mark.asyncio
async def test_mcp_full_ordering_flow_and_guardrails(client, test_db):
    tok = (
        await client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        )
    ).json()
    user = await test_db["users"].find_one({"id": tok["user_id"]}, {"_id": 0, "password_hash": 0})

    # 1. search_restaurants
    sr, err = await call_mcp_tool_for_user(
        user, "search_restaurants", {"city": "Bengaluru", "max_price": 350, "limit": 5}
    )
    assert not err
    assert sr["count"] > 0
    assert "untrusted" in sr["data_safety_notice"].lower()

    # 2. get_menu on R001
    menu, err = await call_mcp_tool_for_user(user, "get_menu", {"restaurant_id": "R001"})
    assert not err
    assert menu["restaurant"]["id"] == "R001"
    assert menu["total_dishes"] == 25

    # 3. add_to_cart blocks nonveg dish D0002 (Chettinad Chicken)
    blocked, err = await call_mcp_tool_for_user(user, "add_to_cart", {"dish_id": "D0002", "quantity": 1})
    assert err
    assert blocked["error"] == "DIET_VIOLATION"

    # 4. add_to_cart succeeds for safe veg dish D0001 (Mysore Masala Dosa)
    cart, err = await call_mcp_tool_for_user(user, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
    assert not err
    assert cart["item_count"] == 1

    # 5. view_cart matches
    vcart, err = await call_mcp_tool_for_user(user, "view_cart", {})
    assert not err
    assert vcart["items"][0]["dish_id"] == "D0001"

    # 6. preview_order returns single-use confirmation_id
    prev, err = await call_mcp_tool_for_user(user, "preview_order", {})
    assert not err
    cid = prev["confirmation_id"]
    assert cid.startswith("cnf_")

    # 7. place_order succeeds once, fails on replay
    order, err = await call_mcp_tool_for_user(user, "place_order", {"confirmation_id": cid})
    assert not err
    assert order["status"] == "PLACED"
    order_id = order["id"]

    replay, err = await call_mcp_tool_for_user(user, "place_order", {"confirmation_id": cid})
    assert err
    assert replay["error"] == "CONFIRMATION_ALREADY_USED"

    # 8. track_order & cancel_order
    tracked, err = await call_mcp_tool_for_user(user, "track_order", {"order_id": order_id})
    assert not err
    assert tracked["id"] == order_id

    cancelled, err = await call_mcp_tool_for_user(user, "cancel_order", {"order_id": order_id})
    assert not err
    assert cancelled["status"] == "CANCELLED"
