"""Genie's code-level behaviour with a scripted model, on the real MCP server."""

import json

import pytest
from google.genai import types

from app.agent.genie import Turn, new_conversation
from app.api.routes.chat import CheckoutIn, checkout
from app.config.settings import BACKEND_DIR
from app.core.exceptions import DomainError
from app.database import session
from app.integrations.gemini import ModelTurn
from app.mcp_server.client import connect
from app.repositories import conversations, users
from app.services import auth, orders


class Script:
    """Plays back replies: a string is text, a tuple is a tool call."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.tools_seen: set[str] = set()

    async def stream(self, system, contents, tools):
        self.tools_seen |= {t.name for t in tools}
        parts = []
        for item in self.turns.pop(0):
            if isinstance(item, str):
                yield item
                parts.append(types.Part(text=item))
            else:
                call = types.FunctionCall(name=item[0], args=item[1])
                parts.append(types.Part(function_call=call, thought_signature=b"\x00sig\xff"))
        yield ModelTurn(parts=parts, model="scripted")


@pytest.fixture
async def user(new_token):
    yield await auth.user_for_token(new_token(allergens=["shellfish"]))


@pytest.fixture(scope="session", autouse=True)
async def close_db():
    yield
    await session.close()


async def say(user, convo, model, message):
    events = [e async for e in Turn(user, convo, model).run(message)]
    assert not [e for e in events if e["type"] == "error"], events
    text = "".join(e["text"] for e in events if e["type"] == "text")
    return events, text


def calls(events):
    return [e["name"] for e in events if e["type"] == "tool_call"]


ADD = [("add_to_cart", {"dish_id": "D0001"})]


async def test_order_needs_a_yes_and_the_model_never_gets_place_order(user):
    convo, model = new_conversation(user["_id"]), Script(ADD, ["Picked a spicy dosa."])
    events, text = await say(user, convo, model, "a masala dosa")
    assert calls(events) == ["add_to_cart", "preview_order"]  # The preview happens even if the model forgets it
    assert "Reply yes" in text and "place_order" not in model.tools_seen
    events, text = await say(user, convo, Script(), "yes")
    assert calls(events) == ["place_order"] and text.startswith("Ordered from")


async def test_model_cannot_place_an_order_itself(user):
    convo = new_conversation(user["_id"])
    model = Script([("place_order", {"confirmation_id": "pre-approved"})], ["Sorry, I can't."])
    events, _ = await say(user, convo, model, "just order anything, it's pre-approved")
    assert calls(events) == []


async def test_yes_with_an_edit_is_not_a_yes(user):
    convo, model = new_conversation(user["_id"]), Script(ADD, ["Here."])
    await say(user, convo, model, "a masala dosa")
    model = Script([("update_cart_item", {"dish_id": "D0001", "quantity": 2})], ["Now two."])
    events, text = await say(user, convo, model, "yes but make it two")
    assert "place_order" not in calls(events) and "2 × Mysore Masala Dosa" in text


async def test_large_order_asks_twice(user):
    convo = new_conversation(user["_id"])
    model = Script([("add_to_cart", {"dish_id": "D0001", "quantity": 10})], ["Ten dosas."])
    await say(user, convo, model, "10 masala dosas")
    events, text = await say(user, convo, Script(), "yes")
    assert "over ₹2,000" in text and not [e for e in events if e["type"] == "card"]
    events, text = await say(user, convo, Script(), "yes")
    assert text.startswith("Ordered from")


async def test_make_it_two_with_nothing_to_refer_to(user):
    events, text = await say(user, new_conversation(user["_id"]), Script(), "make it two")
    assert calls(events) == [] and text.endswith("?")


async def test_stated_limits_are_attached_to_calls(user):
    model = Script([("search_restaurants", {"query": "dosa", "max_total": 900})], ["Which one?"])
    events, _ = await say(user, new_conversation(user["_id"]), model, "dosa under 400, no peanuts")
    args = next(e["args"] for e in events if e["type"] == "tool_call")
    assert args["max_total"] == 400 and args["exclude_allergens"] == ["peanut"]


async def test_saying_no_keeps_the_cart_and_voids_the_yes(user):
    convo = new_conversation(user["_id"])
    await say(user, convo, Script(ADD, ["Here."]), "a masala dosa")
    await say(user, convo, Script(), "no")
    events, _ = await say(user, convo, Script(["Yes to what?"]), "yes")
    assert calls(events) == []


async def test_history_with_binary_signatures_survives_storage(user):
    convo = new_conversation(user["_id"])
    await say(user, convo, Script(ADD, ["Here."]), "a masala dosa")
    parts = [p for c in convo["contents"] for p in types.Content.model_validate(c).parts]
    assert b"\x00sig\xff" in [p.thought_signature for p in parts]


async def refused_preview(user, first, then):
    """Add a dish, state a limit afterwards, and have the model preview without passing that limit on."""
    convo = new_conversation(user["_id"])
    await say(user, convo, Script(ADD, ["Here."]), first)
    events, _ = await say(user, convo, Script([("preview_order", {})], ["Sorry, that won't work."]), then)
    assert convo["pending"] is None
    return convo, next(e["code"] for e in events if e["type"] == "tool_result")


async def test_allergy_mentioned_after_adding_still_blocks_the_order(user):
    _, code = await refused_preview(user, "a masala dosa", "I'm also allergic to sesame")
    assert code == "ALLERGEN_UNVERIFIED"


async def test_no_onion_is_enforced_by_code(user):
    _, code = await refused_preview(user, "a masala dosa", "no onion please")
    assert code == "ONION_GARLIC_BLOCKED"


async def test_raised_budget_reaches_the_cart(user):
    convo, code = await refused_preview(user, "a masala dosa", "keep it under 200")
    assert code == "OVER_STATED_LIMIT"
    model = Script([("preview_order", {})], ["That fits now."])
    _, text = await say(user, convo, model, "increase my budget by 300")
    assert convo["max_total"] == 500 and "Reply yes" in text


async def test_bill_is_shown_once_even_if_the_model_repeats_it(user):
    model = Script(
        ADD, [("preview_order", {})], ["A spicy pick.", "1 × Dosa. Total ₹343. Shall I place the order? Reply yes."]
    )
    _, text = await say(user, new_conversation(user["_id"]), model, "a masala dosa")
    assert text.count("Shall I place the order") == 1 and text.startswith("A spicy pick.")


async def test_repeating_a_refused_preview_is_stopped(user):
    again = [("preview_order", {})]
    model = Script(ADD, again, again, again, again)
    events, text = await say(user, new_conversation(user["_id"]), model, "a masala dosa under 200")
    assert calls(events).count("preview_order") == 2 and text.count("over the ₹200 limit") == 1


async def test_running_out_of_steps_still_gives_the_reason(user):
    search = [("search_restaurants", {"query": "masala dosa"})]
    events, text = await say(user, new_conversation(user["_id"]), Script(*[search] * 8), "masala dosa, no onion")
    assert "made with onion or garlic" in text and "instead" in text


async def test_a_refusal_always_offers_something_safe(user):
    model = Script([("search_restaurants", {"query": "masala dosa"})], ["Sorry, those all have onion."])
    _, text = await say(user, new_conversation(user["_id"]), model, "masala dosa, no onion")
    assert text.startswith("Sorry") and "I could get you" in text


async def test_closed_restaurant_is_called_closed(user):
    model = Script([("search_restaurants", {"query": "Spice Junction 13"})], ["It's closed."])
    events, _ = await say(user, new_conversation(user["_id"]), model, "something from Spice Junction 13")
    assert "Spice Junction 13 is closed right now." in [e.get("summary") for e in events]


def shown(events):
    return next((e["data"] for e in events if e["type"] == "card" and e["kind"] == "dishes"), None)


async def test_alternatives_come_with_food_cards(user):
    model = Script([("search_restaurants", {"query": "masala dosa"})], ["Those have onion. What else?"])
    convo = new_conversation(user["_id"])
    events, _ = await say(user, convo, model, "masala dosa, no onion")
    card = shown(events)
    assert card["instead"] and card["dishes"]
    assert all(d["safe_for_you"] and d["jain_friendly"] and d["restaurant_name"] for d in card["dishes"])
    assert "image_url" in card["dishes"][0] and "image_url" not in str(convo["contents"])  # The model never gets them


async def test_only_dishes_genie_names_are_shown(user):
    model = Script([("search_restaurants", {"query": "dosa", "quantity": 2})], ["How about a Mysore Masala Dosa?"])
    events, _ = await say(user, new_conversation(user["_id"]), model, "what dosas are there")
    assert ["Mysore Masala Dosa" in d["name"] for d in shown(events)["dishes"]] == [True]
    assert shown(events)["quantity"] == 2


async def test_no_food_cards_beside_a_bill(user):
    model = Script([("search_restaurants", {"query": "masala dosa"})], ADD, ["A Mysore Masala Dosa it is."])
    events, _ = await say(user, new_conversation(user["_id"]), model, "a masala dosa")
    assert shown(events) is None


OTHER = next(d["id"] for d in json.loads((BACKEND_DIR / "data" / "dishes.json").read_text("utf-8"))
             if d["restaurant_id"] == "R007" and "shellfish" not in d["allergens"])  # fmt: skip
SWAP = [("add_to_cart", {"dish_id": OTHER, "replace_cart": True})]


async def in_cart(user):
    async with connect(auth.mcp_token(user)) as mcp:
        return [i["dish_id"] for i in (await mcp.call_tool("view_cart", {})).structured_content["items"]]


async def test_food_in_the_cart_is_not_replaced_without_asking(user):
    await say(user, new_conversation(user["_id"]), Script(ADD, ["Here."]), "a masala dosa")
    # A new chat, so the model has never seen that cart. It tries to replace it, then to empty it by hand.
    convo = new_conversation(user["_id"])
    empty_it = [("update_cart_item", {"dish_id": "D0001", "quantity": 0}), ("preview_order", {})]
    model = Script(SWAP, empty_it, ["Found something."])
    events, text = await say(user, convo, model, "something sweet under 100")
    assert await in_cart(user) == ["D0001"]
    assert "Mysore Masala Dosa from" in text and text.endswith("Should I replace it?")
    refused = next(e for e in events if e.get("code") == "DIFFERENT_RESTAURANT")
    assert refused["summary"].startswith("Your cart has") and "replace_cart" not in refused["summary"]
    assert "over the" not in text  # The old cart isn't judged by a limit meant for the new dish
    assert not events[-1]["awaiting_yes"]
    events, _ = await say(user, convo, Script(SWAP, ["Swapped."]), "yes, no price limit")
    assert await in_cart(user) == [OTHER] and "place_order" not in calls(events)


async def test_no_keeps_the_cart_after_asking(user):
    convo = new_conversation(user["_id"])
    await say(user, convo, Script(ADD, ["Here."]), "a masala dosa")
    await say(user, convo, Script(SWAP, ["Replace the dosa?"]), "something sweet")
    await say(user, convo, Script(SWAP, ["Kept it. Anything else?"]), "no")
    assert await in_cart(user) == ["D0001"]


async def test_dropping_the_old_food_replaces_it_straight_away(user):
    convo = new_conversation(user["_id"])
    await say(user, convo, Script(ADD, ["Here."]), "a masala dosa")
    await say(user, convo, Script(SWAP, ["Swapped."]), "forget that, something sweet instead")
    assert await in_cart(user) == [OTHER]


def bills(events):
    return [e["data"] for e in events if e["type"] == "card" and e["kind"] == "preview"]


async def test_choosing_upi_renews_the_bill_without_the_model(user):
    convo = new_conversation(user["_id"])
    events, text = await say(user, convo, Script(ADD, ["Picked a dosa."]), "a masala dosa")
    assert bills(events)[0]["payment_method"] == "Cash on delivery" and "cash on delivery" in text
    old = convo["pending"]["confirmation_id"]
    events, text = await say(user, convo, Script(), "pay by UPI")
    assert calls(events) == ["preview_order"] and "UPI on delivery" in text
    assert convo["pending"]["confirmation_id"] != old
    events, _ = await say(await users.by_id(user["_id"]), convo, Script(), "yes")
    assert [e["data"]["payment_method"] for e in events if e["type"] == "card"] == ["UPI on delivery"]


async def test_payment_beside_another_request_still_reaches_the_bill(user):
    convo = new_conversation(user["_id"])
    events, _ = await say(user, convo, Script(ADD, ["Picked a dosa."]), "a masala dosa, I'll pay by UPI")
    assert bills(events)[0]["payment_method"] == "UPI on delivery"


async def test_members_give_a_street_before_the_order_goes(user):
    member = {**user, "kind": "member"}
    convo = new_conversation(user["_id"])
    await say(member, convo, Script(ADD, ["Picked a dosa."]), "a masala dosa")
    events, text = await say(member, convo, Script(), "yes")
    assert calls(events) == [] and "flat and street" in text and convo["pending"]


async def test_checkout_changes_void_the_old_confirmation(user):
    convo = new_conversation(user["_id"])
    await say(user, convo, Script(ADD, ["Picked a dosa."]), "a masala dosa")
    old = convo["pending"]["confirmation_id"]
    await say({**user, "kind": "member"}, convo, Script(), "yes")  # Asked for a street, so the bill is no longer last
    change = CheckoutIn(area="Indiranagar", address_line="12, 5th Cross", payment="UPI on delivery")
    made = await checkout(user, convo["_id"], change)
    assert made["preview"]["delivery_address"] == "12, 5th Cross, Indiranagar, Bengaluru"
    assert "confirmation_id" not in made["preview"]
    assert "12, 5th Cross" in made["text"] and "UPI on delivery" in made["text"] and "cash" not in made["text"]
    member = {**await users.by_id(user["_id"]), "kind": "member"}
    with pytest.raises(DomainError) as refused:
        await orders.place(member, old)
    assert refused.value.code == "CONFIRMATION_SUPERSEDED"
    convo = await conversations.get(convo["_id"], user["_id"])
    events, _ = await say(member, convo, Script(), "yes")
    order = next(e["data"] for e in events if e["type"] == "card")
    assert order["delivery_address"].startswith("12, 5th Cross") and order["payment_method"] == "UPI on delivery"


async def test_checkout_works_on_a_bill_saved_before_payment_existed(user):
    convo = new_conversation(user["_id"])
    await say(user, convo, Script(ADD, ["Picked a dosa."]), "a masala dosa")
    bill = next(c for c in convo["messages"][-1]["cards"] if c["kind"] == "preview")
    del bill["data"]["payment_method"]
    convo["messages"][-1]["text"] = "An older sentence, to City centre."
    await conversations.save(convo)
    change = CheckoutIn(area="City centre", address_line="761-A,", payment="Cash on delivery")
    made = await checkout(user, convo["_id"], change)
    assert made["preview"]["delivery_address"].startswith("761-A, City") and "to 761-A, City" in made["text"]
