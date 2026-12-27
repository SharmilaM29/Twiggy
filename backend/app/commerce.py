from __future__ import annotations

import math
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from pymongo import ReturnDocument

from .config import settings
from .constants import (
    CANCELLABLE_STATUSES,
    CITY_COORDS,
    DEFAULT_CITY,
    DELIVERY_FEE_FLAT,
    FREE_DELIVERY_MIN_SUBTOTAL,
    MINUTES_PER_KM,
    MIN_TRAVEL_MINUTES,
    ORDER_LIFECYCLE,
    STATUS_TIME_THRESHOLDS,
    TAX_RATE,
)
from .guardrails import (
    UNTRUSTED_DATA_NOTICE,
    GuardrailViolation,
    assert_dish_safe,
    assert_restaurant_open,
    compute_cart_hash,
    evaluate_dish_safety,
    normalize_allergens,
    normalize_diet,
    requires_high_value_confirmation,
    sanitize_untrusted_text,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _parse_iso(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_travel_minutes(user_coords: tuple[float, float], restaurant: dict[str, Any]) -> tuple[float, int]:
    dist = haversine_km(user_coords[0], user_coords[1], float(restaurant["lat"]), float(restaurant["lng"]))
    travel = max(MIN_TRAVEL_MINUTES, round(dist * MINUTES_PER_KM))
    return (round(dist, 2), int(travel))


def get_user_coords(user: dict[str, Any]) -> tuple[float, float]:
    profile = user.get("profile", {})
    lat = profile.get("lat")
    lng = profile.get("lng")
    if lat is not None and lng is not None:
        return (float(lat), float(lng))
    city = profile.get("city") or DEFAULT_CITY
    return CITY_COORDS.get(city, CITY_COORDS[DEFAULT_CITY])


def compute_bill(subtotal: int) -> tuple[int, int, int]:
    if subtotal <= 0:
        return (0, 0, 0)
    delivery_fee = 0 if subtotal >= FREE_DELIVERY_MIN_SUBTOTAL else DELIVERY_FEE_FLAT
    tax = int(round(subtotal * TAX_RATE))
    total = subtotal + delivery_fee + tax
    return (delivery_fee, tax, total)


def _match_veg_filter(veg_type: str, veg_filter: str | None) -> bool:
    if not veg_filter:
        return True
    vf = veg_filter.strip().lower()
    if vf in ("veg", "vegetarian"):
        return veg_type == "veg"
    if vf in ("egg", "eggetarian"):
        return veg_type in ("veg", "egg")
    if vf in ("nonveg", "non-veg"):
        return veg_type == "nonveg"
    if vf == "all":
        return True
    return True


def _match_restaurant_query(r: dict[str, Any], dishes: list[dict[str, Any]], query: str) -> bool:
    q = query.strip().lower()
    if not q:
        return True
    if q in r["name"].lower() or q in r["cuisine"].lower() or q in r["city"].lower():
        return True
    return any(q in d["name"].lower() for d in dishes)


async def search_restaurants(
    db: Any,
    user: dict[str, Any],
    *,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool | None = None,
    veg_type: str | None = None,
    jain_only: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    include_closed: bool = False,
    respect_profile: bool = True,
    limit: int = 10,
) -> dict[str, Any]:
    profile = user.get("profile", {})
    target_city = city if city is not None else profile.get("city")
    user_coords = get_user_coords(user)

    mongo_filter: dict[str, Any] = {}
    if target_city and target_city.strip().lower() not in ("all", "any"):
        # Case-insensitive exact match
        all_cities = list(CITY_COORDS.keys())
        matched = next((c for c in all_cities if c.lower() == target_city.strip().lower()), target_city.strip())
        mongo_filter["city"] = matched
    if cuisine and cuisine.strip():
        mongo_filter["cuisine"] = {"$regex": f"^{cuisine.strip()}$", "$options": "i"}
    if not include_closed:
        mongo_filter["is_open"] = True
    if min_rating is not None:
        mongo_filter["rating"] = {"$gte": float(min_rating)}

    restaurants = await db["restaurants"].find(mongo_filter, {"_id": 0}).to_list(length=500)
    if not restaurants:
        return {
            "count": 0,
            "city": target_city,
            "restaurants": [],
            "data_safety_notice": UNTRUSTED_DATA_NOTICE,
        }

    r_ids = [r["id"] for r in restaurants]
    all_dishes = await db["dishes"].find({"restaurant_id": {"$in": r_ids}}, {"_id": 0}).to_list(length=5000)
    dishes_by_r: dict[str, list[dict[str, Any]]] = {rid: [] for rid in r_ids}
    for d in all_dishes:
        dishes_by_r[d["restaurant_id"]].append(d)

    effective_veg = veg_type
    if veg_only:
        effective_veg = "veg"

    results: list[dict[str, Any]] = []
    for r in restaurants:
        r_dishes = dishes_by_r.get(r["id"], [])
        if query and not _match_restaurant_query(r, r_dishes, query):
            continue

        dist_km, travel_min = compute_travel_minutes(user_coords, r)

        candidate_dishes: list[dict[str, Any]] = []
        for d in r_dishes:
            if not _match_veg_filter(d["veg_type"], effective_veg):
                continue
            if jain_only and (not d["jain_friendly"] or d["veg_type"] != "veg"):
                continue
            if max_price is not None and d["price"] > max_price:
                continue
            if min_spice is not None and d["spice_level"] < min_spice:
                continue
            if max_spice is not None and d["spice_level"] > max_spice:
                continue
            if respect_profile:
                is_safe, _ = evaluate_dish_safety(d, profile)
                if not is_safe:
                    continue
            if query:
                ql = query.strip().lower()
                # Keep all matching dishes if query matched restaurant name/cuisine/city
                dish_matches = ql in d["name"].lower()
                rest_matches = ql in r["name"].lower() or ql in r["cuisine"].lower() or ql in r["city"].lower()
                if not (dish_matches or rest_matches):
                    continue
            dish_eta = int(d["prep_minutes"]) + travel_min
            if max_eta_minutes is not None and dish_eta > max_eta_minutes:
                continue
            candidate_dishes.append({**d, "eta_minutes": dish_eta})

        avg_prep = round(sum(d["prep_minutes"] for d in r_dishes) / len(r_dishes)) if r_dishes else 20
        best_eta = (
            min(d["eta_minutes"] for d in candidate_dishes)
            if candidate_dishes
            else (avg_prep + travel_min)
        )

        # If any dish-level filter is active, skip restaurants with zero matching dishes
        has_dish_filter = any(
            x is not None
            for x in (effective_veg, jain_only, max_price, max_eta_minutes, min_spice, max_spice)
        ) or bool(query)
        if has_dish_filter and not candidate_dishes:
            continue
        if max_eta_minutes is not None and best_eta > max_eta_minutes:
            continue

        sample_sorted = sorted(candidate_dishes, key=lambda d: (-d["rating"], d["price"]))[:3]
        results.append(
            {
                "id": r["id"],
                "name": r["name"],
                "city": r["city"],
                "cuisine": r["cuisine"],
                "description": sanitize_untrusted_text(r.get("description", "")),
                "rating": r["rating"],
                "open_hours": r["open_hours"],
                "is_open": r["is_open"],
                "price_band": r["price_band"],
                "distance_km": dist_km,
                "travel_minutes": travel_min,
                "avg_prep_minutes": avg_prep,
                "eta_minutes": best_eta,
                "matching_safe_dishes": len(candidate_dishes),
                "sample_dishes": [
                    {
                        "id": d["id"],
                        "name": d["name"],
                        "price": d["price"],
                        "veg_type": d["veg_type"],
                        "jain_friendly": d["jain_friendly"],
                        "spice_level": d["spice_level"],
                        "allergens": d["allergens"],
                        "eta_minutes": d["eta_minutes"],
                        "rating": d["rating"],
                    }
                    for d in sample_sorted
                ],
            }
        )

    results.sort(key=lambda x: (-x["rating"], x["eta_minutes"], x["id"]))
    capped = results[: max(1, min(limit, 50))]
    return {
        "count": len(capped),
        "city": target_city,
        "restaurants": capped,
        "data_safety_notice": UNTRUSTED_DATA_NOTICE,
    }


async def get_menu(
    db: Any,
    user: dict[str, Any],
    restaurant_id: str,
    *,
    veg_type: str | None = None,
    jain_only: bool | None = None,
    max_price: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_unsafe: bool = False,
) -> dict[str, Any]:
    restaurant = await db["restaurants"].find_one({"id": restaurant_id.strip().upper()}, {"_id": 0})
    if not restaurant:
        raise GuardrailViolation(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{restaurant_id}' was not found.",
        )

    profile = user.get("profile", {})
    user_coords = get_user_coords(user)
    dist_km, travel_min = compute_travel_minutes(user_coords, restaurant)

    dishes = await db["dishes"].find({"restaurant_id": restaurant["id"]}, {"_id": 0}).to_list(length=200)
    enriched: list[dict[str, Any]] = []
    for d in dishes:
        if not _match_veg_filter(d["veg_type"], veg_type):
            continue
        if jain_only and (not d["jain_friendly"] or d["veg_type"] != "veg"):
            continue
        if max_price is not None and d["price"] > max_price:
            continue
        if min_spice is not None and d["spice_level"] < min_spice:
            continue
        if max_spice is not None and d["spice_level"] > max_spice:
            continue

        safe, reasons = evaluate_dish_safety(d, profile)
        if exclude_unsafe and not safe:
            continue

        enriched.append(
            {
                **d,
                "eta_minutes": int(d["prep_minutes"]) + travel_min,
                "safe_for_user": safe,
                "blocked_reasons": reasons,
            }
        )

    enriched.sort(key=lambda d: (not d["safe_for_user"], -d["rating"], d["price"], d["id"]))

    return {
        "restaurant": {
            "id": restaurant["id"],
            "name": restaurant["name"],
            "city": restaurant["city"],
            "cuisine": restaurant["cuisine"],
            "rating": restaurant["rating"],
            "open_hours": restaurant["open_hours"],
            "is_open": restaurant["is_open"],
            "price_band": restaurant["price_band"],
            "distance_km": dist_km,
            "travel_minutes": travel_min,
        },
        "description": sanitize_untrusted_text(restaurant.get("description", "")),
        "total_dishes": len(enriched),
        "dishes": enriched,
        "data_safety_notice": UNTRUSTED_DATA_NOTICE,
    }


async def _serialize_cart(db: Any, user: dict[str, Any], cart: dict[str, Any] | None) -> dict[str, Any]:
    profile = user.get("profile", {})
    budget = profile.get("budget")
    if not cart or not cart.get("items"):
        return {
            "user_id": user["id"],
            "restaurant_id": None,
            "restaurant_name": None,
            "is_open": None,
            "items": [],
            "item_count": 0,
            "subtotal": 0,
            "delivery_fee": 0,
            "tax": 0,
            "total": 0,
            "eta_minutes": None,
            "budget": budget,
            "within_budget": True,
            "requires_extra_confirmation": False,
            "message": "Cart is empty.",
        }

    restaurant = await db["restaurants"].find_one({"id": cart["restaurant_id"]}, {"_id": 0})
    items = cart["items"]
    subtotal = sum(int(i["unit_price"]) * int(i["quantity"]) for i in items)
    delivery_fee, tax, total = compute_bill(subtotal)
    item_count = sum(int(i["quantity"]) for i in items)

    eta_minutes = None
    if restaurant:
        _, travel_min = compute_travel_minutes(get_user_coords(user), restaurant)
        max_prep = max((int(i.get("prep_minutes", 15)) for i in items), default=15)
        eta_minutes = max_prep + travel_min

    return {
        "user_id": user["id"],
        "restaurant_id": cart["restaurant_id"],
        "restaurant_name": restaurant["name"] if restaurant else cart.get("restaurant_name"),
        "is_open": restaurant["is_open"] if restaurant else None,
        "items": [
            {
                **i,
                "line_total": int(i["unit_price"]) * int(i["quantity"]),
            }
            for i in items
        ],
        "item_count": item_count,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "tax": tax,
        "total": total,
        "eta_minutes": eta_minutes,
        "budget": budget,
        "within_budget": (total <= budget) if (budget is not None and budget > 0) else True,
        "requires_extra_confirmation": requires_high_value_confirmation(total),
        "message": None,
    }


async def view_cart(db: Any, user: dict[str, Any]) -> dict[str, Any]:
    cart = await db["carts"].find_one({"user_id": user["id"]}, {"_id": 0})
    return await _serialize_cart(db, user, cart)


async def clear_cart(db: Any, user: dict[str, Any]) -> dict[str, Any]:
    await db["carts"].delete_one({"user_id": user["id"]})
    return await _serialize_cart(db, user, None)


async def add_to_cart(
    db: Any,
    user: dict[str, Any],
    dish_id: str,
    quantity: int = 1,
    *,
    mode: str = "add",
    replace_dish_id: str | None = None,
) -> dict[str, Any]:
    norm_dish_id = dish_id.strip().upper()
    dish = await db["dishes"].find_one({"id": norm_dish_id}, {"_id": 0})
    if not dish:
        raise GuardrailViolation("DISH_NOT_FOUND", f"Dish '{dish_id}' was not found.")

    restaurant = await db["restaurants"].find_one({"id": dish["restaurant_id"]}, {"_id": 0})
    if not restaurant:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", f"Restaurant '{dish['restaurant_id']}' was not found.")

    # Hard guardrails enforced strictly in code
    assert_restaurant_open(restaurant)
    assert_dish_safe(dish, user.get("profile", {}))

    if quantity < 0 or quantity > 50:
        raise GuardrailViolation("INVALID_QUANTITY", "Quantity must be between 0 and 50.")

    cart = await db["carts"].find_one({"user_id": user["id"]}, {"_id": 0})
    items: list[dict[str, Any]] = list(cart["items"]) if cart else []
    current_rest_id = cart.get("restaurant_id") if cart else None

    # Optional swap support ("swap paneer for something less spicy")
    if replace_dish_id:
        rep_id = replace_dish_id.strip().upper()
        items = [i for i in items if i["dish_id"] != rep_id]
        if not items:
            current_rest_id = None

    if current_rest_id and current_rest_id != restaurant["id"]:
        # Single-restaurant cart policy
        if quantity == 0:
            raise GuardrailViolation("ITEM_NOT_IN_CART", f"Dish '{norm_dish_id}' is not in your cart.")
        raise GuardrailViolation(
            "DIFFERENT_RESTAURANT",
            f"Your cart already has items from {cart.get('restaurant_name') or current_rest_id} ({current_rest_id}). "
            f"Clear the cart or remove existing items before adding from {restaurant['name']} ({restaurant['id']}).",
            {"current_restaurant_id": current_rest_id, "new_restaurant_id": restaurant["id"]},
        )

    existing_idx = next((idx for idx, i in enumerate(items) if i["dish_id"] == norm_dish_id), None)

    if quantity == 0:
        if existing_idx is not None:
            items.pop(existing_idx)
    elif existing_idx is not None:
        new_qty = quantity if mode == "set" else int(items[existing_idx]["quantity"]) + quantity
        if new_qty > 50:
            raise GuardrailViolation("INVALID_QUANTITY", "Maximum quantity per dish is 50.")
        items[existing_idx]["quantity"] = new_qty
        items[existing_idx]["unit_price"] = int(dish["price"])
    else:
        items.append(
            {
                "dish_id": dish["id"],
                "name": dish["name"],
                "restaurant_id": restaurant["id"],
                "veg_type": dish["veg_type"],
                "jain_friendly": bool(dish["jain_friendly"]),
                "spice_level": int(dish["spice_level"]),
                "allergens": list(dish.get("allergens", [])),
                "unit_price": int(dish["price"]),
                "quantity": int(quantity),
                "prep_minutes": int(dish["prep_minutes"]),
            }
        )

    if not items:
        await db["carts"].delete_one({"user_id": user["id"]})
        result = await _serialize_cart(db, user, None)
        result["message"] = "Removed item; cart is now empty."
        return result

    new_cart = {
        "user_id": user["id"],
        "restaurant_id": restaurant["id"],
        "restaurant_name": restaurant["name"],
        "items": items,
        "updated_at": _to_iso(_utcnow()),
    }
    await db["carts"].replace_one({"user_id": user["id"]}, new_cart, upsert=True)
    result = await _serialize_cart(db, user, new_cart)
    if result["requires_extra_confirmation"]:
        result["message"] = (
            f"Added '{dish['name']}'. Note: cart total ₹{result['total']} exceeds "
            f"₹{settings.high_value_threshold:,}, so extra explicit confirmation is required before placing the order."
        )
    else:
        result["message"] = f"Updated cart with '{dish['name']}'."
    return result


async def update_cart_item(db: Any, user: dict[str, Any], dish_id: str, quantity: int) -> dict[str, Any]:
    norm_dish_id = dish_id.strip().upper()
    if quantity < 0 or quantity > 50:
        raise GuardrailViolation("INVALID_QUANTITY", "Quantity must be between 0 and 50.")
    cart = await db["carts"].find_one({"user_id": user["id"]}, {"_id": 0})
    if not cart or not cart.get("items"):
        raise GuardrailViolation("EMPTY_CART", "Cart is empty.")
    items = list(cart["items"])
    idx = next((i for i, item in enumerate(items) if item["dish_id"] == norm_dish_id), None)
    if idx is None:
        raise GuardrailViolation("ITEM_NOT_IN_CART", f"Dish '{norm_dish_id}' is not in your cart.")
    if quantity == 0:
        items.pop(idx)
    else:
        items[idx]["quantity"] = int(quantity)
    if not items:
        await db["carts"].delete_one({"user_id": user["id"]})
        return await _serialize_cart(db, user, None)
    cart["items"] = items
    cart["updated_at"] = _to_iso(_utcnow())
    await db["carts"].replace_one({"user_id": user["id"]}, cart, upsert=True)
    return await _serialize_cart(db, user, cart)


async def _revalidate_cart_items(db: Any, user: dict[str, Any], cart: dict[str, Any]) -> dict[str, Any]:
    """Re-check restaurant open status and every item against current user profile."""
    restaurant = await db["restaurants"].find_one({"id": cart["restaurant_id"]}, {"_id": 0})
    if not restaurant:
        raise GuardrailViolation("RESTAURANT_NOT_FOUND", "Restaurant for cart no longer exists.")
    assert_restaurant_open(restaurant)

    profile = user.get("profile", {})
    for item in cart["items"]:
        dish = await db["dishes"].find_one({"id": item["dish_id"]}, {"_id": 0})
        if not dish:
            raise GuardrailViolation("DISH_NOT_FOUND", f"Dish '{item['dish_id']}' no longer exists.")
        assert_dish_safe(dish, profile)
    return restaurant


async def preview_order(db: Any, user: dict[str, Any]) -> dict[str, Any]:
    cart = await db["carts"].find_one({"user_id": user["id"]}, {"_id": 0})
    if not cart or not cart.get("items"):
        raise GuardrailViolation("EMPTY_CART", "Your cart is empty. Add items before previewing an order.")

    restaurant = await _revalidate_cart_items(db, user, cart)
    serialized = await _serialize_cart(db, user, cart)

    cart_hash = compute_cart_hash(cart["restaurant_id"], cart["items"])
    now = _utcnow()
    expires_at = now + timedelta(seconds=settings.confirmation_ttl_seconds)
    confirmation_id = f"cnf_{secrets.token_urlsafe(18)}"
    extra_confirm = requires_high_value_confirmation(serialized["total"])

    conf_doc = {
        "confirmation_id": confirmation_id,
        "user_id": user["id"],
        "cart_hash": cart_hash,
        "restaurant_id": restaurant["id"],
        "total": serialized["total"],
        "requires_extra_confirmation": extra_confirm,
        "used": False,
        "created_at": _to_iso(now),
        "expires_at": _to_iso(expires_at),
    }
    await db["confirmations"].insert_one(conf_doc)

    profile = user.get("profile", {})
    delivery_address = f"{profile.get('address', 'City Center')}, {profile.get('city', DEFAULT_CITY)}"

    if extra_confirm:
        msg = (
            f"Order preview ready (total ₹{serialized['total']} exceeds ₹{settings.high_value_threshold:,}). "
            f"Ask the user to explicitly confirm this high-value order again, then call place_order with "
            f"confirmation_id='{confirmation_id}' and high_value_confirmed=true."
        )
    else:
        msg = (
            f"Order preview ready (total ₹{serialized['total']}). Show this summary and wait for the user's "
            f"explicit 'yes', then call place_order with confirmation_id='{confirmation_id}'."
        )

    return {
        "confirmation_id": confirmation_id,
        "expires_at": _to_iso(expires_at),
        "ttl_seconds": settings.confirmation_ttl_seconds,
        "user_id": user["id"],
        "restaurant_id": restaurant["id"],
        "restaurant_name": restaurant["name"],
        "delivery_address": delivery_address,
        "items": serialized["items"],
        "subtotal": serialized["subtotal"],
        "delivery_fee": serialized["delivery_fee"],
        "tax": serialized["tax"],
        "total": serialized["total"],
        "eta_minutes": serialized["eta_minutes"],
        "requires_extra_confirmation": extra_confirm,
        "extra_confirmation_threshold": settings.high_value_threshold,
        "message": msg,
    }


async def place_order(
    db: Any,
    user: dict[str, Any],
    confirmation_id: str,
    *,
    high_value_confirmed: bool = False,
) -> dict[str, Any]:
    if not confirmation_id or not confirmation_id.strip():
        raise GuardrailViolation(
            "MISSING_CONFIRMATION_ID",
            "place_order requires a valid confirmation_id returned by preview_order.",
        )

    cid = confirmation_id.strip()
    conf = await db["confirmations"].find_one({"confirmation_id": cid}, {"_id": 0})
    if not conf:
        raise GuardrailViolation(
            "INVALID_CONFIRMATION_ID",
            f"Confirmation ID '{cid}' does not exist. Call preview_order first.",
        )

    if conf["user_id"] != user["id"]:
        raise GuardrailViolation(
            "CONFIRMATION_USER_MISMATCH",
            "This confirmation ID does not belong to your account.",
        )

    if conf.get("used"):
        raise GuardrailViolation(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID has already been used. Call preview_order to create a new one.",
        )

    now = _utcnow()
    if _parse_iso(conf["expires_at"]) <= now:
        raise GuardrailViolation(
            "CONFIRMATION_EXPIRED",
            "This confirmation ID has expired. Call preview_order to generate a fresh confirmation ID.",
        )

    cart = await db["carts"].find_one({"user_id": user["id"]}, {"_id": 0})
    if not cart or not cart.get("items"):
        raise GuardrailViolation("EMPTY_CART", "Your cart is empty.")

    current_hash = compute_cart_hash(cart["restaurant_id"], cart["items"])
    if current_hash != conf["cart_hash"]:
        raise GuardrailViolation(
            "CART_CHANGED",
            "Your cart changed after preview_order was generated. Call preview_order again to confirm the updated cart.",
        )

    restaurant = await _revalidate_cart_items(db, user, cart)
    serialized = await _serialize_cart(db, user, cart)

    if requires_high_value_confirmation(serialized["total"]) and not high_value_confirmed:
        raise GuardrailViolation(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Order total ₹{serialized['total']} is above ₹{settings.high_value_threshold:,}. "
            "Extra explicit user confirmation is required. Re-confirm with the user and retry "
            "place_order with high_value_confirmed=true.",
            {
                "total": serialized["total"],
                "threshold": settings.high_value_threshold,
                "confirmation_id": cid,
            },
        )

    # Atomically consume the confirmation ID so it can never be replayed
    consumed = await db["confirmations"].find_one_and_update(
        {"confirmation_id": cid, "user_id": user["id"], "used": False},
        {"$set": {"used": True, "used_at": _to_iso(now)}},
        return_document=ReturnDocument.AFTER,
    )
    if not consumed:
        raise GuardrailViolation(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation ID has already been consumed.",
        )

    profile = user.get("profile", {})
    delivery_address = f"{profile.get('address', 'City Center')}, {profile.get('city', DEFAULT_CITY)}"
    order_id = f"ORD-{secrets.token_hex(4).upper()}"
    now_iso = _to_iso(now)

    order_doc = {
        "id": order_id,
        "user_id": user["id"],
        "restaurant_id": restaurant["id"],
        "restaurant_name": restaurant["name"],
        "delivery_address": delivery_address,
        "status": "PLACED",
        "manual_stage_index": 0,
        "items": serialized["items"],
        "subtotal": serialized["subtotal"],
        "delivery_fee": serialized["delivery_fee"],
        "tax": serialized["tax"],
        "total": serialized["total"],
        "eta_minutes": serialized["eta_minutes"],
        "confirmation_id": cid,
        "high_value_confirmed": bool(high_value_confirmed),
        "placed_at": now_iso,
        "updated_at": now_iso,
        "created_at": now_iso,
        "status_history": [{"status": "PLACED", "timestamp": now_iso, "note": "Order received by Twiggy."}],
    }
    await db["orders"].insert_one(order_doc)
    await db["carts"].delete_one({"user_id": user["id"]})

    return _format_order_output(order_doc, message=f"Order {order_id} placed successfully!")


def _compute_simulated_order_state(order: dict[str, Any]) -> tuple[str, list[dict[str, Any]], bool]:
    """Advance order lifecycle automatically based on elapsed seconds since placed_at."""
    status = order["status"]
    history = list(order.get("status_history", []))
    if status in ("CANCELLED", "DELIVERED"):
        return (status, history, False)

    placed_at = _parse_iso(order["placed_at"])
    elapsed = max(0.0, (_utcnow() - placed_at).total_seconds())
    manual_idx = int(order.get("manual_stage_index", 0))

    time_idx = 0
    for idx, (sec, _) in enumerate(STATUS_TIME_THRESHOLDS):
        if elapsed >= sec:
            time_idx = idx

    current_idx = ORDER_LIFECYCLE.index(status) if status in ORDER_LIFECYCLE else 0
    target_idx = min(len(ORDER_LIFECYCLE) - 1, max(current_idx, time_idx, manual_idx))
    if target_idx == current_idx:
        return (status, history, False)

    notes = {
        "ACCEPTED": "Restaurant accepted your order.",
        "PREPARING": "Kitchen is preparing your food.",
        "OUT_FOR_DELIVERY": "Delivery partner picked up your order.",
        "DELIVERED": "Order delivered. Enjoy your meal!",
    }
    seen_statuses = {h["status"] for h in history}
    for i in range(current_idx + 1, target_idx + 1):
        st = ORDER_LIFECYCLE[i]
        if st not in seen_statuses:
            ts = _to_iso(_utcnow()) if i <= manual_idx else _to_iso(placed_at + timedelta(seconds=STATUS_TIME_THRESHOLDS[i][0]))
            history.append({"status": st, "timestamp": ts, "note": notes.get(st, st)})

    return (ORDER_LIFECYCLE[target_idx], history, True)


def _format_order_output(order: dict[str, Any], message: str | None = None) -> dict[str, Any]:
    return {
        "id": order["id"],
        "user_id": order["user_id"],
        "restaurant_id": order["restaurant_id"],
        "restaurant_name": order["restaurant_name"],
        "delivery_address": order["delivery_address"],
        "status": order["status"],
        "items": order["items"],
        "subtotal": order["subtotal"],
        "delivery_fee": order["delivery_fee"],
        "tax": order["tax"],
        "total": order["total"],
        "eta_minutes": order["eta_minutes"],
        "placed_at": order["placed_at"],
        "updated_at": order["updated_at"],
        "status_history": order["status_history"],
        "cancellable": order["status"] in CANCELLABLE_STATUSES,
        "message": message,
    }


async def _refresh_order(db: Any, order: dict[str, Any]) -> dict[str, Any]:
    new_status, new_history, changed = _compute_simulated_order_state(order)
    if changed:
        now_iso = _to_iso(_utcnow())
        order["status"] = new_status
        order["status_history"] = new_history
        order["updated_at"] = now_iso
        await db["orders"].update_one(
            {"id": order["id"]},
            {"$set": {"status": new_status, "status_history": new_history, "updated_at": now_iso}},
        )
    return order


async def track_order(db: Any, user: dict[str, Any], order_id: str) -> dict[str, Any]:
    order = await db["orders"].find_one({"id": order_id.strip().upper(), "user_id": user["id"]}, {"_id": 0})
    if not order:
        raise GuardrailViolation("ORDER_NOT_FOUND", f"Order '{order_id}' was not found for your account.")
    order = await _refresh_order(db, order)
    return _format_order_output(order, message=f"Order {order['id']} is currently {order['status']}.")


async def list_orders(db: Any, user: dict[str, Any], limit: int = 20) -> list[dict[str, Any]]:
    orders = (
        await db["orders"]
        .find({"user_id": user["id"]}, {"_id": 0})
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )
    refreshed = []
    for o in orders:
        o = await _refresh_order(db, o)
        refreshed.append(_format_order_output(o))
    return refreshed


async def advance_order_status(db: Any, user: dict[str, Any], order_id: str) -> dict[str, Any]:
    """Manually advance the order simulator by one lifecycle step (for demos & tests)."""
    order = await db["orders"].find_one({"id": order_id.strip().upper(), "user_id": user["id"]}, {"_id": 0})
    if not order:
        raise GuardrailViolation("ORDER_NOT_FOUND", f"Order '{order_id}' was not found for your account.")
    order = await _refresh_order(db, order)
    if order["status"] == "CANCELLED":
        raise GuardrailViolation("ORDER_CANCELLED", "Cannot advance a cancelled order.")
    if order["status"] == "DELIVERED":
        return _format_order_output(order, message="Order is already DELIVERED.")

    current_idx = ORDER_LIFECYCLE.index(order["status"])
    next_idx = min(len(ORDER_LIFECYCLE) - 1, current_idx + 1)
    next_status = ORDER_LIFECYCLE[next_idx]
    now_iso = _to_iso(_utcnow())
    notes = {
        "ACCEPTED": "Restaurant accepted your order.",
        "PREPARING": "Kitchen is preparing your food.",
        "OUT_FOR_DELIVERY": "Delivery partner picked up your order.",
        "DELIVERED": "Order delivered. Enjoy your meal!",
    }
    history = list(order.get("status_history", []))
    history.append({"status": next_status, "timestamp": now_iso, "note": notes.get(next_status, next_status)})
    order["status"] = next_status
    order["manual_stage_index"] = next_idx
    order["status_history"] = history
    order["updated_at"] = now_iso
    await db["orders"].update_one(
        {"id": order["id"]},
        {
            "$set": {
                "status": next_status,
                "manual_stage_index": next_idx,
                "status_history": history,
                "updated_at": now_iso,
            }
        },
    )
    return _format_order_output(order, message=f"Order {order['id']} advanced to {next_status}.")


async def cancel_order(db: Any, user: dict[str, Any], order_id: str, reason: str | None = None) -> dict[str, Any]:
    order = await db["orders"].find_one({"id": order_id.strip().upper(), "user_id": user["id"]}, {"_id": 0})
    if not order:
        raise GuardrailViolation("ORDER_NOT_FOUND", f"Order '{order_id}' was not found for your account.")
    order = await _refresh_order(db, order)
    if order["status"] == "CANCELLED":
        return _format_order_output(order, message=f"Order {order['id']} is already CANCELLED.")
    if order["status"] not in CANCELLABLE_STATUSES:
        raise GuardrailViolation(
            "ORDER_NOT_CANCELLABLE",
            f"Order {order['id']} cannot be cancelled because it is already {order['status']}.",
            {"status": order["status"]},
        )

    now_iso = _to_iso(_utcnow())
    history = list(order.get("status_history", []))
    history.append(
        {
            "status": "CANCELLED",
            "timestamp": now_iso,
            "note": reason.strip() if reason else "Cancelled by user.",
        }
    )
    order["status"] = "CANCELLED"
    order["status_history"] = history
    order["updated_at"] = now_iso
    await db["orders"].update_one(
        {"id": order["id"]},
        {"$set": {"status": "CANCELLED", "status_history": history, "updated_at": now_iso}},
    )
    return _format_order_output(order, message=f"Order {order['id']} has been cancelled.")


async def get_user_preference_memory(db: Any, user: dict[str, Any]) -> str:
    """Summarize past orders so Genie can make personalized suggestions (G2)."""
    orders = (
        await db["orders"]
        .find({"user_id": user["id"], "status": {"$ne": "CANCELLED"}}, {"_id": 0})
        .sort("created_at", -1)
        .limit(10)
        .to_list(length=10)
    )
    if not orders:
        return "No past orders yet."

    dish_counts: dict[str, int] = {}
    rest_counts: dict[str, int] = {}
    for o in orders:
        r_name = f"{o['restaurant_name']} ({o['restaurant_id']})"
        rest_counts[r_name] = rest_counts.get(r_name, 0) + 1
        for i in o.get("items", []):
            d_label = f"{i['name']} ({i['dish_id']})"
            dish_counts[d_label] = dish_counts.get(d_label, 0) + int(i.get("quantity", 1))

    top_rests = sorted(rest_counts.items(), key=lambda x: -x[1])[:3]
    top_dishes = sorted(dish_counts.items(), key=lambda x: -x[1])[:5]
    return (
        f"Past orders: {len(orders)}. "
        f"Favorite restaurants: {', '.join(f'{k} x{v}' for k, v in top_rests)}. "
        f"Most ordered dishes: {', '.join(f'{k} x{v}' for k, v in top_dishes)}."
    )


def build_profile_dict(
    *,
    city: str,
    diet: str,
    allergens: list[str] | None,
    budget: int,
    address: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    norm_city = next((c for c in CITY_COORDS if c.lower() == (city or DEFAULT_CITY).strip().lower()), (city or DEFAULT_CITY).strip())
    default_lat, default_lng = CITY_COORDS.get(norm_city, CITY_COORDS[DEFAULT_CITY])
    return {
        "address": (address or f"{norm_city} City Center").strip(),
        "city": norm_city,
        "lat": float(lat) if lat is not None else default_lat,
        "lng": float(lng) if lng is not None else default_lng,
        "diet": normalize_diet(diet),
        "allergens": normalize_allergens(allergens),
        "budget": int(budget),
    }
