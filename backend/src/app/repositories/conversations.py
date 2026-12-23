from datetime import UTC, datetime

from app.database.session import db


async def get(conversation_id: str, user_id: str) -> dict | None:
    return await db().conversations.find_one({"_id": conversation_id, "user_id": user_id})


async def save(doc: dict) -> None:
    doc["updated_at"] = datetime.now(UTC)
    await db().conversations.replace_one({"_id": doc["_id"], "user_id": doc["user_id"]}, doc, upsert=True)
