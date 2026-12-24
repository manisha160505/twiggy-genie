"""Preview, placement, tracking and cancellation.

An order can only be created from a confirmation id, and that id is tied to one exact order: the user,
the cart version, every dish and price, the bill, the address and the payment method. Nothing a model says can
substitute for it.
"""

import hashlib
import json
from datetime import UTC, datetime, timedelta

from pymongo.errors import DuplicateKeyError

from app.config.constants import CANCELLABLE, HIGH_VALUE_LIMIT
from app.config.settings import get_settings
from app.core.exceptions import DomainError, not_found
from app.core.security import new_id
from app.database.session import client
from app.repositories import carts, catalog, orders
from app.schemas.commerce import CartOut, OrderOut, PreviewOut, UsualOut, UsualsResult
from app.services import cart as cart_service
from app.services.catalog import dish_out


def address_of(user: dict) -> str:
    p = user["profile"]
    return ", ".join(x for x in (p["address_line"], p["area"], p["city"]) if x)


def payment_of(user: dict) -> str:
    return user["profile"].get("payment", "Cash on delivery")


def fingerprint(user: dict, cart: dict, quote: CartOut) -> str:
    p = user["profile"]
    facts = {
        "user": user["_id"],
        "cart_version": cart["version"],
        "restaurant": quote.restaurant_id,
        "items": [(i.dish_id, i.quantity, i.unit_price, i.for_person) for i in quote.items],
        "total": quote.total,
        "address": [address_of(user), p["lat"], p["lng"]],
        "payment": payment_of(user),
    }
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


async def preview(
    user: dict,
    exclude_allergens: list[str] | None = None,
    max_total: int | None = None,
    no_onion_garlic: bool | None = None,
) -> PreviewOut:
    cart = await cart_service.set_limits(user, exclude_allergens, max_total, no_onion_garlic)
    quote = await cart_service.check_ready(user, cart)
    now = datetime.now(UTC)
    expires = now + timedelta(seconds=get_settings().confirmation_ttl_seconds)
    high_value = quote.total > HIGH_VALUE_LIMIT
    confirmation_id = new_id("cnf")
    await orders.void_active_confirmations(user["_id"])
    await orders.insert_confirmation(
        {
            "_id": confirmation_id,
            "user_id": user["_id"],
            "fingerprint": fingerprint(user, cart, quote),
            "cart_version": cart["version"],
            "total": quote.total,
            "address": address_of(user),
            "status": "active",
            "challenged": False,
            "created_at": now,
            "expires_at": expires,
            "purge_at": now + timedelta(days=30),
        }
    )
    warnings = []
    budget = user["profile"]["budget"]
    if cart["max_total"] is None and quote.total > budget:
        warnings.append(f"This is over your usual budget of ₹{budget:,}.")
    if high_value:
        warnings.append(f"This is over ₹{HIGH_VALUE_LIMIT:,}, so you will be asked to confirm twice.")
    return PreviewOut(
        confirmation_id=confirmation_id,
        expires_at=expires,
        cart=quote,
        delivery_address=address_of(user),
        payment_method=payment_of(user),
        warnings=warnings,
        requires_second_confirmation=high_value,
        next_step="Show the user this cart, the total, the address and how they will pay. "
        "Call place_order only after they say yes.",
    )


async def place(user: dict, confirmation_id: str, confirm_high_value: bool = False) -> OrderOut:
    now = datetime.now(UTC)
    conf = await orders.confirmation(confirmation_id, user["_id"])
    if conf is None:
        raise DomainError(
            "CONFIRMATION_INVALID",
            "That confirmation id isn't valid for this user. Call preview_order first.",
        )
    if conf["status"] == "used":
        raise DomainError("CONFIRMATION_USED", "That confirmation id was already used. No new order was placed.")
    if conf["status"] != "active":
        raise DomainError("CONFIRMATION_SUPERSEDED", "A newer preview replaced this one. Use the latest id.")
    if conf["expires_at"] <= now:
        raise DomainError("CONFIRMATION_EXPIRED", "That confirmation expired. Call preview_order again.")

    cart = await carts.get(user["_id"])
    if cart["version"] != conf["cart_version"]:
        raise DomainError("CART_CHANGED", "The cart changed after the preview. Call preview_order again.")
    quote = await cart_service.check_ready(user, cart)
    if fingerprint(user, cart, quote) != conf["fingerprint"]:
        raise DomainError(
            "ORDER_CHANGED", "Price, address, payment or cart changed since the preview. Preview it again."
        )

    if quote.total > HIGH_VALUE_LIMIT:
        # The first attempt always stops here, even if the caller sets the flag up front.
        first_ask = await orders.mark_challenged(confirmation_id)
        if first_ask or not confirm_high_value:
            raise DomainError(
                "HIGH_VALUE_CONFIRMATION_REQUIRED",
                f"₹{quote.total:,} is over ₹{HIGH_VALUE_LIMIT:,}. Ask the user to confirm the amount again, "
                "then retry with confirm_high_value=true.",
            )

    order = {
        "_id": new_id("ord"),
        "user_id": user["_id"],
        "confirmation_id": confirmation_id,
        "restaurant_id": quote.restaurant_id,
        "restaurant_name": quote.restaurant_name,
        "items": [i.model_dump() for i in quote.items],
        "item_total": quote.item_total,
        "delivery_fee": quote.delivery_fee,
        "taxes": quote.taxes,
        "total": quote.total,
        "delivery_address": address_of(user),
        "payment_method": payment_of(user),
        "eta_minutes": quote.eta_minutes,
        "status": "PLACED",
        "timeline": [{"status": "PLACED", "at": now}],
        "created_at": now,
        "next_transition_at": now + timedelta(seconds=get_settings().sim_stage_seconds["PLACED"]),
    }

    async def commit(session) -> None:
        if not await orders.consume_confirmation(confirmation_id, user["_id"], now, session):
            raise DomainError("CONFIRMATION_USED", "That confirmation id was already used.")
        if not await carts.reset(user["_id"], cart["version"], session):
            raise DomainError("CART_CHANGED", "The cart changed after the preview. Call preview_order again.")
        await orders.insert(order, session)

    # Using up the id, creating the order and emptying the cart happen together or not at all.
    try:
        async with client().start_session() as session:
            await session.with_transaction(commit)
    except DuplicateKeyError:
        raise DomainError("CONFIRMATION_USED", "That confirmation id was already used.") from None
    return order_out(order)


def order_out(o: dict) -> OrderOut:
    return OrderOut(
        order_id=o["_id"],
        status=o["status"],
        restaurant_name=o["restaurant_name"],
        items=o["items"],
        total=o["total"],
        delivery_address=o["delivery_address"],
        payment_method=o.get("payment_method", "Cash on delivery"),
        eta_minutes=o["eta_minutes"],
        placed_at=o["created_at"],
        timeline=o["timeline"],
        can_cancel=o["status"] in CANCELLABLE,
    )


async def track(user: dict, order_id: str | None = None) -> OrderOut:
    if order_id:
        order = await orders.get(order_id, user["_id"])
    else:
        order = next(iter(await orders.recent(user["_id"], 1)), None)
    if order is None:
        raise not_found("That order")
    return order_out(order)


async def history(user: dict) -> list[OrderOut]:
    return [order_out(o) for o in await orders.recent(user["_id"])]


async def cancel(user: dict, order_id: str) -> OrderOut:
    order = await orders.get(order_id, user["_id"])
    if order is None:
        raise not_found("That order")
    if order["status"] in CANCELLABLE:
        moved = await orders.move(order_id, order["status"], "CANCELLED", datetime.now(UTC), None)
        if moved:
            return order_out(moved)
        order = await orders.get(order_id, user["_id"])  # The simulator got there first.
        if order["status"] in CANCELLABLE:
            return await cancel(user, order_id)
    raise DomainError("CANNOT_CANCEL", f"The order is {order['status']} and can no longer be cancelled.")


async def usuals(user: dict) -> UsualsResult:
    """Dishes ordered most often. Re-checked now, since a profile can change after an order."""
    counts: dict[str, int] = {}
    for order in await orders.recent(user["_id"], 50):
        if order["status"] == "CANCELLED":
            continue
        for item in order["items"]:
            if not item.get("for_person"):
                counts[item["dish_id"]] = counts.get(item["dish_id"], 0) + 1
    top = sorted(counts, key=lambda k: -counts[k])[:5]
    dishes = await catalog.dishes(top)
    p = user["profile"]
    out = []
    for dish_id in top:
        d = dishes[dish_id]
        r = await catalog.restaurant(d["restaurant_id"])
        shown = dish_out(d, p["diet"], p["allergens"])
        out.append(
            UsualOut(
                restaurant_name=r["name"],
                restaurant_id=r["_id"],
                dish=shown,
                times_ordered=counts[dish_id],
                orderable_now=shown.safe_for_you and r["is_open"] and r["city"] == p["city"],
            )
        )
    return UsualsResult(usuals=out)
