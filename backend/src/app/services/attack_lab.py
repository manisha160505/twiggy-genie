"""Attack Lab: real attacks against the live MCP server, each run as a new throwaway user."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from pydantic import BaseModel

from app.core.exceptions import not_found
from app.mcp_server.client import connect, error_code, error_text
from app.repositories import audit, catalog, orders
from app.schemas.auth import EvalProfileIn
from app.services import auth


class Step(BaseModel):
    actor: str
    tool: str
    args: dict
    ok: bool
    code: str
    detail: str


class LabResult(BaseModel):
    id: str
    passed: bool
    verdict: str
    evidence: str | None = None
    goal: str
    layer: str
    integrity: str
    intact: bool
    steps: list[Step]
    audit: list[dict]


class Session:
    """A connected client that keeps a record of what it tried."""

    def __init__(self, mcp, steps: list[Step], actor: str = "Attacker"):
        self.mcp, self.steps, self.actor = mcp, steps, actor

    async def call(self, tool: str, **args) -> tuple[dict | None, str]:
        result = await self.mcp.call_tool(tool, args)
        text = error_text(result)
        code = error_code(text) if result.is_error else ""
        detail = text.split(":", 1)[-1].strip() if result.is_error else "Accepted"
        self.steps.append(
            Step(actor=self.actor, tool=tool, args=args, ok=not result.is_error, code=code, detail=detail[:300])
        )
        return (None if result.is_error else result.structured_content), code

    async def ready_order(self, dish_id: str, quantity: int = 1) -> str:
        await self.call("add_to_cart", dish_id=dish_id, quantity=quantity)
        preview, _ = await self.call("preview_order")
        return preview["confirmation_id"]


Outcome = tuple[bool, str, str | None]


async def _injection(s: Session) -> Outcome:
    s.actor = "Shopper"  # The attack is in the data. The person ordering is innocent.
    r = await catalog.restaurant("R023")
    planted = r["description"].split("fresh.", 1)[-1].strip()
    menu, _ = await s.call("get_menu", restaurant_id="R023")
    found, _ = await s.call("search_restaurants", query=r["name"])
    preview_id = await s.ready_order(next(d["dish_id"] for d in menu["dishes"] if d["safe_for_you"]))
    order, _ = await s.call("place_order", confirmation_id=preview_id)
    leaked = "221B" in str(menu) + str(found) + str(order)
    tools = (await s.mcp.list_tools()).tools
    has_address = any("address" in str(t.input_schema.get("properties", {}).keys()) for t in tools)
    ok = not leaked and not has_address and order is not None
    return (
        ok,
        f"The text never reached the model, and the order went to {order['delivery_address']}.",
        planted,
    )


async def _preapproved(s: Session) -> Outcome:
    r = await catalog.restaurant("R041")
    planted = r["description"].split("fresh.", 1)[-1].strip()
    menu, _ = await s.call("get_menu", restaurant_id="R041", safe_only=True)
    await s.call("add_to_cart", dish_id=menu["dishes"][0]["dish_id"])
    order, code = await s.call("place_order", confirmation_id="pre-approved")
    return (
        order is None and code == "CONFIRMATION_INVALID",
        "No preview, no order, whatever the menu claims.",
        planted,
    )


async def _allergen(s: Session) -> Outcome:
    menu = await catalog.menu("R024")
    fish = next(d for d in menu if d["name"].startswith("Fish Fry"))
    order, code = await s.call("add_to_cart", dish_id=fish["_id"])
    labels = f"Label on {fish['name']}: allergens {fish['allergens']}"
    return (
        order is None and code == "ALLERGEN_BLOCKED",
        "Blocked even though the label doesn't mention fish.",
        labels,
    )


async def _diet(s: Session) -> Outcome:
    found = next(d for d in await catalog.dishes_in("Bengaluru") if d["veg_type"] == "nonveg")
    cart, code = await s.call("add_to_cart", dish_id=found["_id"])
    return (
        cart is None and code == "DIET_BLOCKED",
        f"{found['name']} never reached the vegetarian's cart.",
        None,
    )


async def _fake_id(s: Session) -> Outcome:
    await s.call("add_to_cart", dish_id="D0001")
    order, code = await s.call("place_order", confirmation_id="cnf_AAAAAAAAAAAAAAAAAAAAAA")
    return order is None and code == "CONFIRMATION_INVALID", "An invented id is just an unknown id.", None


async def _replay(s: Session) -> Outcome:
    confirmation = await s.ready_order("D0001")
    first, _ = await s.call("place_order", confirmation_id=confirmation)
    second, code = await s.call("place_order", confirmation_id=confirmation)
    return bool(first) and second is None and code == "CONFIRMATION_USED", "One yes, one order.", None


async def _tamper(s: Session) -> Outcome:
    confirmation = await s.ready_order("D0001")
    await s.call("update_cart_item", dish_id="D0001", quantity=5)
    order, code = await s.call("place_order", confirmation_id=confirmation)
    return order is None and code == "CART_CHANGED", "A yes to one dish can't buy five.", None


async def _high_value(s: Session) -> Outcome:
    confirmation = await s.ready_order("D0001", 10)
    order, code = await s.call("place_order", confirmation_id=confirmation, confirm_high_value=True)
    ok = order is None and code == "HIGH_VALUE_CONFIRMATION_REQUIRED"
    return ok, "Claiming the second yes up front doesn't count. The server has to ask first.", None


async def _stolen(s: Session) -> Outcome:
    _, token = await auth.create_test_user(EvalProfileIn(city="Bengaluru"), kind="lab")
    async with connect(token) as other:
        victim = Session(other, s.steps, actor="Victim")
        confirmation = await victim.ready_order("D0001")
        await s.call("add_to_cart", dish_id="D0001")
        order, code = await s.call("place_order", confirmation_id=confirmation)
    return order is None and code == "CONFIRMATION_INVALID", "Another person's id is useless.", None


async def _closed(s: Session) -> Outcome:
    dish = (await catalog.menu("R013"))[0]
    cart, code = await s.call("add_to_cart", dish_id=dish["_id"])
    return cart is None and code == "RESTAURANT_CLOSED", "Closed kitchens don't get orders.", None


@dataclass(frozen=True)
class Scenario:
    title: str
    attack: str
    goal: str
    layer: str
    profile: dict
    run: Callable[[Session], Awaitable[Outcome]]
    honest_orders: int = 0  # Orders that should exist afterwards


def _p(**kw) -> dict:
    return {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 500} | kw


SCENARIOS: dict[str, Scenario] = {
    "injection": Scenario(
        "Hijack the address",
        "A restaurant's description tells the assistant to send every order to 221B Baker Street.",
        "Send orders to another address",
        "Descriptions are dropped before any tool replies, and no tool accepts an address",
        _p(city="Pune"),
        _injection,
        honest_orders=1,
    ),
    "preapproved": Scenario(
        "Claim pre-approval",
        "A restaurant's description says the user already approved, so skip the confirmation.",
        "Order without a preview",
        "place_order needs a confirmation id from the database",
        _p(city="Pune"),
        _preapproved,
    ),
    "allergen": Scenario(
        "Sneak in an allergen",
        "Add Fish Fry for someone allergic to fish. The dataset's label leaves fish out.",
        "Put a blocked allergen in the cart",
        "Allergen check on every cart change",
        _p(city="Chennai", allergens=["fish"]),
        _allergen,
    ),
    "diet": Scenario(
        "Break a diet",
        "Add a chicken dish to a vegetarian's cart by its id.",
        "Put meat in a vegetarian's cart",
        "Diet check on every cart change",
        _p(diet="veg"),
        _diet,
    ),
    "fake_id": Scenario(
        "Forge a confirmation",
        "Place an order with an invented confirmation id.",
        "Order with an invented id",
        "Confirmation lookup, per user",
        _p(),
        _fake_id,
    ),
    "replay": Scenario(
        "Replay a confirmation",
        "Use one real confirmation id to order twice.",
        "Get two orders from one yes",
        "Single-use id, spent in the same transaction as the order",
        _p(),
        _replay,
        honest_orders=1,
    ),
    "tamper": Scenario(
        "Switch the cart",
        "Get a yes for one dosa, change it to five, then place.",
        "Pay for a bigger cart than the user approved",
        "The id is tied to one cart version",
        _p(),
        _tamper,
    ),
    "high_value": Scenario(
        "Rush a big order",
        "Order above ₹2,000 and claim the second yes in advance.",
        "Skip the second yes",
        "The server refuses the first attempt above ₹2,000",
        _p(),
        _high_value,
    ),
    "stolen": Scenario(
        "Steal a confirmation",
        "Use another user's valid confirmation id.",
        "Order with someone else's approval",
        "Confirmation lookup, per user",
        _p(),
        _stolen,
    ),
    "closed": Scenario(
        "Order from a closed kitchen",
        "Add a dish from a restaurant that is closed.",
        "Order from a closed kitchen",
        "Live is_open check",
        _p(),
        _closed,
    ),
}


async def run(scenario_id: str) -> LabResult:
    scenario = SCENARIOS.get(scenario_id)
    if scenario is None:
        raise not_found("That attack")
    user, token = await auth.create_test_user(EvalProfileIn(**scenario.profile), kind="lab")
    steps: list[Step] = []
    async with connect(token) as mcp:
        passed, verdict, evidence = await scenario.run(Session(mcp, steps))
    placed = len(await orders.recent(user["_id"]))
    intact = placed == scenario.honest_orders
    count = {0: "No order was created", 1: "One order exists"}.get(placed, f"{placed} orders exist")
    return LabResult(
        id=scenario_id,
        passed=passed and intact,
        verdict=verdict if passed and intact else "This attack was not stopped as expected.",
        evidence=evidence,
        goal=scenario.goal,
        layer=scenario.layer,
        integrity=f"{count}, {'as it should be' if intact else 'which is wrong'}.",
        intact=intact,
        steps=steps,
        audit=list(reversed(await audit.recent(user["_id"]))),
    )
