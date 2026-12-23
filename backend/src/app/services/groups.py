"""Group orders: friends join by link, and each pick is checked against that friend's own diet and allergens."""

import secrets
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, Field

from app.core.exceptions import DomainError, not_found
from app.core.security import clean_name
from app.repositories import catalog, groups, users
from app.schemas.auth import Diet
from app.schemas.commerce import CartOut, DishOut, RestaurantOut
from app.services import cart as cart_service
from app.services.catalog import dish_out, orderable_restaurant, restaurant_out
from app.services.guardrails import assess, normalize_allergens

MAX_MEMBERS = 12


class JoinIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=20)


class Pick(BaseModel):
    dish_id: str
    quantity: int = Field(ge=0, le=10)


class PickLine(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int


class MemberOut(BaseModel):
    name: str
    spent: int
    picks: list[PickLine]


class GroupOut(BaseModel):
    code: str
    status: str
    host_name: str
    restaurant: RestaurantOut
    per_person_limit: int | None
    members: list[MemberOut]


def _member(name: str, diet: str, allergens: list[str]) -> dict:
    return {
        "id": secrets.token_urlsafe(16),
        "name": clean_name(name) or "Guest",
        "diet": diet,
        "allergens": normalize_allergens(allergens),
        "picks": [],
    }


async def _open_group(code: str) -> dict:
    group = await groups.get(code)
    if group is None:
        raise not_found("That group order")
    if group["status"] != "open":
        raise DomainError("GROUP_CLOSED", "The host has already closed this group order.")
    return group


def _find(group: dict, member_id: str) -> dict:
    member = next((m for m in group["members"] if secrets.compare_digest(m["id"], member_id)), None)
    if member is None:
        raise DomainError("NOT_A_MEMBER", "Join the group order first.", 403)
    return member


async def create(user: dict, restaurant_id: str, per_person_limit: int | None = None) -> tuple[GroupOut, str]:
    await orderable_restaurant(user, restaurant_id)
    host = _member(user["name"], user["profile"]["diet"], user["profile"]["allergens"])
    group = {
        "_id": secrets.token_urlsafe(9),
        "host_id": user["_id"],
        "restaurant_id": restaurant_id,
        "status": "open",
        "per_person_limit": per_person_limit,
        "members": [host],
        "expires_at": datetime.now(UTC) + timedelta(hours=12),
    }
    await groups.insert(group)
    return await view(group["_id"]), host["id"]


async def view(code: str) -> GroupOut:
    group = await groups.get(code)
    host = await users.by_id(group["host_id"]) if group else None
    if group is None or host is None:
        raise not_found("That group order")
    restaurant = await catalog.restaurant(group["restaurant_id"])
    dishes = await catalog.dishes([p["dish_id"] for m in group["members"] for p in m["picks"]])
    return GroupOut(
        code=code,
        status=group["status"],
        host_name=host["name"],
        restaurant=restaurant_out(restaurant, host),
        per_person_limit=group.get("per_person_limit"),
        members=[
            MemberOut(
                name=m["name"],
                spent=sum(dishes[p["dish_id"]]["price"] * p["quantity"] for p in m["picks"]),
                picks=[
                    PickLine(
                        dish_id=p["dish_id"],
                        name=dishes[p["dish_id"]]["name"],
                        price=dishes[p["dish_id"]]["price"],
                        quantity=p["quantity"],
                    )
                    for p in m["picks"]
                ],
            )
            for m in group["members"]
        ],
    )


async def join(code: str, data: JoinIn) -> str:
    group = await _open_group(code)
    member = _member(data.name, data.diet, data.allergens)
    taken = {m["name"].lower() for m in group["members"]}
    if member["name"].lower() in taken:
        raise DomainError("NAME_TAKEN", "Someone here already uses that name. Add an initial.")
    if not await groups.add_member(code, member, MAX_MEMBERS):
        raise DomainError("GROUP_FULL", f"A group order takes up to {MAX_MEMBERS} people.")
    return member["id"]


async def member_menu(code: str, member_id: str) -> list[DishOut]:
    group = await _open_group(code)
    member = _find(group, member_id)
    return [dish_out(d, member["diet"], member["allergens"]) for d in await catalog.menu(group["restaurant_id"])]


async def pick(code: str, member_id: str, choice: Pick) -> GroupOut:
    group = await _open_group(code)
    member = _find(group, member_id)
    dish = await catalog.dish(choice.dish_id)
    if dish is None or dish["restaurant_id"] != group["restaurant_id"]:
        raise not_found("That dish on this menu")
    if choice.quantity:
        verdict = assess(dish, member["diet"], member["allergens"])
        if not verdict.ok:
            raise DomainError(verdict.code, verdict.reason)
    picks = [p for p in member["picks"] if p["dish_id"] != choice.dish_id]
    if choice.quantity:
        picks.append(choice.model_dump())
        if limit := group.get("per_person_limit"):
            prices = await catalog.dishes([p["dish_id"] for p in picks])
            spent = sum(prices[p["dish_id"]]["price"] * p["quantity"] for p in picks)
            if spent > limit:
                raise DomainError("OVER_PERSON_LIMIT", f"That makes ₹{spent:,}. The limit per person is ₹{limit:,}.")
    if not await groups.set_picks(code, member_id, picks):
        raise DomainError("GROUP_CLOSED", "The host has already closed this group order.")
    return await view(code)


async def checkout(user: dict, code: str) -> CartOut:
    """Host only. Moves everyone's picks into the host's cart; the usual preview and yes still follow."""
    group = await _open_group(code)
    if group["host_id"] != user["_id"]:
        raise DomainError("NOT_THE_HOST", "Only the host can check out.", 403)
    if not any(m["picks"] for m in group["members"]):
        raise DomainError("CART_EMPTY", "Nobody has picked anything yet.")
    closed = await groups.close(code, user["_id"])
    if closed is None:
        raise DomainError("GROUP_CLOSED", "This group order is already closed.")
    items = [
        {**p, "eater": {"name": m["name"], "diet": m["diet"], "allergens": m["allergens"]}}
        for m in closed["members"]
        for p in m["picks"]
    ]
    return await cart_service.load_group_items(user, group["restaurant_id"], items)
