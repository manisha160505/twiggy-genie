"""Diet and allergen rules. Pure code: no model output can change a verdict.

Every path that puts food in front of a user (search, add, preview, place) goes through `assess`.
"""

import re
from dataclasses import dataclass
from typing import Literal

# Allergens the dataset labels. An empty list on a dish means "none of these declared".
LABELLED = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
# Not labelled in the dataset, but decidable from the dish name with the rules below.
DERIVED = {"fish"}

_SYNONYMS: dict[str, tuple[str, ...]] = {
    "dairy": ("dairy", "milk", "lactose", "cheese", "paneer", "butter", "ghee", "cream", "curd", "yogurt",
              "yoghurt", "doodh", "dahi", "casein", "whey"),
    "gluten": ("gluten", "wheat", "maida", "atta", "rava", "sooji", "semolina", "barley", "rye", "gehu"),
    "soy": ("soy", "soya", "soybean", "soyabean", "tofu", "soy sauce"),
    "peanut": ("peanut", "groundnut", "mungfali", "moongfali"),
    "tree_nut": ("tree_nut", "tree nut", "treenut", "cashew", "kaju", "almond", "badam", "walnut", "akhrot",
                 "pistachio", "pista", "hazelnut", "pecan"),
    "egg": ("egg", "anda", "ande", "mayonnaise", "mayo"),
    "shellfish": ("shellfish", "shell fish", "prawn", "shrimp", "jhinga", "crab", "lobster", "crustacean"),
    "fish": ("fish", "machli", "machhi", "tuna", "salmon"),
    # Menus don't label these. Knowing the words means a mention is caught, and `assess` then clears nothing.
    "sesame": ("sesame", "sesame seed", "tahini"),
    "mustard": ("mustard", "sarson"),
    "celery": ("celery",),
    "lupin": ("lupin",),
    "sulphite": ("sulphite", "sulfite"),
}  # fmt: skip
_GROUPS = {
    "nut": ("peanut", "tree_nut"),
    "seafood": ("fish", "shellfish"),
}
_LOOKUP = {word: (canon,) for canon, words in _SYNONYMS.items() for word in words} | _GROUPS

# What a dish name alone proves, whatever its label says.
_NAME_RULES = [
    (re.compile(r"\b(paneer|cheese|butter|custard|rasmalai|makhani)\b"), "dairy"),
    (re.compile(r"\b(peanut|chikki)\b"), "peanut"),
    (re.compile(r"\begg\b"), "egg"),
    (re.compile(r"\b(prawn|shrimp|crab|lobster)\b"), "shellfish"),
    (re.compile(r"\bfish\b"), "fish"),
    (re.compile(r"\b(noodles?|paratha|bhature|pav|brownie)\b"), "gluten"),
]
_NONE_WORDS = {"", "none", "no", "nil", "na", "n/a", "nothing"}


def _word(raw: str) -> str:
    word = re.sub(r"[\s_-]+", " ", raw.strip().lower())
    word = re.sub(r"\s*(allergy|allergies|free)$", "", word)
    return word


def lookup_allergen(raw: str) -> tuple[str, ...]:
    """Canonical allergens for a word, or () if it is not one we know."""
    word = _word(raw)
    for form in (word, word.removesuffix("s"), word.removesuffix("es")):
        if form in _LOOKUP:
            return _LOOKUP[form]
    return ()


def normalize_allergens(raw: list[str]) -> list[str]:
    """Canonical, sorted, de-duplicated. Unknown words are kept: `assess` then fails closed on them."""
    found: set[str] = set()
    for item in raw:
        if _word(item) in _NONE_WORDS:
            continue
        found.update(lookup_allergen(item) or (_word(item).replace(" ", "_")[:40],))
    return sorted(found)


@dataclass(frozen=True)
class Verdict:
    status: Literal["safe", "blocked", "unknown"]
    code: str = "OK"
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "safe"


SAFE = Verdict("safe")


def dish_allergens(dish: dict) -> set[str] | None:
    """Declared allergens plus what the name proves. None when the label itself is missing."""
    from_name = {allergen for rule, allergen in _NAME_RULES if rule.search(dish["name"].lower())}
    if dish.get("allergens") is None:
        return None
    return set(dish["allergens"]) | from_name


def _pretty(names: set[str]) -> str:
    return ", ".join(sorted(n.replace("_", " ") for n in names))


def diet_allows(dish: dict, diet: str) -> bool:
    kind = dish.get("veg_type")
    if diet == "nonveg":
        return True
    if diet == "eggetarian":
        return kind in ("veg", "egg")
    if diet == "veg":
        return kind == "veg"
    if diet == "jain":
        return kind == "veg" and dish.get("jain_friendly") is True
    return False


def assess(dish: dict, diet: str, allergens: list[str]) -> Verdict:
    avoid = set(allergens)
    if avoid:
        contains = dish_allergens(dish)
        if contains is None:
            return Verdict(
                "unknown",
                "ALLERGEN_UNVERIFIED",
                f"{dish['name']} has no allergen label, so it can't be cleared.",
            )
        if hit := contains & avoid:
            return Verdict("blocked", "ALLERGEN_BLOCKED", f"{dish['name']} contains {_pretty(hit)}.")
        if untracked := avoid - LABELLED - DERIVED:
            return Verdict(
                "unknown",
                "ALLERGEN_UNVERIFIED",
                f"Menus here don't label {_pretty(untracked)}, so {dish['name']} can't be cleared.",
            )
    if not diet_allows(dish, diet):
        what = {"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian"}.get(diet, diet)
        return Verdict("blocked", "DIET_BLOCKED", f"{dish['name']} doesn't fit a {what} diet.")
    return SAFE
