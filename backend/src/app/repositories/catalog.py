"""Catalogue reads.

City listings back every search, so they are kept in memory for a minute. Reads by id are always live: cart and
order checks use those, so a restaurant that closes is caught at once.
"""

import time

from app.database.session import db

_CITY_TTL_SECONDS = 60
_city_cache: dict[tuple[str, str], tuple[float, list[dict]]] = {}


async def _city_list(collection: str, city: str) -> list[dict]:
    key = (collection, city)
    cached = _city_cache.get(key)
    if cached and time.monotonic() - cached[0] < _CITY_TTL_SECONDS:
        return cached[1]
    docs = await db()[collection].find({"city": city}).to_list()
    _city_cache[key] = (time.monotonic(), docs)
    return docs


async def restaurant(restaurant_id: str) -> dict | None:
    return await db().restaurants.find_one({"_id": restaurant_id})


async def restaurants_in(city: str) -> list[dict]:
    return await _city_list("restaurants", city)


async def dish(dish_id: str) -> dict | None:
    return await db().dishes.find_one({"_id": dish_id})


async def dishes(dish_ids: list[str]) -> dict[str, dict]:
    return {d["_id"]: d async for d in db().dishes.find({"_id": {"$in": dish_ids}})}


async def menu(restaurant_id: str) -> list[dict]:
    return await db().dishes.find({"restaurant_id": restaurant_id}).sort("_id").to_list()


async def dishes_in(city: str) -> list[dict]:
    return await _city_list("dishes", city)
