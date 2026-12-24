"""Cart edits. A cart holds one restaurant's dishes and belongs to one user."""

import asyncio
import copy

from app.config.constants import HIGH_VALUE_LIMIT, MAX_QUANTITY
from app.core.exceptions import DomainError, not_found
from app.core.pricing import bill, travel_minutes
from app.repositories import carts, catalog
from app.schemas.commerce import CartLine, CartOut, SafetyCheck
from app.services import photos
from app.services.catalog import _clean_dish_name, distance_to, orderable_restaurant
from app.services.guardrails import Verdict, assess, normalize_allergens

_WRITE_ATTEMPTS = 5
_DIET_CODES = {"DIET_BLOCKED", "ONION_GARLIC_BLOCKED"}


def verdict_for(line: dict, dish: dict, user: dict, cart: dict) -> Verdict:
    """Check a line against whoever will eat it: a named friend on a group order, otherwise the owner."""
    if eater := line.get("eater"):
        return assess(dish, eater["diet"], eater["allergens"])
    p = user["profile"]
    verdict = assess(dish, p["diet"], sorted({*p["allergens"], *cart["exclude_allergens"]}))
    if verdict.ok and cart.get("no_onion_garlic") and not dish["jain_friendly"]:
        return Verdict(
            "blocked", "ONION_GARLIC_BLOCKED", f"{dish['name']} isn't listed as made without onion and garlic."
        )
    return verdict


def _state_limits(
    cart: dict, exclude_allergens: list[str] | None, max_total: int | None, no_onion_garlic: bool | None
) -> None:
    """Record what the user said about this order. None leaves a limit as it was."""
    # Stated allergens only ever add to the list, so a later call can't quietly drop one.
    cart["exclude_allergens"] = sorted({*cart["exclude_allergens"], *normalize_allergens(exclude_allergens or [])})
    if max_total is not None:
        cart["max_total"] = max_total or None  # Zero means the user dropped the cap
    if no_onion_garlic is not None:
        cart["no_onion_garlic"] = no_onion_garlic


async def set_limits(
    user: dict,
    exclude_allergens: list[str] | None = None,
    max_total: int | None = None,
    no_onion_garlic: bool | None = None,
) -> dict:
    """Apply limits stated after the dishes were added, so the final check sees them too."""
    for _ in range(_WRITE_ATTEMPTS):
        cart = await carts.get(user["_id"])
        before = copy.deepcopy(cart)
        _state_limits(cart, exclude_allergens, max_total, no_onion_garlic)
        if cart == before or not cart["items"]:
            return before
        if await carts.save(cart):
            return await carts.get(user["_id"])
    raise DomainError("CART_BUSY", "The cart is being changed elsewhere. Try again.")


def _refuse(verdict: Verdict) -> DomainError:
    return DomainError(verdict.code, verdict.reason)


def _check_quantity(quantity: int, lowest: int) -> None:
    if not lowest <= quantity <= MAX_QUANTITY:
        raise DomainError("BAD_QUANTITY", f"Quantity must be between {lowest} and {MAX_QUANTITY}.", 422)


async def add(
    user: dict,
    dish_id: str,
    quantity: int = 1,
    exclude_allergens: list[str] | None = None,
    max_total: int | None = None,
    replace_cart: bool = False,
    restaurant_id: str | None = None,
    no_onion_garlic: bool | None = None,
) -> CartOut:
    _check_quantity(quantity, 1)
    dish = await catalog.dish(dish_id.strip().upper())
    if dish is None:
        raise not_found(f"Dish {dish_id[:20]}")
    if restaurant_id and restaurant_id.strip().upper() != dish["restaurant_id"]:
        raise DomainError("WRONG_RESTAURANT", f"{dish['name']} isn't on that restaurant's menu.", 422)
    for _ in range(_WRITE_ATTEMPTS):
        cart = await carts.get(user["_id"])
        if replace_cart:
            cart = {**carts.empty(user["_id"]), "version": cart["version"]}
        _state_limits(cart, exclude_allergens, max_total, no_onion_garlic)
        verdict = verdict_for({}, dish, user, cart)
        if not verdict.ok:
            raise _refuse(verdict)
        restaurant = await orderable_restaurant(user, dish["restaurant_id"])
        if cart["items"] and cart["restaurant_id"] != restaurant["_id"]:
            held = await render(user, cart)
            food = ", ".join(f"{i.quantity} × {i.name}" for i in held.items)
            raise DomainError(
                "DIFFERENT_RESTAURANT",
                f"The cart holds {food} from {held.restaurant_name}, and an order comes from one restaurant. "
                "Ask the user whether to replace it, then retry with replace_cart=true.",
            )
        cart["restaurant_id"] = restaurant["_id"]
        line = next((i for i in cart["items"] if i["dish_id"] == dish["_id"] and not i.get("eater")), None)
        if line:
            _check_quantity(line["quantity"] + quantity, 1)
            line["quantity"] += quantity
        else:
            cart["items"].append({"dish_id": dish["_id"], "quantity": quantity})
        if await carts.save(cart):
            return await render(user, cart)
    raise DomainError("CART_BUSY", "The cart is being changed elsewhere. Try again.")


async def set_quantity(user: dict, dish_id: str, quantity: int) -> CartOut:
    """Set the exact quantity of a dish already in the cart. Zero removes it."""
    _check_quantity(quantity, 0)
    key = dish_id.strip().upper()
    for _ in range(_WRITE_ATTEMPTS):
        cart = await carts.get(user["_id"])
        lines = [i for i in cart["items"] if i["dish_id"] == key]
        if not lines:
            raise not_found(f"Dish {key[:20]} in the cart")
        if quantity == 0:
            cart["items"] = [i for i in cart["items"] if i["dish_id"] != key]
        else:
            lines[0]["quantity"] = quantity
        if not cart["items"]:
            cart["restaurant_id"] = None
        if await carts.save(cart):
            return await render(user, cart)
    raise DomainError("CART_BUSY", "The cart is being changed elsewhere. Try again.")


async def clear(user: dict) -> CartOut:
    for _ in range(_WRITE_ATTEMPTS):
        cart = await carts.get(user["_id"])
        if await carts.save({**carts.empty(user["_id"]), "version": cart["version"]}):
            return CartOut()
    raise DomainError("CART_BUSY", "The cart is being changed elsewhere. Try again.")


async def load_group_items(user: dict, restaurant_id: str, items: list[dict]) -> CartOut:
    """Replace the cart with a group's picks. Only the group service may name who eats what."""
    await orderable_restaurant(user, restaurant_id)
    for _ in range(_WRITE_ATTEMPTS):
        cart = await carts.get(user["_id"])
        new = {**carts.empty(user["_id"]), "version": cart["version"]}
        new |= {"restaurant_id": restaurant_id, "items": items}
        if await carts.save(new):
            return await render(user, new)
    raise DomainError("CART_BUSY", "The cart is being changed elsewhere. Try again.")


async def view(user: dict) -> CartOut:
    return await render(user, await carts.get(user["_id"]))


async def render(user: dict, cart: dict) -> CartOut:
    p = user["profile"]
    avoiding = sorted({*p["allergens"], *cart["exclude_allergens"]})
    if not cart["items"]:
        return CartOut(max_total=cart["max_total"], avoiding=avoiding)
    dishes, restaurant = await asyncio.gather(
        catalog.dishes([i["dish_id"] for i in cart["items"]]), catalog.restaurant(cart["restaurant_id"])
    )
    km = distance_to(user, restaurant)
    lines, problems, slowest = [], [], 0
    for item in cart["items"]:
        d = dishes[item["dish_id"]]
        slowest = max(slowest, d["prep_minutes"])
        verdict = verdict_for(item, d, user, cart)
        if not verdict.ok:
            problems.append(verdict)
        lines.append(
            CartLine(
                dish_id=d["_id"],
                name=_clean_dish_name(d["name"]),
                quantity=item["quantity"],
                unit_price=d["price"],
                line_total=d["price"] * item["quantity"],
                veg_type=d["veg_type"],
                spice_level=d["spice_level"],
                allergens=d.get("allergens") or [],
                for_person=(item.get("eater") or {}).get("name"),
                image_url=photos.for_dish(d["name"]),
            )
        )
    money = bill(sum(line.line_total for line in lines), km)
    total = money["total"]
    is_group = any(line.for_person for line in lines)
    diet_issue = next((v.reason for v in problems if v.code in _DIET_CODES), None)
    allergen_issue = next((v.reason for v in problems if v.code not in _DIET_CODES), None)
    who = "each person's" if is_group else "your"
    cap = cart["max_total"] or p["budget"]
    cap_name = "the limit you set" if cart["max_total"] else "your usual budget"
    safety = [
        SafetyCheck(label="Diet", ok=not diet_issue, detail=diet_issue or f"Every dish fits {who} diet"),
        SafetyCheck(
            label="Allergens",
            ok=not allergen_issue,
            detail=allergen_issue
            or (
                f"Checked against {who} allergens"
                if is_group
                else f"No {', '.join(a.replace('_', ' ') for a in avoiding)} on any label"
                if avoiding
                else "You haven't listed any"
            ),
        ),
        SafetyCheck(
            label="Budget",
            ok=total <= cap,
            detail=f"₹{total:,} is {'within' if total <= cap else 'over'} {cap_name} of ₹{cap:,}",
        ),
        SafetyCheck(
            label="Restaurant",
            ok=restaurant["is_open"],
            detail="Open and taking orders" if restaurant["is_open"] else "Closed right now",
        ),
    ]
    if total > HIGH_VALUE_LIMIT:
        safety.append(
            SafetyCheck(label="Large order", ok=False, detail=f"Over ₹{HIGH_VALUE_LIMIT:,}, so we ask you twice")
        )
    return CartOut(
        restaurant_id=restaurant["_id"],
        restaurant_name=restaurant["name"],
        items=lines,
        **money,
        eta_minutes=slowest + travel_minutes(km),
        max_total=cart["max_total"],
        avoiding=avoiding,
        safety=safety,
    )


async def check_ready(user: dict, cart: dict) -> CartOut:
    """Re-run every hard rule. Called at preview and again at placement."""
    if not cart["items"]:
        raise DomainError("CART_EMPTY", "The cart is empty.")
    await orderable_restaurant(user, cart["restaurant_id"])
    dishes = await catalog.dishes([i["dish_id"] for i in cart["items"]])
    for item in cart["items"]:
        verdict = verdict_for(item, dishes[item["dish_id"]], user, cart)
        if not verdict.ok:
            raise _refuse(verdict)
    out = await render(user, cart)
    if cart["max_total"] is not None and out.total > cart["max_total"]:
        raise DomainError(
            "OVER_STATED_LIMIT",
            f"The bill is ₹{out.total:,} with fee and tax, over the ₹{cart['max_total']:,} limit the user set.",
        )
    return out
