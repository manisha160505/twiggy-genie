from app.database.session import db


async def restaurant(restaurant_id: str) -> dict | None:
    return await db().restaurants.find_one({"_id": restaurant_id})


async def restaurants_in(city: str) -> list[dict]:
    return await db().restaurants.find({"city": city}).to_list()


async def dish(dish_id: str) -> dict | None:
    return await db().dishes.find_one({"_id": dish_id})


async def dishes(dish_ids: list[str]) -> dict[str, dict]:
    return {d["_id"]: d async for d in db().dishes.find({"_id": {"$in": dish_ids}})}


async def menu(restaurant_id: str) -> list[dict]:
    return await db().dishes.find({"restaurant_id": restaurant_id}).sort("_id").to_list()


async def dishes_in(city: str) -> list[dict]:
    return await db().dishes.find({"city": city}).to_list()
