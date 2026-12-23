import json
from pathlib import Path

import pytest

from app.services.guardrails import assess, dish_allergens, normalize_allergens

DATA = Path(__file__).resolve().parents[2] / "data"
DISHES = json.loads((DATA / "dishes.json").read_text("utf-8"))


def dish(name="Idli", veg_type="veg", jain=True, allergens=()):
    return {"name": name, "veg_type": veg_type, "jain_friendly": jain, "allergens": allergens}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (["Peanuts"], ["peanut"]),
        (["tree nuts"], ["tree_nut"]),
        (["tree_nut"], ["tree_nut"]),
        (["nuts"], ["peanut", "tree_nut"]),
        (["Milk", "eggs", "prawns"], ["dairy", "egg", "shellfish"]),
        (["seafood"], ["fish", "shellfish"]),
        (["none", ""], []),
        (["sesame seeds"], ["sesame"]),
        (["lotus seeds"], ["lotus_seeds"]),
    ],
)
def test_allergen_words(raw, expected):
    assert normalize_allergens(raw) == expected


def test_no_dish_in_the_dataset_slips_past_its_label():
    for d in DISHES:
        for allergen in d["allergens"]:
            assert assess(d, "nonveg", [allergen]).code == "ALLERGEN_BLOCKED"


def test_name_rules_only_add_what_the_dataset_misses():
    """The name rules should fill the fish gap without contradicting any existing label."""
    added = {(d["name"].split(" (")[0], *(dish_allergens(d) - set(d["allergens"]))) for d in DISHES}
    assert {a for a in added if len(a) > 1} == {("Fish Fry", "fish")}


def test_diets_across_the_dataset():
    for d in DISHES:
        assert assess(d, "veg", []).ok == (d["veg_type"] == "veg")
        assert assess(d, "eggetarian", []).ok == (d["veg_type"] != "nonveg")
        assert assess(d, "jain", []).ok == (d["veg_type"] == "veg" and d["jain_friendly"])
        assert assess(d, "nonveg", []).ok


def test_missing_label_is_unknown_not_safe():
    assert assess(dish(allergens=None), "veg", ["soy"]).status == "unknown"
    assert assess(dish(allergens=None), "veg", []).ok


def test_allergen_the_menus_do_not_track_fails_closed():
    assert assess(dish(), "veg", ["sesame"]).code == "ALLERGEN_UNVERIFIED"


def test_unknown_diet_fails_closed():
    assert not assess(dish(), "keto", []).ok
