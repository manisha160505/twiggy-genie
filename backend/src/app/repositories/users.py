from app.database.session import db


async def insert(doc: dict) -> None:
    await db().users.insert_one(doc)


async def by_id(user_id: str) -> dict | None:
    return await db().users.find_one({"_id": user_id})


async def by_email(email: str) -> dict | None:
    return await db().users.find_one({"email": email})


async def set_profile(user_id: str, profile: dict) -> None:
    await db().users.update_one({"_id": user_id}, {"$set": {"profile": profile}})


async def bump_token_version(user_id: str) -> None:
    await db().users.update_one({"_id": user_id}, {"$inc": {"token_version": 1}})
