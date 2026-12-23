from app.database.session import db


async def insert(doc: dict) -> None:
    await db().groups.insert_one(doc)


async def get(code: str) -> dict | None:
    return await db().groups.find_one({"_id": code})


async def add_member(code: str, member: dict, limit: int) -> bool:
    result = await db().groups.update_one(
        {"_id": code, "status": "open", f"members.{limit - 1}": {"$exists": False}},
        {"$push": {"members": member}},
    )
    return result.modified_count == 1


async def set_picks(code: str, member_id: str, picks: list[dict]) -> bool:
    result = await db().groups.update_one(
        {"_id": code, "status": "open", "members.id": member_id}, {"$set": {"members.$.picks": picks}}
    )
    return result.matched_count == 1


async def close(code: str, host_id: str) -> dict | None:
    return await db().groups.find_one_and_update(
        {"_id": code, "host_id": host_id, "status": "open"}, {"$set": {"status": "closed"}}
    )
