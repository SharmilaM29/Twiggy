from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from .constants import CITY_COORDS, DEFAULT_CITY, VALID_DIETS


DietType = Literal["veg", "jain", "eggetarian", "nonveg"]


class UserProfile(BaseModel):
    address: str = Field(default="City Center")
    city: str = Field(default=DEFAULT_CITY)
    lat: float | None = None
    lng: float | None = None
    diet: DietType = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=0, le=50000)

    def resolved_coords(self) -> tuple[float, float]:
        if self.lat is not None and self.lng is not None:
            return (float(self.lat), float(self.lng))
        return CITY_COORDS.get(self.city, CITY_COORDS[DEFAULT_CITY])


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=1, max_length=100)
    phone: str | None = Field(default=None, min_length=8, max_length=18, pattern=r"^[+]?[0-9 ()-]{8,18}$")
    address: str = Field(default="City Center", max_length=300)
    city: str = Field(default=DEFAULT_CITY)
    lat: float | None = None
    lng: float | None = None
    diet: DietType = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=0, le=50000)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=300)
    city: str | None = None
    lat: float | None = None
    lng: float | None = None
    diet: DietType | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=0, le=50000)


class EvalTokenRequest(BaseModel):
    diet: str = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    city: str = DEFAULT_CITY
    budget: int = Field(default=500, ge=0, le=50000)
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    name: str | None = None

    @field_validator("diet")
    @classmethod
    def check_diet_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError(f"diet must be one of {VALID_DIETS}")
        return v


class EvalTokenResponse(BaseModel):
    token: str
    user_id: str
    profile: dict[str, Any]


class AuthResponse(BaseModel):
    token: str
    user: dict[str, Any]


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=50)
    mode: Literal["add", "set"] = "add"
    replace_dish_id: str | None = None


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="default", max_length=100)


# ---------- Typed MCP Output Models ----------


class UntrustedText(BaseModel):
    text: str
    untrusted: bool = True
    injection_suspected: bool = False
    safety_notice: str


class RestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: UntrustedText
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float
    travel_minutes: int
    avg_prep_minutes: int
    eta_minutes: int
    matching_safe_dishes: int | None = None
    sample_dishes: list[dict[str, Any]] = Field(default_factory=list)


class SearchRestaurantsOutput(BaseModel):
    count: int
    city: str | None
    restaurants: list[RestaurantSummary]
    data_safety_notice: str


class DishItem(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    safe_for_user: bool
    blocked_reasons: list[str] = Field(default_factory=list)


class GetMenuOutput(BaseModel):
    restaurant: dict[str, Any]
    description: UntrustedText
    total_dishes: int
    dishes: list[DishItem]
    data_safety_notice: str


class CartItemOutput(BaseModel):
    dish_id: str
    name: str
    restaurant_id: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: int
    quantity: int
    line_total: int
    prep_minutes: int


class CartOutput(BaseModel):
    user_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    is_open: bool | None = None
    items: list[CartItemOutput] = Field(default_factory=list)
    item_count: int = 0
    subtotal: int = 0
    delivery_fee: int = 0
    tax: int = 0
    total: int = 0
    eta_minutes: int | None = None
    budget: int | None = None
    within_budget: bool = True
    requires_extra_confirmation: bool = False
    message: str | None = None


class PreviewOrderOutput(BaseModel):
    confirmation_id: str
    expires_at: str
    ttl_seconds: int
    user_id: str
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    items: list[CartItemOutput]
    subtotal: int
    delivery_fee: int
    tax: int
    total: int
    eta_minutes: int
    requires_extra_confirmation: bool
    extra_confirmation_threshold: int
    message: str


class OrderOutput(BaseModel):
    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    status: str
    items: list[CartItemOutput]
    subtotal: int
    delivery_fee: int
    tax: int
    total: int
    eta_minutes: int
    placed_at: str
    updated_at: str
    status_history: list[dict[str, Any]]
    cancellable: bool
    message: str | None = None
