"""Shapes returned by the commerce services. The MCP tools publish these as output schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.auth import Payment


class DishOut(BaseModel):
    dish_id: str
    name: str
    price: int = Field(description="Listed menu price in rupees, before fee and tax")
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(description="0 (none) to 5 (very hot)")
    allergens: list[str]
    rating: float
    prep_minutes: int
    safe_for_you: bool = Field(description="Passes this user's diet and allergens. Decided by the server.")
    unsafe_reason: str | None = None
    image_url: str | None = Field(default=None, description="Photo of this kind of dish")


class DishHit(DishOut):
    eta_minutes: int
    payable: int = Field(description="Full bill in rupees for the requested quantity, with fee and tax")


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    summary: str
    cuisine: str
    city: str
    rating: float
    price_band: int
    is_open: bool = Field(description="Whether it takes orders right now")
    open_hours: str = Field(description="Usual hours, for information only")
    distance_km: float
    travel_minutes: int
    image_url: str | None = Field(default=None, description="Photo typical of the cuisine, not of this place")


class RestaurantCard(RestaurantOut):
    dish_count: int
    suitable_count: int = Field(description="Dishes that pass this user's diet and allergens")


class RestaurantHit(RestaurantOut):
    matching_dishes: list[DishHit]


class NoMatch(BaseModel):
    explanation: str = Field(description="Why nothing matched, computed from the catalogue")
    can_relax: list[str] = Field(description="Filters the user could loosen to get results")
    alternatives: list[DishHit] = Field(description="Closest dishes that are safe for this user")
    alternative_restaurants: dict[str, str] = Field(description="Restaurant name for each alternative dish_id")


class SearchResult(BaseModel):
    restaurants: list[RestaurantHit]
    total_matching_dishes: int
    no_match: NoMatch | None = None


class MenuResult(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: str
    spice_level: int
    allergens: list[str]
    for_person: str | None = Field(default=None, description="Set only on group orders")
    image_url: str | None = None


class SafetyCheck(BaseModel):
    label: str
    ok: bool
    detail: str


class CartOut(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartLine] = []
    item_total: int = 0
    delivery_fee: int = 0
    taxes: int = 0
    total: int = 0
    eta_minutes: int | None = None
    max_total: int | None = Field(default=None, description="Spending cap the user stated for this order")
    avoiding: list[str] = Field(default=[], description="Allergens being avoided on this cart")
    safety: list[SafetyCheck] = []


class PreviewOut(BaseModel):
    confirmation_id: str = Field(description="Pass to place_order only after the user says yes")
    expires_at: datetime
    cart: CartOut
    delivery_address: str
    payment_method: Payment
    warnings: list[str] = []
    requires_second_confirmation: bool = Field(description="True above ₹2,000: the user must agree twice")
    next_step: str


class OrderEvent(BaseModel):
    status: str
    at: datetime


class OrderOut(BaseModel):
    order_id: str
    status: Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    restaurant_name: str
    items: list[CartLine]
    total: int
    delivery_address: str
    payment_method: Payment
    eta_minutes: int
    placed_at: datetime
    timeline: list[OrderEvent]
    can_cancel: bool


class UsualOut(BaseModel):
    """What this user orders most, already re-checked against today's profile."""

    restaurant_name: str
    restaurant_id: str
    dish: DishOut
    times_ordered: int
    orderable_now: bool


class UsualsResult(BaseModel):
    usuals: list[UsualOut]
