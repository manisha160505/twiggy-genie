"""Dish photos. The dataset has none, but its 3,000 dishes are 46 recipes in different sizes, so 46 photos cover it.

Photos are freely licensed and served from our own copies. Sources and licences are in data/food_photos.json.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

from app.config.settings import BACKEND_DIR, get_settings

FOLDER = BACKEND_DIR / "data" / "food"
CREDITS = BACKEND_DIR / "data" / "food_photos.json"
ROUTE = "/api/food"

# A restaurant has no photo of its own, so it shows a typical dish of its cuisine.
_COVERS = {
    "South Indian": ["Masala Dosa", "Idli Sambar", "Medu Vada", "Rava Upma"],
    "North Indian": ["Paneer Butter Masala", "Dal Makhani", "Chole Bhature", "Kadai Paneer"],
    "Chinese": ["Veg Hakka Noodles", "Veg Manchurian", "Chilli Paneer"],
    "Biryani": ["Veg Dum Biryani", "Paneer Biryani"],
    "Street Food": ["Pav Bhaji", "Pani Puri", "Vada Pav", "Bhel Puri", "Dabeli"],
    "Healthy": ["Quinoa Salad", "Sprouts Chaat", "Millet Khichdi"],
    "Seafood": ["Prawn Curry", "Fish Fry", "Crab Masala"],
    "Desserts": ["Gulab Jamun", "Rasmalai", "Chocolate Brownie", "Fruit Custard"],
}


def slug(dish_name: str) -> str:
    """ "Masala Dosa (Large)" and "Masala Dosa" share one photo."""
    return re.sub(r"[^a-z]+", "-", dish_name.split(" (")[0].lower()).strip("-")


@lru_cache
def _available() -> frozenset[str]:
    return frozenset(Path(f).stem for f in FOLDER.glob("*.jpg"))


def for_dish(name: str) -> str | None:
    key = slug(name)
    return f"{get_settings().public_api_url.rstrip('/')}{ROUTE}/{key}.jpg" if key in _available() else None


def for_restaurant(restaurant: dict) -> str | None:
    covers = _COVERS.get(restaurant["cuisine"])
    if not covers:
        return None
    number = int(re.sub(r"\D", "", restaurant["_id"]) or 0)
    # The dataset repeats its 8 cuisines in order, so dividing by 8 counts places within one cuisine.
    return for_dish(covers[number // len(_COVERS) % len(covers)])


@lru_cache
def credits() -> list[dict]:
    return json.loads(CREDITS.read_text("utf-8")) if CREDITS.exists() else []
