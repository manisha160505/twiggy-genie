from pymongo.errors import DuplicateKeyError

from app.database.session import db


def empty(user_id: str) -> dict:
    return {
        "_id": user_id,
        "version": 0,
        "restaurant_id": None,
        "items": [],
        "exclude_allergens": [],
        "no_onion_garlic": False,
        "max_total": None,
    }


async def get(user_id: str) -> dict:
    return await db().carts.find_one({"_id": user_id}) or empty(user_id)


async def save(cart: dict) -> bool:
    """Write only if nobody changed the cart since it was read. Versions only ever go up."""
    expected = cart["version"]
    doc = {**cart, "version": expected + 1}
    if expected == 0:
        try:
            await db().carts.insert_one(doc)
            return True
        except DuplicateKeyError:
            return False
    result = await db().carts.replace_one({"_id": cart["_id"], "version": expected}, doc)
    return result.matched_count == 1


async def reset(user_id: str, version: int, session) -> bool:
    result = await db().carts.replace_one(
        {"_id": user_id, "version": version}, {**empty(user_id), "version": version + 1}, session=session
    )
    return result.matched_count == 1
