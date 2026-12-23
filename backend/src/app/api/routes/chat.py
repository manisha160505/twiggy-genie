from functools import lru_cache

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agent.genie import Turn, new_conversation
from app.api.dependencies import CurrentUser, throttle
from app.api.sse import sse
from app.core.exceptions import not_found
from app.integrations.gemini import GeminiModel
from app.repositories import conversations

router = APIRouter(prefix="/chat", tags=["genie"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    conversation_id: str | None = None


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
