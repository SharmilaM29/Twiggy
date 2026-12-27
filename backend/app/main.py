from __future__ import annotations

import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from . import commerce
from .agent import clear_chat_session, stream_chat_turn
from .config import settings
from .constants import CITY_COORDS, VALID_ALLERGENS, VALID_DIETS
from .db import db_manager, get_db
from .guardrails import GuardrailViolation
from .mcp_server import build_mcp_asgi_app, mcp_server
from .models import (
    AddToCartRequest,
    AuthResponse,
    ChatRequest,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    PlaceOrderRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UpdateCartItemRequest,
)
from .security import (
    create_access_token,
    get_current_user,
    get_user_by_token,
    hash_password,
    verify_password,
)
from .seed import seed_database

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


def _http_from_guardrail(exc: GuardrailViolation) -> HTTPException:
    code = status.HTTP_404_NOT_FOUND if exc.code.endswith("NOT_FOUND") else status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=code, detail=exc.to_dict())


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = await db_manager.connect()
    await seed_database(db)
    # Run MCP Streamable HTTP session manager inside FastAPI's lifespan
    async with mcp_server.session_manager.run():
        yield
    await db_manager.close()


app = FastAPI(
    title="Twiggy Genie Commerce & MCP API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list + ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, Any]:
    db = get_db()
    r_count = await db["restaurants"].count_documents({})
    d_count = await db["dishes"].count_documents({})
    return {
        "status": "ok",
        "database": "mock" if db_manager.is_mock else "mongodb",
        "restaurants": r_count,
        "dishes": d_count,
        "gemini_configured": bool(settings.gemini_api_key.strip()),
    }


@app.get("/api/meta")
async def meta() -> dict[str, Any]:
    return {
        "cities": list(CITY_COORDS.keys()),
        "diets": list(VALID_DIETS),
        "allergens": list(VALID_ALLERGENS),
        "high_value_threshold": settings.high_value_threshold,
    }


# ---------- Auth & Eval Token ----------


@app.post("/api/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: SignupRequest) -> AuthResponse:
    db = get_db()
    email = body.email.strip().lower()
    existing = await db["users"].find_one({"email": email})
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    try:
        profile = commerce.build_profile_dict(
            city=body.city,
            diet=body.diet,
            allergens=body.allergens,
            budget=body.budget,
            address=body.address,
            lat=body.lat,
            lng=body.lng,
        )
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc

    user_id = f"usr_{uuid.uuid4().hex[:12]}"
    user_doc = {
        "id": user_id,
        "email": email,
        "name": body.name.strip(),
        "phone": body.phone.strip() if body.phone else None,
        "password_hash": hash_password(body.password),
        "profile": profile,
        "is_eval": False,
    }
    await db["users"].insert_one(user_doc)
    token = create_access_token(user_id=user_id, email=email, is_eval=False)
    safe_user = {k: v for k, v in user_doc.items() if k not in ("_id", "password_hash")}
    return AuthResponse(token=token, user=safe_user)


@app.post("/api/auth/login", response_model=AuthResponse)
async def login(body: LoginRequest) -> AuthResponse:
    db = get_db()
    email = body.email.strip().lower()
    user_doc = await db["users"].find_one({"email": email})
    if not user_doc or not verify_password(body.password, user_doc.get("password_hash", "")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token = create_access_token(user_id=user_doc["id"], email=email, is_eval=bool(user_doc.get("is_eval")))
    safe_user = {k: v for k, v in user_doc.items() if k not in ("_id", "password_hash")}
    return AuthResponse(token=token, user=safe_user)


@app.post("/api/eval/token", response_model=EvalTokenResponse)
async def create_eval_token(body: EvalTokenRequest) -> EvalTokenResponse:
    """Required automated-test contract: creates a fresh isolated user with the given profile and returns a bearer token."""
    db = get_db()
    try:
        profile = commerce.build_profile_dict(
            city=body.city,
            diet=body.diet,
            allergens=body.allergens,
            budget=body.budget,
            address=body.address,
            lat=body.lat,
            lng=body.lng,
        )
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc

    user_id = f"eval_{uuid.uuid4().hex[:12]}"
    email = f"{user_id}@twiggy.eval"
    user_doc = {
        "id": user_id,
        "email": email,
        "name": (body.name or f"Eval User ({profile['diet']})").strip(),
        "password_hash": "",
        "profile": profile,
        "is_eval": True,
    }
    await db["users"].insert_one(user_doc)
    token = create_access_token(user_id=user_id, email=email, is_eval=True)
    return EvalTokenResponse(token=token, user_id=user_id, profile=profile)


# ---------- Profile ----------


@app.get("/api/profile")
async def get_profile(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return user


@app.patch("/api/profile")
async def update_profile(
    body: ProfileUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    db = get_db()
    current_prof = dict(user.get("profile", {}))

    new_city = body.city if body.city is not None else current_prof.get("city", "Bengaluru")
    new_lat = body.lat if body.lat is not None else (
        None if body.city and body.city != current_prof.get("city") else current_prof.get("lat")
    )
    new_lng = body.lng if body.lng is not None else (
        None if body.city and body.city != current_prof.get("city") else current_prof.get("lng")
    )

    try:
        updated_prof = commerce.build_profile_dict(
            city=new_city,
            diet=body.diet if body.diet is not None else current_prof.get("diet", "nonveg"),
            allergens=body.allergens if body.allergens is not None else current_prof.get("allergens", []),
            budget=body.budget if body.budget is not None else current_prof.get("budget", 500),
            address=body.address if body.address is not None else current_prof.get("address"),
            lat=new_lat,
            lng=new_lng,
        )
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc

    updates: dict[str, Any] = {"profile": updated_prof}
    if body.name is not None:
        updates["name"] = body.name.strip()

    await db["users"].update_one({"id": user["id"]}, {"$set": updates})
    fresh = await db["users"].find_one({"id": user["id"]}, {"_id": 0, "password_hash": 0})
    return fresh


# ---------- Restaurants & Menus ----------


@app.get("/api/restaurants")
async def list_restaurants(
    query: str | None = Query(default=None),
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    veg_only: bool | None = Query(default=None),
    veg_type: str | None = Query(default=None),
    jain_only: bool | None = Query(default=None),
    max_price: int | None = Query(default=None),
    min_rating: float | None = Query(default=None),
    max_eta_minutes: int | None = Query(default=None),
    min_spice: int | None = Query(default=None),
    max_spice: int | None = Query(default=None),
    include_closed: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=50),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return await commerce.search_restaurants(
        get_db(),
        user,
        query=query,
        city=city,
        cuisine=cuisine,
        veg_only=veg_only,
        veg_type=veg_type,
        jain_only=jain_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        min_spice=min_spice,
        max_spice=max_spice,
        include_closed=include_closed,
        respect_profile=True,
        limit=limit,
    )


@app.get("/api/restaurants/{restaurant_id}/menu")
async def get_restaurant_menu(
    restaurant_id: str,
    veg_type: str | None = Query(default=None),
    jain_only: bool | None = Query(default=None),
    max_price: int | None = Query(default=None),
    min_spice: int | None = Query(default=None),
    max_spice: int | None = Query(default=None),
    exclude_unsafe: bool = Query(default=False),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return await commerce.get_menu(
            get_db(),
            user,
            restaurant_id,
            veg_type=veg_type,
            jain_only=jain_only,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            exclude_unsafe=exclude_unsafe,
        )
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc


# ---------- Cart ----------


@app.get("/api/cart")
async def get_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return await commerce.view_cart(get_db(), user)


@app.post("/api/cart/items")
async def add_cart_item(
    body: AddToCartRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return await commerce.add_to_cart(
            get_db(),
            user,
            body.dish_id,
            quantity=body.quantity,
            mode=body.mode,
            replace_dish_id=body.replace_dish_id,
        )
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc


@app.patch("/api/cart/items/{dish_id}")
async def patch_cart_item(
    dish_id: str,
    body: UpdateCartItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return await commerce.update_cart_item(get_db(), user, dish_id, body.quantity)
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc


@app.delete("/api/cart")
async def delete_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return await commerce.clear_cart(get_db(), user)


# ---------- Orders & Status Simulator ----------


@app.post("/api/orders/preview")
async def create_order_preview(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    try:
        return await commerce.preview_order(get_db(), user)
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc


@app.post("/api/orders")
async def create_order(
    body: PlaceOrderRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return await commerce.place_order(
            get_db(),
            user,
            body.confirmation_id,
            high_value_confirmed=body.high_value_confirmed,
        )
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc


@app.get("/api/orders")
async def get_orders(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    orders = await commerce.list_orders(get_db(), user)
    return {"orders": orders}


@app.get("/api/orders/{order_id}")
async def get_order(order_id: str, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    try:
        return await commerce.track_order(get_db(), user, order_id)
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc


@app.post("/api/orders/{order_id}/advance")
async def advance_order(order_id: str, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    try:
        return await commerce.advance_order_status(get_db(), user, order_id)
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc


@app.post("/api/orders/{order_id}/cancel")
async def cancel_order_route(order_id: str, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    try:
        return await commerce.cancel_order(get_db(), user, order_id)
    except GuardrailViolation as exc:
        raise _http_from_guardrail(exc) from exc


@app.get("/api/orders/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    request: Request,
    token: str | None = Query(default=None),
) -> StreamingResponse:
    """SSE endpoint pushing live order status updates into the chat/UI (G3)."""
    auth_header = request.headers.get("authorization")
    raw_token = token
    if auth_header and auth_header.lower().startswith("bearer "):
        raw_token = auth_header.split(" ", 1)[1].strip()
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    user = await get_user_by_token(raw_token)

    async def event_gen():
        last_status = None
        for _ in range(90):
            if await request.is_disconnected():
                break
            try:
                order = await commerce.track_order(get_db(), user, order_id)
            except GuardrailViolation as exc:
                yield f"event: error\ndata: {json.dumps(exc.to_dict())}\n\n"
                break
            if order["status"] != last_status:
                last_status = order["status"]
                yield f"event: status\ndata: {json.dumps(order)}\n\n"
            if order["status"] in ("DELIVERED", "CANCELLED"):
                break
            await asyncio.sleep(2.5)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------- Genie Streaming Chat (G1 + G2) ----------


@app.post("/api/chat")
async def chat_stream(
    body: ChatRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> StreamingResponse:
    return StreamingResponse(
        stream_chat_turn(get_db(), user, body.message, body.session_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.delete("/api/chat/{session_id}")
async def reset_chat(
    session_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    await clear_chat_session(get_db(), user["id"], session_id)
    return {"status": "cleared"}


# ---------- Mount MCP Server at /mcp (no 307 redirect!) ----------

_mcp_asgi_app = build_mcp_asgi_app()
app.mount("/", _mcp_asgi_app)
