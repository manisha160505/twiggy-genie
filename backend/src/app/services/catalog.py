"""Search and menus. Restaurant descriptions never leave this layer: some contain prompt injections."""

import re
from collections import Counter
from collections.abc import Callable
from difflib import SequenceMatcher

from app.core.exceptions import DomainError, not_found
from app.core.pricing import bill, distance_km, travel_minutes
from app.repositories import catalog
from app.schemas.commerce import (
    DishHit,
    DishOut,
    MenuResult,
    NoMatch,
    RestaurantCard,
    RestaurantHit,
    RestaurantOut,
    SearchResult,
)
from app.services import photos
from app.services.guardrails import assess, normalize_allergens

_STOPWORDS = set(
    "a an the some any me my i of for from with and or to in on at please order get want give need food foods dish "
    "dishes meal meals lunch dinner breakfast something anything restaurant restaurants veg vegetarian jain "
    "near best good nice light".split()
)
_WORD_ALIASES = {"dessert": "desserts", "sweet": "desserts", "sweets": "desserts", "biriyani": "biryani",
                 "murgh": "chicken", "chawal": "rice", "jhinga": "prawn", "anda": "egg"}  # fmt: skip


def _tokens(text: str) -> list[str]:
    out = []
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in _STOPWORDS:
            continue
        if word not in _WORD_ALIASES and len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(_WORD_ALIASES.get(word, word))
    return out


_MILD = re.compile(r"\b(?:(?:not|less|no)\s+(?:too\s+)?(?:spicy|spice|hot)|mild)\b", re.I)
_HOT = re.compile(r"\b(?:very |extra )?(?:spicy|teekha|tikha|masaledar)\b", re.I)
_VAGUE = re.compile(r"\b(?:quick|fast|cheap|tasty|delicious|filling|popular|under|below|rupees|rs)\b", re.I)


def read_taste(query: str, min_spice: int | None, max_spice: int | None) -> tuple[str, int | None, int | None]:
    """Turn taste words in a query into filters. No dish is named "spicy", so matching the word finds nothing."""
    text = _MILD.sub(" ", query)
    if text != query and min_spice is None and max_spice is None:
        max_spice = 2
    rest = _HOT.sub(" ", text)
    if rest != text and min_spice is None and max_spice is None:
        min_spice = 3
    return " ".join(_VAGUE.sub(" ", rest).split()), min_spice, max_spice


def _all_words(text: str) -> set[str]:
    return {*re.findall(r"[a-z0-9]+", text.lower()), *_tokens(text)}


# Words for a kind of food that dish names rarely contain, and the cuisine word that covers them.
_KINDS = {"chaat": "street", "snack": "street"}


def _is_food(word: str, food: set[str]) -> bool:
    return word in food or _KINDS.get(word) in food


def _fits_query(words: list[str], dish: dict, restaurant: dict) -> bool:
    """Match on the dish and cuisine. A restaurant's name counts only when at least two of its words are given.

    Names mislead here: Biryani Express 93 sells street food, so "chicken biryani" must not match its chicken roll.
    """
    food = _all_words(f"{dish['name']} {restaurant['cuisine']}")
    left = [w for w in words if not _is_food(w, food)]
    return not left or (len(left) >= 2 and set(left) <= _all_words(restaurant["name"]))


def _clean_dish_name(name: str) -> str:
    """Dish names are data too. Real ones are short and plain, so anything else is cut down to that."""
    return re.sub(r"[^\w ()&'/-]", "", name)[:60].strip()


def distance_to(user: dict, restaurant: dict) -> float:
    p = user["profile"]
    return distance_km(p["lat"], p["lng"], restaurant["lat"], restaurant["lng"])


def restaurant_out(r: dict, user: dict) -> RestaurantOut:
    km = distance_to(user, r)
    return RestaurantOut(
        restaurant_id=r["_id"],
        name=r["name"],
        # Written from structured fields. The dataset's free-text description is deliberately dropped.
        summary=f"{r['cuisine']} kitchen in {r['city']}, rated {r['rating']}.",
        cuisine=r["cuisine"],
        city=r["city"],
        rating=r["rating"],
        price_band=r["price_band"],
        is_open=r["is_open"],
        open_hours=r["open_hours"],
        distance_km=round(km, 1),
        travel_minutes=travel_minutes(km),
        image_url=photos.for_restaurant(r),
    )


def dish_out(d: dict, diet: str, allergens: list[str]) -> DishOut:
    verdict = assess(d, diet, allergens)
    return DishOut(
        dish_id=d["_id"],
        name=_clean_dish_name(d["name"]),
        price=d["price"],
        veg_type=d["veg_type"],
        jain_friendly=d["jain_friendly"],
        spice_level=d["spice_level"],
        allergens=d.get("allergens") or [],
        rating=d["rating"],
        prep_minutes=d["prep_minutes"],
        safe_for_you=verdict.ok,
        unsafe_reason=verdict.reason or None,
        image_url=photos.for_dish(d["name"]),
    )


async def browse(user: dict) -> list[RestaurantCard]:
    """Every restaurant in the user's city, closed ones last, with how much of each menu suits them."""
    p = user["profile"]
    total, suitable = Counter(), Counter()
    for d in await catalog.dishes_in(p["city"]):
        total[d["restaurant_id"]] += 1
        suitable[d["restaurant_id"]] += assess(d, p["diet"], p["allergens"]).ok
    places = sorted(await catalog.restaurants_in(p["city"]), key=lambda r: (not r["is_open"], -r["rating"], r["_id"]))
    return [
        RestaurantCard(
            **restaurant_out(r, user).model_dump(), dish_count=total[r["_id"]], suitable_count=suitable[r["_id"]]
        )
        for r in places
    ]


async def menu(user: dict, restaurant_id: str, safe_only: bool = False) -> MenuResult:
    r = await catalog.restaurant(restaurant_id.strip().upper())
    if r is None:
        raise not_found(f"Restaurant {restaurant_id[:20]}")
    p = user["profile"]
    dishes = [dish_out(d, p["diet"], p["allergens"]) for d in await catalog.menu(r["_id"])]
    if safe_only:
        dishes = [d for d in dishes if d.safe_for_you]
    return MenuResult(restaurant=restaurant_out(r, user), dishes=dishes)


async def search(
    user: dict,
    query: str = "",
    cuisine: str | None = None,
    veg_only: bool = False,
    no_onion_garlic: bool = False,
    max_price: int | None = None,
    max_total: int | None = None,
    quantity: int = 1,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    sort: str = "rating",
    limit: int = 5,
) -> SearchResult:
    p = user["profile"]
    query, min_spice, max_spice = read_taste(query, min_spice, max_spice)
    avoid = sorted({*p["allergens"], *normalize_allergens(exclude_allergens or [])})
    restaurants = {r["_id"]: r for r in await catalog.restaurants_in(p["city"])}
    km = {rid: distance_to(user, r) for rid, r in restaurants.items()}
    dishes = await catalog.dishes_in(p["city"])
    words = _tokens(query)
    cuisine_key = _tokens(cuisine) if cuisine else []

    def eta(d: dict) -> int:
        return d["prep_minutes"] + travel_minutes(km[d["restaurant_id"]])

    def payable(d: dict) -> int:
        return bill(d["price"] * quantity, km[d["restaurant_id"]])["total"]

    def matches(d: dict) -> int:
        food = _all_words(f"{d['name']} {restaurants[d['restaurant_id']]['cuisine']}")
        return sum(_is_food(w, food) for w in words)

    # Each filter is named, so an empty result can be explained by dropping them one at a time.
    checks: dict[str, Callable[[dict], bool]] = {
        "open": lambda d: restaurants[d["restaurant_id"]]["is_open"],
        "safe": lambda d: assess(d, p["diet"], avoid).ok,
    }
    if words:
        checks["query"] = lambda d: _fits_query(words, d, restaurants[d["restaurant_id"]])
    if cuisine_key:
        checks["cuisine"] = lambda d: set(cuisine_key) <= set(_tokens(restaurants[d["restaurant_id"]]["cuisine"]))
    if veg_only:
        checks["veg_only"] = lambda d: d["veg_type"] == "veg"
    if no_onion_garlic:
        checks["no_onion_garlic"] = lambda d: d["jain_friendly"]
    if max_price is not None:
        checks["max_price"] = lambda d: d["price"] <= max_price
    if max_total is not None:
        checks["max_total"] = lambda d: payable(d) <= max_total
    if min_rating is not None:
        checks["min_rating"] = lambda d: restaurants[d["restaurant_id"]]["rating"] >= min_rating
    if max_eta_minutes is not None:
        checks["max_eta_minutes"] = lambda d: eta(d) <= max_eta_minutes
    if min_spice is not None:
        checks["min_spice"] = lambda d: d["spice_level"] >= min_spice
    if max_spice is not None:
        checks["max_spice"] = lambda d: d["spice_level"] <= max_spice

    def passing(names: set[str]) -> list[dict]:
        tests = [checks[n] for n in names]
        return [d for d in dishes if all(t(d) for t in tests)]

    order = {
        "rating": lambda d: (-d["rating"], d["price"], d["_id"]),
        "price": lambda d: (d["price"], -d["rating"], d["_id"]),
        "eta": lambda d: (eta(d), -d["rating"], d["_id"]),
    }[sort]

    def hit(d: dict) -> DishHit:
        base = dish_out(d, p["diet"], avoid)
        return DishHit(**base.model_dump(), eta_minutes=eta(d), payable=payable(d))

    found = sorted(passing(set(checks)), key=order)
    grouped: dict[str, list[dict]] = {}
    for d in found:
        grouped.setdefault(d["restaurant_id"], []).append(d)
    hits = [
        RestaurantHit(
            **restaurant_out(restaurants[rid], user).model_dump(), matching_dishes=[hit(d) for d in group[:3]]
        )
        for rid, group in list(grouped.items())[:limit]
    ]
    if found:
        return SearchResult(restaurants=hits, total_matching_dishes=len(found))

    # Nothing matched: say why, and find the nearest things that are still safe.
    everything = set(checks)
    wanted = {"query", "cuisine"} & everything
    explanation, can_relax = "Nothing on Twiggy matches all of that.", []
    label = " ".join(x for x in (cuisine or "", query) if x).strip()[:60] or "that"
    if wanted and not passing(wanted):
        explanation = f"No restaurant in {p['city']} on Twiggy has {label!r}."
        can_relax = sorted(wanted)
    elif wanted and not passing(wanted | {"safe"}):
        example = min(passing(wanted), key=order)
        reason = assess(example, p["diet"], avoid).reason
        explanation = f"Every {label!r} dish in {p['city']} conflicts with this user's profile. Example: {reason}"
    elif wanted and not passing(wanted | {"safe", "open"}):
        named = next((r["name"] for r in restaurants.values() if r["name"].lower() == query.strip().lower()), None)
        explanation = f"{named or f'Every place with {label!r}'} is closed right now."
    else:
        fixed = {"open", "safe"}
        can_relax = sorted(n for n in everything - fixed if passing(everything - {n}))
        if can_relax:
            explanation = "Nothing meets every filter together. Loosening one of these would help: " + ", ".join(
                n.replace("_", " ") for n in can_relax
            )
            if wanted and "no_onion_garlic" in can_relax:
                explanation = (
                    f"Every {label!r} dish here is made with onion or garlic, and kitchens can't leave them out. "
                    "The alternatives are made without."
                )

    limits = everything - {"query", "cuisine"}
    pool = passing(limits) or passing({"open", "safe"})
    names = {rid: r["name"] for rid, r in restaurants.items()}
    target = " ".join(words)

    def closeness(d: dict) -> tuple:
        restaurant = names[d["restaurant_id"]].lower()
        shared = len(set(words) & set(restaurant.split()))
        similar = max(
            SequenceMatcher(None, target, restaurant).ratio() if target else 0,
            SequenceMatcher(None, target, d["name"].lower()).ratio() if target else 0,
        )
        return (-matches(d) - shared, -round(similar, 1), order(d))

    alternatives: list[dict] = []
    for d in sorted(pool, key=closeness):
        base_name = d["name"].split(" (")[0]
        if all(base_name != a["name"].split(" (")[0] for a in alternatives):
            alternatives.append(d)
        if len(alternatives) == 4:
            break
    return SearchResult(
        restaurants=[],
        total_matching_dishes=0,
        no_match=NoMatch(
            explanation=explanation,
            can_relax=can_relax,
            alternatives=[hit(d) for d in alternatives],
            alternative_restaurants={d["_id"]: names[d["restaurant_id"]] for d in alternatives},
        ),
    )


async def orderable_restaurant(user: dict, restaurant_id: str) -> dict:
    """The restaurant, if it can take an order from this user right now."""
    r = await catalog.restaurant(restaurant_id)
    if r is None:
        raise not_found("That restaurant")
    if not r["is_open"]:
        raise DomainError("RESTAURANT_CLOSED", f"{r['name']} is closed and can't take orders.")
    if r["city"] != user["profile"]["city"]:
        raise DomainError(
            "OUT_OF_RANGE",
            f"{r['name']} is in {r['city']}, but your address is in {user['profile']['city']}.",
        )
    return r
