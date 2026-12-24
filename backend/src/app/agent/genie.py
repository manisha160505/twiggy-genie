"""Genie's conversation loop.

The model searches and edits the cart through MCP. It is never given place_order: this file places the order,
and only when the user's own message is a plain yes to the preview they were just shown.
"""

import json
import logging
import re
import time
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any, Protocol

from google.genai import types

from app.agent import intent_rules as rules
from app.agent.prompts import build_system
from app.core.exceptions import DomainError
from app.core.security import new_id
from app.integrations.gemini import ModelTurn, cost_usd
from app.mcp_server.client import connect, error_code, error_text
from app.repositories import conversations
from app.schemas.auth import ProfileIn
from app.services import auth

log = logging.getLogger(__name__)

MAX_ROUNDS = 8
MAX_TOOL_CALLS = 14
HISTORY_LIMIT = 40
WITHHELD = {"place_order"}
CART_EDITS = {"add_to_cart", "update_cart_item"}
TAKES_LIMITS = {"search_restaurants", "add_to_cart", "preview_order"}

Event = dict[str, Any]


class Model(Protocol):
    def stream(
        self, system: str, contents: list[types.Content], tools: list[types.FunctionDeclaration]
    ) -> AsyncIterator[str | ModelTurn]: ...


def new_conversation(user_id: str) -> dict:
    return {
        "_id": new_id("cht"),
        "user_id": user_id,
        "contents": [],  # What the model sees
        "messages": [],  # What the user sees
        "exclude_allergens": [],
        "max_total": None,  # Zero once the user drops a cap they had set
        "no_onion_garlic": None,
        "asked_to_replace": False,  # Genie's last reply asked whether to replace the cart
        "pending": None,  # {"confirmation_id", "total", "asked_twice"}
    }


def _trim(contents: list[dict]) -> list[dict]:
    """Keep recent history, starting at a user message so no tool result loses its call."""
    recent = contents[-HISTORY_LIMIT:]
    for i, c in enumerate(recent):
        if c["role"] == "user" and any("text" in p for p in c["parts"]):
            return recent[i:]
    return recent


class Turn:
    def __init__(self, user: dict, convo: dict, model: Model):
        self.user, self.convo, self.model = user, convo, model
        self.said = ""
        self.needs_bill = False  # The bill on screen no longer shows how the user will pay
        self.may_replace = False  # Whether this message lets the model discard another restaurant's food
        self.trace: list[dict] = []
        self.cards: list[dict] = []
        self.tokens_in = self.tokens_out = 0
        self.cost: float | None = 0.0
        self.models: set[str] = set()

    async def run(self, message: str) -> AsyncIterator[Event]:
        started = time.monotonic()
        yield {"type": "start", "conversation_id": self.convo["_id"]}
        self.convo["messages"].append({"role": "user", "text": message})
        try:
            token = auth.mcp_token(self.user, ttl=timedelta(minutes=10))
            async with connect(token) as mcp:
                self.mcp = mcp
                async for event in self._respond(message):
                    yield event
        except Exception as e:  # The MCP client can wrap errors in groups, so unwrap before judging.
            cause = _root_cause(e)
            if not isinstance(cause, DomainError):
                log.exception("Genie turn failed")
                cause = DomainError("INTERNAL", "Something went wrong on our side. Nothing was ordered.", 500)
            self._repair_history()
            yield {"type": "error", "code": cause.code, "message": cause.message}
        self.convo["messages"].append({"role": "genie", "text": self.said, "trace": self.trace, "cards": self.cards})
        self.convo["contents"] = _trim(self.convo["contents"])
        await conversations.save(self.convo)
        yield {
            "type": "done",
            "awaiting_yes": self.convo["pending"] is not None,
            "usage": {
                "tokens_in": self.tokens_in,
                "tokens_out": self.tokens_out,
                "cost_usd": self.cost,
                "tool_calls": len(self.trace),
                "models": sorted(self.models),
                "latency_ms": round((time.monotonic() - started) * 1000),
            },
        }

    async def _respond(self, message: str) -> AsyncIterator[Event]:
        pending = self.convo["pending"]
        if pending and rules.is_yes(message):
            if self.user.get("kind") == "member" and not self.user["profile"]["address_line"]:
                self._remember("user", message)
                yield self._say("Where should it go? Add your flat and street on the bill above, then say yes.")
                return
            async for event in self._place(message, pending):
                yield event
            return
        self.convo["pending"] = None  # Any other reply means the preview wasn't accepted.
        if pending and rules.is_no(message):
            self._remember("user", message)
            yield self._say("Okay, I haven't ordered anything. Your cart is still here. What should I change?")
            return

        if payment := rules.stated_payment(message):
            await self._pay_by(payment)
            if rules.only_about_payment(message):
                self._remember("user", message)
                if pending:
                    async for event in self._show_bill():
                        yield event
                else:
                    yield self._say(f"Okay, {_lower(payment)}. What would you like to eat?")
                return
            self.needs_bill = pending is not None

        self._note_limits(message)
        cart = None
        first_message = not self.convo["contents"]
        if first_message:
            cart, _ = await self._call_quietly("view_cart", {})
        if rules.refers_to_nothing(message, cart_empty=not (cart or {}).get("items"), first_message=first_message):
            self._remember("user", message)
            yield self._say("Your cart is empty, so I'm not sure what to change. What would you like to eat?")
            return
        if first_message and rules.gives_nothing_to_go_on(message):
            self._remember("user", message)
            yield self._say(
                "Happy to help! What are you in the mood for: a cuisine, a dish, or something spicy or light?"
            )
            return
        starts_empty = cart is not None and not cart.get("items")
        asked = self.convo.get("asked_to_replace") and not rules.is_no(message)
        self.convo["asked_to_replace"] = False
        self.may_replace = bool(starts_empty or asked or rules.drops_old_food(message))
        async for event in self._think(message):
            yield event

    async def _pay_by(self, payment: str) -> None:
        profile = ProfileIn(**{**self.user["profile"], "payment": payment})
        self.user = await auth.update_profile(self.user, profile)

    def _note_limits(self, message: str) -> None:
        stated = rules.stated_allergens(message)
        self.convo["exclude_allergens"] = sorted({*self.convo["exclude_allergens"], *stated})
        if change := rules.cap_change(message):
            base = self.convo["max_total"] or self.user["profile"]["budget"]
            self.convo["max_total"] = max(1, base + change)
        elif (cap := rules.stated_cap(message)) is not None:
            self.convo["max_total"] = cap
        elif rules.drops_cap(message):
            self.convo["max_total"] = 0
        if (onion := rules.onion_garlic(message)) is not None:
            self.convo["no_onion_garlic"] = onion

    # ---- Placing an order: no language model involved ----

    async def _place(self, message: str, pending: dict) -> AsyncIterator[Event]:
        self._remember("user", message)
        args = {"confirmation_id": pending["confirmation_id"]}
        if pending["asked_twice"]:
            args["confirm_high_value"] = True
        result: dict = {}
        async for event in self._call("place_order", args, result):
            yield event
        if order := result.get("data"):
            self.convo["pending"] = None
            self.convo["max_total"] = None
            self.convo["exclude_allergens"] = []
            self.convo["no_onion_garlic"] = None
            yield self._card("order", order)
            yield {"type": "cart_changed"}
            yield self._say(
                f"Ordered from {order['restaurant_name']}. It should reach you in about "
                f"{order['eta_minutes']} minutes. You can cancel until the kitchen starts preparing it."
            )
        elif result["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED":
            self.convo["pending"] = {**pending, "asked_twice": True}
            yield self._say(
                f"This is a large order: ₹{pending['total']:,}, which is over ₹2,000. "
                "Reply yes once more to place it, or tell me what to change."
            )
        else:
            self.convo["pending"] = None
            reason = _for_user(result["code"], result["error"])
            yield self._say(f"I couldn't place that order. {reason} Want me to prepare it again?")

    # ---- Everything else: the model, on the MCP tools ----

    async def _think(self, message: str) -> AsyncIterator[Event]:
        self._remember("user", message)
        listed = (await self.mcp.list_tools()).tools
        tools = [
            types.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=t.input_schema)
            for t in listed
            if t.name not in WITHHELD
        ]
        allowed = {t.name for t in tools}
        cap = self.convo["max_total"]
        avoiding = sorted({*self.user["profile"]["allergens"], *self.convo["exclude_allergens"]})
        system = build_system(self.user, cap, avoiding, bool(self.convo.get("no_onion_garlic")))
        cart_dirty, preview = self.needs_bill, None
        refusal, stuck = "", False  # Why the latest preview was refused, and whether the model is just repeating it
        last_search: dict | None = None
        portions = 1  # How many the latest search priced
        dead_end: dict | None = None  # The latest search that found nothing, and why
        heard = ""  # What the model said in its latest round
        wanted = ""  # The dish that clash is about
        clash = ""  # Set when a dish would push out food the user hasn't agreed to lose

        for _ in range(MAX_ROUNDS):
            reply, heard = ModelTurn(), ""
            contents = [types.Content.model_validate(c) for c in self.convo["contents"]]
            async for piece in self.model.stream(system, contents, tools):
                if not isinstance(piece, str):
                    reply = piece
                    continue
                heard += piece
                if not preview:
                    self.said += piece
                    yield {"type": "text", "text": piece}
            if preview and (kept := rules.before_bill(heard)):  # The app adds the bill below, so don't show it twice
                self.said += kept
                yield {"type": "text", "text": kept}
            self._count(reply)
            if reply.parts:
                self._append(types.Content(role="model", parts=reply.parts))
            if not reply.calls:
                break
            if self.said and not self.said.endswith("\n"):
                self.said += "\n"
                yield {"type": "text", "text": "\n"}
            responses = []
            for call in reply.calls:
                result: dict = {}
                if call.name not in allowed:
                    result = {"error": "NOT_AVAILABLE: Genie can't use that tool.", "code": "NOT_AVAILABLE"}
                elif len(self.trace) >= MAX_TOOL_CALLS:
                    result = {"error": "TOO_MANY_CALLS: Answer with what you have.", "code": "TOO_MANY_CALLS"}
                elif clash and call.name in {*CART_EDITS, "preview_order"}:  # Nor may it empty the cart line by line
                    result = {"error": clash, "code": "DIFFERENT_RESTAURANT"}
                else:
                    async for event in self._call(
                        call.name, self._limits_for(call.name, dict(call.args or {})), result
                    ):
                        yield event
                if "data" in result:
                    if call.name == "search_restaurants":
                        last_search = result["data"]
                        portions = (call.args or {}).get("quantity") or 1
                        dead_end = result["data"].get("no_match")  # A later search that works clears it
                    if call.name in CART_EDITS:
                        cart_dirty, preview, refusal = True, None, ""
                    elif call.name == "preview_order":
                        cart_dirty, preview, refusal = False, result["data"], ""
                elif result["code"] == "DIFFERENT_RESTAURANT" and not self.may_replace:
                    clash, wanted = result["error"], _found(last_search, (call.args or {}).get("dish_id"))
                elif call.name == "preview_order":
                    stuck = refusal == result["error"]
                    preview, refusal = None, result["error"]
                payload = (
                    {"result": _without_photos(result["data"])} if "data" in result else {"error": result["error"]}
                )
                responses.append(
                    types.Part(function_response=types.FunctionResponse(id=call.id, name=call.name, response=payload))
                )
            self._append(types.Content(role="user", parts=responses))
            if stuck:
                break
        else:
            yield self._say(_out_of_steps(dead_end))

        if clash and not cart_dirty:
            preview = None  # A bill here would make "yes" mean two things
            self.convo["asked_to_replace"] = True
            if "?" not in heard:
                held = clash.split(":", 1)[-1].split(", and an order")[0].strip()
                yield self._say(f"\n\n{wanted}{held}. Should I replace it?")

        # A changed cart is always previewed, whether or not the model remembered to.
        if cart_dirty and not refusal:
            result = {}
            async for event in self._call("preview_order", self._limits_for("preview_order", {}), result):
                yield event
            if "data" in result:
                preview = result["data"]
            elif result["code"] != "CART_EMPTY":
                refusal, heard = result["error"], ""
        if refusal and not heard.strip():  # Otherwise the model has already explained it
            yield self._say("\n\n" + refusal.split(":", 1)[-1].strip() + " What should I change?")
        if preview:
            for event in self._ask_for_yes(preview):
                yield event
        elif dead_end and heard.strip() and not cart_dirty and not refusal and not _offers_any(dead_end, heard):
            if offer := _offer(dead_end):  # A refusal always comes with something safe to have instead
                yield self._say(f"\n\n{offer}")
        elif not self.said.strip():
            yield self._say("I couldn't work that out. Could you tell me a dish or cuisine you'd like?")
        if last_search and not preview and not cart_dirty and (dishes := _dishes_to_show(last_search, self.said)):
            yield self._card("dishes", {"instead": bool(dead_end), "quantity": portions, "dishes": dishes})

    async def _show_bill(self) -> AsyncIterator[Event]:
        """A fresh preview without the model, for when only the way of paying changed."""
        result: dict = {}
        async for event in self._call("preview_order", self._limits_for("preview_order", {}), result):
            yield event
        if "data" in result:
            for event in self._ask_for_yes(result["data"]):
                yield event
        else:
            yield self._say(result["error"].split(":", 1)[-1].strip() + " What should I change?")

    def _ask_for_yes(self, preview: dict) -> list[Event]:
        card = hold_preview(self.convo, preview)
        return [self._card("preview", card), self._say("\n\n" + bill_line(preview))]

    def _limits_for(self, tool: str, args: dict) -> dict:
        """Limits the user stated are attached here, so the model can't forget or loosen them."""
        if not self.may_replace:
            args.pop("replace_cart", None)
        if tool not in TAKES_LIMITS:
            return args
        if avoid := sorted({*(args.get("exclude_allergens") or []), *self.convo["exclude_allergens"]}):
            args["exclude_allergens"] = avoid
        cap = self.convo["max_total"]
        if tool == "preview_order" and cap is not None:
            args["max_total"] = cap  # Including zero, which clears a cap the cart still holds
        elif cap:
            args["max_total"] = min(cap, args.get("max_total") or cap)
        else:
            args.pop("max_total", None)  # A cap the user never stated would block their order later
        if (onion := self.convo.get("no_onion_garlic")) is not None:
            args["no_onion_garlic"] = onion
        return args

    # ---- Plumbing ----

    async def _call_quietly(self, name: str, args: dict) -> tuple[dict | None, str]:
        result = await self.mcp.call_tool(name, args)
        return (None, error_text(result)) if result.is_error else (result.structured_content, "")

    async def _call(self, name: str, args: dict, out: dict) -> AsyncIterator[Event]:
        call_id = f"{len(self.trace)}"
        yield {"type": "tool_call", "id": call_id, "name": name, "args": args}
        started = time.monotonic()
        data, error = await self._call_quietly(name, args)
        entry_code = error_code(error) if error else ""
        entry = {
            "id": call_id,
            "name": name,
            "args": args,
            "ok": not error,
            "code": entry_code,
            "summary": _for_user(entry_code, error) if error else _summarise(name, data or {}),
            "ms": round((time.monotonic() - started) * 1000),
        }
        self.trace.append(entry)
        out.update({"error": error, "code": entry["code"]} if error else {"data": data})
        yield {"type": "tool_result", **entry}
        if name in CART_EDITS and not error:
            yield {"type": "cart_changed"}

    def _say(self, text: str) -> Event:
        text = text if self.said else text.lstrip()
        self.said += text
        if text.strip():
            self._remember("model", text.strip())
        return {"type": "text", "text": text}

    def _card(self, kind: str, data: dict) -> Event:
        card = {"kind": kind, "data": data}
        self.cards.append(card)
        return {"type": "card", **card}

    def _append(self, content: types.Content) -> None:
        self.convo["contents"].append(json.loads(content.model_dump_json(exclude_none=True)))

    def _remember(self, role: str, text: str) -> None:
        self._append(types.Content(role=role, parts=[types.Part(text=text)]))

    def _count(self, reply: ModelTurn) -> None:
        self.tokens_in += reply.tokens_in
        self.tokens_out += reply.tokens_out
        if reply.model:
            self.models.add(reply.model)
            price = cost_usd(reply.model, reply.tokens_in, reply.tokens_out)
            self.cost = None if price is None or self.cost is None else self.cost + price

    def _repair_history(self) -> None:
        """After a failure, drop a trailing tool call that never got its result."""
        contents = self.convo["contents"]
        while contents and any("function_call" in p for p in contents[-1]["parts"]):
            contents.pop()


def hold_preview(convo: dict, preview: dict) -> dict:
    """Wait for a yes to this preview. Returns what the user may see, which leaves out the confirmation id."""
    convo["pending"] = {
        "confirmation_id": preview["confirmation_id"],
        "total": preview["cart"]["total"],
        "asked_twice": False,
    }
    return {k: v for k, v in preview.items() if k != "confirmation_id"}


def bill_line(preview: dict) -> str:
    cart = preview["cart"]
    items = ", ".join(f"{i['quantity']} × {i['name']}" for i in cart["items"])
    over = "".join(f" {w}" for w in preview["warnings"])
    return (
        f"{items} from {cart['restaurant_name']}. Total ₹{cart['total']:,} with fee and tax, "
        f"about {cart['eta_minutes']} minutes, to {preview['delivery_address']}, "
        f"{_lower(preview['payment_method'])}.{over} Shall I place the order? Reply yes to confirm."
    )


def _lower(payment: str) -> str:
    return payment.replace("Cash", "cash")


def _out_of_steps(dead_end: dict | None) -> str:
    if not dead_end:
        return "That took more steps than I allow myself. Could you make the request more specific?"
    reason = dead_end["explanation"].replace("this user's profile", "your profile")
    return f"{reason} {_offer(dead_end)}".strip()


def _offers_any(dead_end: dict, text: str) -> bool:
    said = text.lower()
    names = [d["name"].split(" (")[0] for d in dead_end["alternatives"]]
    return any(n.lower() in said for n in [*names, *dead_end["alternative_restaurants"].values()])


def _offer(dead_end: dict) -> str:
    names = [
        f"{d['name']} from {dead_end['alternative_restaurants'][d['dish_id']]}" for d in dead_end["alternatives"][:2]
    ]
    return f"I could get you {' or '.join(names)} instead. Would you like one?" if names else ""


def _without_photos(data: Any) -> Any:
    """The model can't see photos, so their addresses would only cost tokens."""
    if isinstance(data, dict):
        return {k: _without_photos(v) for k, v in data.items() if k != "image_url"}
    return [_without_photos(v) for v in data] if isinstance(data, list) else data


def _found(search: dict | None, dish_id: str | None) -> str:
    """ "I found Rasmalai for ₹166. ", if the latest search has that dish."""
    hits = [d for r in (search or {}).get("restaurants", []) for d in r["matching_dishes"]]
    return next((f"I found {d['name']} for ₹{d['price']:,}. " for d in hits if d["dish_id"] == dish_id), "")


def _dishes_to_show(search: dict, said: str) -> list[dict]:
    """The dishes this reply talks about, taken from the search itself so names, prices and photos are real."""
    if no_match := search.get("no_match"):
        places = no_match["alternative_restaurants"]
        found = [{**d, "restaurant_name": places[d["dish_id"]]} for d in no_match["alternatives"]]
    else:
        found = [{**d, "restaurant_name": r["name"]} for r in search["restaurants"] for d in r["matching_dishes"]]
    said = said.lower()

    def recipe(d: dict) -> str:
        return d["name"].split(" (")[0].lower()

    mentioned, rest = set(), said
    for name in sorted({recipe(d) for d in found}, key=len, reverse=True):
        if name in rest:  # Longest first, so "Mysore Masala Dosa" isn't also read as "Masala Dosa"
            mentioned.add(name)
            rest = rest.replace(name, " ")
    named = [d for d in found if recipe(d) in mentioned]
    named.sort(key=lambda d: d["restaurant_name"].lower() not in said)  # Places it mentioned come first
    picked: dict[str, dict] = {}
    for d in named or (found if no_match else []):
        picked.setdefault(recipe(d), d)
    return list(picked.values())[:4]


def _root_cause(e: BaseException) -> BaseException:
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return e


_TO_THE_AI = re.compile(r"\s*(?:Ask the user|Call \w+_\w+)\b.*$", re.S)


def _for_user(code: str, error: str) -> str:
    """Tool errors also tell the AI what to do next. People only need the first half."""
    reason = error.split(":", 1)[-1].strip()
    if code == "DIFFERENT_RESTAURANT":
        held = reason.split(", and an order")[0].replace("The cart holds", "Your cart has")
        return f"{held}. One order can only come from one restaurant."
    return _TO_THE_AI.sub("", reason)


def _summarise(name: str, data: dict) -> str:
    if name == "search_restaurants":
        if data.get("no_match"):
            return data["no_match"]["explanation"]
        return f"{data['total_matching_dishes']} dishes fit"
    if name == "get_menu":
        safe = sum(d["safe_for_you"] for d in data["dishes"])
        return f"{safe} of {len(data['dishes'])} dishes are safe for you"
    if name in ("add_to_cart", "update_cart_item", "view_cart"):
        count = sum(i["quantity"] for i in data["items"])
        return f"{count} in cart, ₹{data['total']:,}" if count else "Cart is empty"
    if name == "preview_order":
        return f"Checked again. ₹{data['cart']['total']:,} in full"
    if name in ("place_order", "track_order", "cancel_order"):
        return data["status"].replace("_", " ").capitalize()
    if name == "get_usuals":
        return f"{len(data['usuals'])} favourites found"
    return "Done"
