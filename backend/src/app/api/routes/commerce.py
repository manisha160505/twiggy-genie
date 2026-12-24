import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.api.dependencies import CurrentUser
from app.api.sse import sse
from app.repositories import audit
from app.schemas.commerce import CartOut, MenuResult, OrderOut, PreviewOut, RestaurantCard, SearchResult
from app.services import cart, catalog, orders, suggestions

router = APIRouter(tags=["commerce"])


class AddIn(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = False


class QuantityIn(BaseModel):
    quantity: int = Field(ge=0, le=50)


class PlaceIn(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


@router.get("/restaurants")
async def search(
    user: CurrentUser,
    query: str = "",
    cuisine: str | None = None,
    veg_only: bool = False,
    max_price: Annotated[int | None, Query(ge=1)] = None,
    max_total: Annotated[int | None, Query(ge=1)] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    max_eta_minutes: Annotated[int | None, Query(ge=1)] = None,
    sort: Literal["rating", "price", "eta"] = "rating",
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> SearchResult:
    return await catalog.search(
        user,
        query=query,
        cuisine=cuisine,
        veg_only=veg_only,
        max_price=max_price,
        max_total=max_total,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        sort=sort,
        limit=limit,
    )


@router.get("/browse")
async def browse(user: CurrentUser) -> list[RestaurantCard]:
    return await catalog.browse(user)


@router.get("/restaurants/{restaurant_id}/menu")
async def menu(user: CurrentUser, restaurant_id: str) -> MenuResult:
    return await catalog.menu(user, restaurant_id)


@router.get("/cart")
async def view_cart(user: CurrentUser) -> CartOut:
    return await cart.view(user)


@router.post("/cart/items")
async def add_item(user: CurrentUser, data: AddIn) -> CartOut:
    return await cart.add(user, data.dish_id, data.quantity, replace_cart=data.replace_cart)


@router.patch("/cart/items/{dish_id}")
async def set_item(user: CurrentUser, dish_id: str, data: QuantityIn) -> CartOut:
    return await cart.set_quantity(user, dish_id, data.quantity)


@router.delete("/cart")
async def clear_cart(user: CurrentUser) -> CartOut:
    return await cart.clear(user)


@router.post("/orders/preview")
async def preview(user: CurrentUser) -> PreviewOut:
    return await orders.preview(user)


@router.post("/orders", status_code=201)
async def place(user: CurrentUser, data: PlaceIn) -> OrderOut:
    return await orders.place(user, data.confirmation_id, data.confirm_high_value)


@router.get("/orders")
async def history(user: CurrentUser) -> list[OrderOut]:
    return await orders.history(user)


@router.get("/orders/{order_id}")
async def track(user: CurrentUser, order_id: str) -> OrderOut:
    return await orders.track(user, order_id)


@router.post("/orders/{order_id}/cancel")
async def cancel(user: CurrentUser, order_id: str) -> OrderOut:
    return await orders.cancel(user, order_id)


@router.get("/orders/{order_id}/events")
async def order_events(user: CurrentUser, order_id: str):
    """Live status. Pushes the order each time it changes and ends when it is finished."""
    first = await orders.track(user, order_id)

    async def changes() -> AsyncIterator[dict]:
        order, last = first, None
        while True:
            if order.status != last:
                last = order.status
                yield order.model_dump(mode="json")
            if order.status in ("DELIVERED", "CANCELLED"):
                return
            await asyncio.sleep(2)
            order = await orders.track(user, order_id)

    return sse(changes())


@router.get("/suggestions")
async def opening_prompts(user: CurrentUser) -> dict:
    return await suggestions.for_user(user)


@router.get("/activity")
async def activity(user: CurrentUser) -> list[dict]:
    return await audit.recent(user["_id"])
