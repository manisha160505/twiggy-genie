import json

from app.config.settings import BACKEND_DIR
from app.services import photos

DISHES = json.loads((BACKEND_DIR / "data" / "dishes.json").read_text("utf-8"))
RECIPES = {d["name"].split(" (")[0] for d in DISHES}


def test_every_dish_in_the_dataset_has_a_photo():
    assert [r for r in sorted(RECIPES) if photos.for_dish(r) is None] == []


def test_every_photo_is_credited_with_a_free_licence():
    credited = {c["file"]: c for c in photos.credits()}
    assert set(credited) == {f.name for f in photos.FOLDER.glob("*.jpg")}
    for c in credited.values():
        assert c["license"].startswith(("CC0", "CC BY", "Public domain")) and "NC" not in c["license"]
        assert c["source"].startswith("https://")


def test_sizes_share_a_photo_and_unknown_dishes_have_none():
    assert photos.for_dish("Masala Dosa (Large)") == photos.for_dish("Masala Dosa")
    assert photos.for_dish("../../.env") is None and photos.for_dish("Moon Cheese") is None


def test_neighbouring_places_of_one_cuisine_look_different():
    places = json.loads((BACKEND_DIR / "data" / "restaurants.json").read_text("utf-8"))
    desserts = [
        photos.for_restaurant({"_id": p["id"], "cuisine": "Desserts"}) for p in places if p["cuisine"] == "Desserts"
    ]
    assert None not in desserts and len(set(desserts)) == 4


def test_covers_are_real_dishes():
    assert {name for names in photos._COVERS.values() for name in names} <= RECIPES
