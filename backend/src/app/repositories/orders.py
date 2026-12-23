"""Confirmations and orders. The state changes that must not race are single atomic updates."""

from datetime import datetime

from pymongo import ReturnDocument

from app.database.session import db


async def void_active_confirmations(user_id: str) -> None:
    await db().confirmations.update_many({"user_id": user_id, "status": "active"}, {"$set": {"status": "superseded"}})


async def insert_confirmation(doc: dict) -> None:
    await db().confirmations.insert_one(doc)


async def confirmation(confirmation_id: str, user_id: str) -> dict | None:
    return await db().confirmations.find_one({"_id": confirmation_id, "user_id": user_id})


async def mark_challenged(confirmation_id: str) -> bool:
    """Record that the second confirmation was asked for. True only for the call that first asks."""
    result = await db().confirmations.update_one(
        {"_id": confirmation_id, "challenged": False}, {"$set": {"challenged": True}}
    )
    return result.modified_count == 1


async def consume_confirmation(confirmation_id: str, user_id: str, now: datetime, session) -> bool:
    doc = await db().confirmations.find_one_and_update(
        {"_id": confirmation_id, "user_id": user_id, "status": "active", "expires_at": {"$gt": now}},
        {"$set": {"status": "used", "used_at": now}},
        session=session,
    )
    return doc is not None


async def insert(doc: dict, session) -> None:
    await db().orders.insert_one(doc, session=session)


async def get(order_id: str, user_id: str) -> dict | None:
    return await db().orders.find_one({"_id": order_id, "user_id": user_id})


async def recent(user_id: str, limit: int = 20) -> list[dict]:
    return await db().orders.find({"user_id": user_id}).sort("created_at", -1).to_list(limit)


async def by_confirmation(confirmation_id: str) -> dict | None:
    return await db().orders.find_one({"confirmation_id": confirmation_id})


async def move(order_id: str, from_status: str, to_status: str, at: datetime, next_at: datetime | None):
    """Advance an order only if it is still in the state we think it is."""
    change: dict = {
        "$set": {"status": to_status},
        "$push": {"timeline": {"status": to_status, "at": at}},
    }
    if next_at:
        change["$set"]["next_transition_at"] = next_at
    else:
        change["$unset"] = {"next_transition_at": ""}
    return await db().orders.find_one_and_update(
        {"_id": order_id, "status": from_status}, change, return_document=ReturnDocument.AFTER
    )


async def due(now: datetime) -> list[dict]:
    return await db().orders.find({"next_transition_at": {"$lte": now}}).to_list(200)
