from functools import lru_cache

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agent.genie import Turn, bill_line, hold_preview, new_conversation
from app.api.dependencies import CurrentUser, throttle
from app.api.sse import sse
from app.core.exceptions import DomainError, not_found
from app.integrations.gemini import GeminiModel
from app.repositories import conversations
from app.schemas.auth import Payment, ProfileIn
from app.schemas.commerce import PreviewOut
from app.services import auth, orders

router = APIRouter(prefix="/chat", tags=["genie"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    conversation_id: str | None = None


class CheckoutIn(BaseModel):
    area: str
    address_line: str = Field(min_length=1, max_length=160)
    payment: Payment


@lru_cache
def get_model() -> GeminiModel:
    return GeminiModel()


@router.post("")
async def chat(user: CurrentUser, data: ChatIn):
    throttle(f"chat:{user['_id']}", 30, 60)
    if data.conversation_id:
        convo = await conversations.get(data.conversation_id, user["_id"])
        if convo is None:
            raise not_found("That conversation")
    else:
        convo = new_conversation(user["_id"])
    return sse(Turn(user, convo, get_model()).run(data.message))


@router.get("/{conversation_id}")
async def messages(user: CurrentUser, conversation_id: str) -> dict:
    convo = await conversations.get(conversation_id, user["_id"])
    if convo is None:
        raise not_found("That conversation")
    return {
        "conversation_id": convo["_id"],
        "messages": convo["messages"],
        "awaiting_yes": convo["pending"] is not None,
    }


@router.put("/{conversation_id}/checkout")
async def checkout(user: CurrentUser, conversation_id: str, data: CheckoutIn) -> dict:
    """Change where it goes or how it is paid. The bill being confirmed is replaced, so the old id stops working."""
    convo = await conversations.get(conversation_id, user["_id"])
    if convo is None:
        raise not_found("That conversation")
    if convo["pending"] is None:
        raise DomainError("NOTHING_TO_CONFIRM", "There is no order waiting for a yes. Ask Genie to show it again.")
    user = await auth.update_profile(user, ProfileIn(**{**user["profile"], **data.model_dump()}))
    convo["pending"] = None  # Stays empty if the new address can't be served as asked
    try:
        preview: PreviewOut = await orders.preview(user)
        card = hold_preview(convo, preview.model_dump(mode="json"))
        shown, old = next(
            (m, c) for m in reversed(convo["messages"]) for c in m.get("cards", []) if c["kind"] == "preview"
        )
        before = bill_line(old["data"]) if "payment_method" in old["data"] else ""  # Bills from before checkout existed
        now = bill_line(card)
        shown["text"] = shown["text"].replace(before, now) if before and before in shown["text"] else now
        old["data"] = card
    finally:
        await conversations.save(convo)
    return {"preview": card, "text": shown["text"], "user": auth.to_out(user)}
