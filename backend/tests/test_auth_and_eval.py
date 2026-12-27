from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_health_and_seed(client, test_db):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["restaurants"] == 120
    assert data["dishes"] == 3000


@pytest.mark.asyncio
async def test_signup_login_and_profile(client):
    signup = await client.post(
        "/api/auth/signup",
        json={
            "email": "asha@example.com",
            "password": "password123",
            "name": "Asha",
            "address": "Indiranagar 100ft Rd",
            "city": "Bengaluru",
            "diet": "eggetarian",
            "allergens": ["peanuts", "dairy"],
            "budget": 450,
        },
    )
    assert signup.status_code == 201, signup.text
    body = signup.json()
    assert "token" in body
    assert body["user"]["profile"]["diet"] == "eggetarian"
    # Allergen normalization: peanuts -> peanut
    assert body["user"]["profile"]["allergens"] == ["dairy", "peanut"]

    # Duplicate signup blocked
    dup = await client.post(
        "/api/auth/signup",
        json={"email": "asha@example.com", "password": "password123", "name": "Asha"},
    )
    assert dup.status_code == 409

    # Bad password rejected
    bad_login = await client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Valid login
    login = await client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    token = login.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Get & update profile
    me = await client.get("/api/profile", headers=headers)
    assert me.status_code == 200
    assert me.json()["profile"]["city"] == "Bengaluru"

    upd = await client.patch(
        "/api/profile",
        headers=headers,
        json={"diet": "jain", "allergens": ["gluten"], "budget": 600, "city": "Mumbai"},
    )
    assert upd.status_code == 200
    assert upd.json()["profile"]["diet"] == "jain"
    assert upd.json()["profile"]["allergens"] == ["gluten"]
    assert upd.json()["profile"]["city"] == "Mumbai"
    assert upd.json()["profile"]["budget"] == 600


@pytest.mark.asyncio
async def test_eval_token_contract(client):
    r1 = await client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["peanut"], "city": "Delhi", "budget": 500},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert "token" in d1 and len(d1["token"]) > 20
    assert d1["profile"]["diet"] == "jain"
    assert d1["profile"]["allergens"] == ["peanut"]
    assert d1["profile"]["city"] == "Delhi"
    assert d1["profile"]["budget"] == 500

    # Calling again creates a fresh isolated user
    r2 = await client.post(
        "/api/eval/token",
        json={"diet": "eggetarian", "allergens": [], "city": "Pune", "budget": 400},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["user_id"] != d1["user_id"]
    assert d2["token"] != d1["token"]

    # Token authenticates protected routes
    prof = await client.get("/api/profile", headers={"Authorization": f"Bearer {d1['token']}"})
    assert prof.status_code == 200
    assert prof.json()["id"] == d1["user_id"]

    # Invalid diet rejected
    bad = await client.post(
        "/api/eval/token",
        json={"diet": "carnivore", "allergens": [], "city": "Delhi", "budget": 500},
    )
    assert bad.status_code == 400


@pytest.mark.asyncio
async def test_auth_required_and_per_user_isolation(client):
    unauth = await client.get("/api/cart")
    assert unauth.status_code == 401

    u1 = (await client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500})).json()
    u2 = (await client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500})).json()
    h1 = {"Authorization": f"Bearer {u1['token']}"}
    h2 = {"Authorization": f"Bearer {u2['token']}"}

    # Add D0001 to u1's cart
    add = await client.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 1})
    assert add.status_code == 200, add.text

    # u2's cart must still be empty
    c2 = await client.get("/api/cart", headers=h2)
    assert c2.status_code == 200
    assert c2.json()["items"] == []

    # u2 cannot use u1's confirmation_id
    prev = (await client.post("/api/orders/preview", headers=h1)).json()
    steal = await client.post("/api/orders", headers=h2, json={"confirmation_id": prev["confirmation_id"]})
    assert steal.status_code == 400
    assert steal.json()["detail"]["error"] == "CONFIRMATION_USER_MISMATCH"
