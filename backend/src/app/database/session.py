"""MongoDB connection, indexes and first-run seeding."""

import hashlib
import json
import logging
from pathlib import Path

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient, ReplaceOne
from pymongo.asynchronous.database import AsyncDatabase

from app.config.settings import get_settings

log = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parents[3] / "data"
_client: AsyncMongoClient | None = None


def client() -> AsyncMongoClient:
    global _client
    if _client is None:
        _client = AsyncMongoClient(get_settings().mongodb_uri, tz_aware=True, serverSelectionTimeoutMS=10000)
    return _client


def db() -> AsyncDatabase:
    return client()[get_settings().mongodb_db]


async def close() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


async def create_indexes() -> None:
    d = db()
    await d.users.create_index("email", unique=True, partialFilterExpression={"email": {"$type": "string"}})
    await d.users.create_index("expires_at", expireAfterSeconds=0)
    await d.dishes.create_index([("restaurant_id", ASCENDING)])
    await d.dishes.create_index([("city", ASCENDING), ("price", ASCENDING)])
    await d.restaurants.create_index([("city", ASCENDING), ("cuisine", ASCENDING)])
    await d.confirmations.create_index([("user_id", ASCENDING), ("status", ASCENDING)])
    await d.confirmations.create_index("purge_at", expireAfterSeconds=0)
    # One order per confirmation, enforced by the database as well as by the service.
    await d.orders.create_index("confirmation_id", unique=True)
    await d.orders.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    await d.orders.create_index("next_transition_at", sparse=True)
    await d.conversations.create_index([("user_id", ASCENDING), ("updated_at", DESCENDING)])
    await d.audit_events.create_index([("user_id", ASCENDING), ("at", DESCENDING)])
    await d.audit_events.create_index("at", expireAfterSeconds=60 * 60 * 24 * 30)
    await d.groups.create_index("expires_at", expireAfterSeconds=0)


async def seed(force: bool = False) -> bool:
    """Load the dataset if this exact version is not in the database yet. Safe to run repeatedly."""
    raw_restaurants = (DATA_DIR / "restaurants.json").read_bytes()
    raw_dishes = (DATA_DIR / "dishes.json").read_bytes()
    version = hashlib.sha256(raw_restaurants + raw_dishes).hexdigest()
    d = db()
    if not force and await d.meta.find_one({"_id": "dataset", "version": version}):
        return False
    restaurants = {r["id"]: r for r in json.loads(raw_restaurants)}
    dishes = json.loads(raw_dishes)
    await d.restaurants.bulk_write([ReplaceOne({"_id": k}, r, upsert=True) for k, r in restaurants.items()])
    await d.dishes.bulk_write(
        [
            ReplaceOne({"_id": x["id"]}, {**x, "city": restaurants[x["restaurant_id"]]["city"]}, upsert=True)
            for x in dishes
        ],
        ordered=False,
    )
    await d.meta.replace_one({"_id": "dataset"}, {"version": version}, upsert=True)
    log.info("Seeded %d restaurants and %d dishes", len(restaurants), len(dishes))
    return True
