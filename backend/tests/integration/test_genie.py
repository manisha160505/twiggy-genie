"""Genie's code-level behaviour with a scripted model, on the real MCP server."""

import pytest
from google.genai import types

from app.agent.genie import Turn, new_conversation
from app.database import session
from app.integrations.gemini import ModelTurn
from app.services import auth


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
