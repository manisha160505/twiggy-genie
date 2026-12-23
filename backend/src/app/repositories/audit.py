from datetime import UTC, datetime

from app.database.session import db


async def record(
    user_id: str, source: str, action: str, outcome: str, code: str = "", detail: str = "", ms: int = 0
) -> None:
    await db().audit_events.insert_one(
        {
            "user_id": user_id,
            "at": datetime.now(UTC),
            "source": source,
            "action": action,
            "outcome": outcome,
            "code": code,
            "detail": detail[:300],
            "ms": ms,
        }
    )


async def recent(user_id: str, limit: int = 50) -> list[dict]:
    return await db().audit_events.find({"user_id": user_id}, {"_id": 0}).sort("at", -1).to_list(limit)
