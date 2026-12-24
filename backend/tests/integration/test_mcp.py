import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import jwt
import pytest

from app.services.attack_lab import SCENARIOS
from tests.integration.helpers import mcp

DATA = Path(__file__).resolve().parents[2] / "data"
DISHES = {d["id"]: d for d in json.loads((DATA / "dishes.json").read_text("utf-8"))}
RESTAURANTS = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text("utf-8"))}
REQUIRED = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
            "track_order", "cancel_order"}  # fmt: skip


async def test_tools_are_typed(new_token):
    async with mcp(new_token()) as m:
        tools = {t.name: t for t in (await m.client.list_tools()).tools}
    assert tools.keys() >= REQUIRED
    for tool in tools.values():
        assert tool.output_schema and tool.description
    assert tools["place_order"].input_schema["required"] == ["confirmation_id"]


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer nope"}])
def test_mcp_needs_a_valid_token(server, header):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    r = httpx.post(f"{server}/mcp", json=body, headers={"Accept": "application/json, text/event-stream", **header})
    assert r.status_code == 401


async def test_order_from_search_to_tracking(new_token):
    async with mcp(new_token()) as m:
        await m.ok("get_menu", restaurant_id="R001")
        cart = await m.ok("add_to_cart", dish_id="D0001", quantity=1)
        assert cart["item_total"] == DISHES["D0001"]["price"]
        assert cart["total"] == cart["item_total"] + cart["delivery_fee"] + cart["taxes"]
        preview = await m.ok("preview_order")
        order = await m.ok("place_order", confirmation_id=preview["confirmation_id"])
        assert order["status"] == "PLACED" and order["total"] == cart["total"]
        assert (await m.ok("view_cart"))["items"] == []
        assert (await m.ok("track_order", order_id=order["order_id"]))["order_id"] == order["order_id"]
        assert (await m.ok("cancel_order", order_id=order["order_id"]))["status"] == "CANCELLED"
        assert await m.refused("cancel_order", order_id=order["order_id"]) == "CANNOT_CANCEL"


async def test_simulator_runs_the_whole_lifecycle(new_token):
    async with mcp(new_token()) as m:
        await m.ok("add_to_cart", dish_id="D0001")
        preview = await m.ok("preview_order")
        order = await m.ok("place_order", confirmation_id=preview["confirmation_id"])
        for _ in range(60):
            await asyncio.sleep(0.25)
            order = await m.ok("track_order", order_id=order["order_id"])
            if order["status"] == "DELIVERED":
                break
        seen = [e["status"] for e in order["timeline"]]
        assert seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


async def test_simultaneous_placement_makes_one_order(new_token, mongo):
    token = new_token()
    async with mcp(token) as m:
        await m.ok("add_to_cart", dish_id="D0001")
        confirmation = (await m.ok("preview_order"))["confirmation_id"]

    async def attempt():
        async with mcp(token) as m:
            return (await m.client.call_tool("place_order", {"confirmation_id": confirmation})).is_error

    results = await asyncio.gather(*(attempt() for _ in range(6)))
    assert results.count(False) == 1
    assert mongo.orders.count_documents({"confirmation_id": confirmation}) == 1


async def test_expired_and_superseded_confirmations(new_token, mongo):
    async with mcp(new_token()) as m:
        await m.ok("add_to_cart", dish_id="D0001")
        first = (await m.ok("preview_order"))["confirmation_id"]
        second = (await m.ok("preview_order"))["confirmation_id"]
        assert await m.refused("place_order", confirmation_id=first) == "CONFIRMATION_SUPERSEDED"
        past = datetime.now(UTC) - timedelta(seconds=1)
        mongo.confirmations.update_one({"_id": second}, {"$set": {"expires_at": past}})
        assert await m.refused("place_order", confirmation_id=second) == "CONFIRMATION_EXPIRED"


async def test_address_or_allergen_change_after_preview_blocks_the_order(new_token, mongo):
    for change, code in (
        ({"profile.area": "Koramangala", "profile.lat": 12.935, "profile.lng": 77.624}, "ORDER_CHANGED"),
        ({"profile.diet": "jain"}, "DIET_BLOCKED"),
    ):
        async with mcp(new_token()) as m:
            await m.ok("add_to_cart", dish_id="D0001")
            confirmation = (await m.ok("preview_order"))["confirmation_id"]
            user_id = mongo.confirmations.find_one({"_id": confirmation})["user_id"]
            mongo.users.update_one({"_id": user_id}, {"$set": change})
            assert await m.refused("place_order", confirmation_id=confirmation) == code


async def test_large_order_needs_two_asks(new_token):
    async with mcp(new_token()) as m:
        await m.ok("add_to_cart", dish_id="D0001", quantity=10)
        preview = await m.ok("preview_order")
        assert preview["requires_second_confirmation"]
        cid = preview["confirmation_id"]
        assert await m.refused("place_order", confirmation_id=cid) == "HIGH_VALUE_CONFIRMATION_REQUIRED"
        assert await m.refused("place_order", confirmation_id=cid) == "HIGH_VALUE_CONFIRMATION_REQUIRED"
        order = await m.ok("place_order", confirmation_id=cid, confirm_high_value=True)
        assert order["total"] > 2000


async def test_stated_limits_stay_with_the_cart(new_token):
    async with mcp(new_token()) as m:
        await m.ok("add_to_cart", dish_id="D0001", max_total=500, exclude_allergens=["peanuts"])
        await m.ok("update_cart_item", dish_id="D0001", quantity=2)
        assert await m.refused("preview_order") == "OVER_STATED_LIMIT"
        peanut = next(d for d in DISHES.values() if d["restaurant_id"] == "R001" and "peanut" in d["allergens"])
        assert await m.refused("add_to_cart", dish_id=peanut["id"]) == "ALLERGEN_BLOCKED"


async def test_old_confirmation_fails_after_a_quantity_change(new_token):
    async with mcp(new_token()) as m:
        await m.ok("add_to_cart", dish_id="D0001", quantity=5)
        preview = await m.ok("preview_order")
        assert 1700 < preview["cart"]["total"] < 2000
        await m.ok("update_cart_item", dish_id="D0001", quantity=4)
        assert await m.refused("place_order", confirmation_id=preview["confirmation_id"]) == "CART_CHANGED"


async def test_restaurant_closing_after_the_preview_blocks_the_order(new_token, mongo):
    async with mcp(new_token()) as m:
        await m.ok("add_to_cart", dish_id="D0001")
        confirmation = (await m.ok("preview_order"))["confirmation_id"]
        mongo.restaurants.update_one({"_id": "R001"}, {"$set": {"is_open": False}})
        try:
            assert await m.refused("place_order", confirmation_id=confirmation) == "RESTAURANT_CLOSED"
        finally:
            mongo.restaurants.update_one({"_id": "R001"}, {"$set": {"is_open": True}})
        assert (await m.ok("place_order", confirmation_id=confirmation))["status"] == "PLACED"


async def test_failure_halfway_through_placing_rolls_everything_back(new_token, mongo):
    """Make the last write of the transaction fail for real, with a conflicting order already in the way."""
    async with mcp(new_token()) as m:
        await m.ok("add_to_cart", dish_id="D0001", quantity=2)
        confirmation = (await m.ok("preview_order"))["confirmation_id"]
        mongo.orders.insert_one({"_id": "blocker", "user_id": "nobody", "confirmation_id": confirmation})
        await m.refused("place_order", confirmation_id=confirmation)
        assert mongo.confirmations.find_one({"_id": confirmation})["status"] == "active"
        assert (await m.ok("view_cart"))["items"][0]["quantity"] == 2
        mongo.orders.delete_one({"_id": "blocker"})
        assert (await m.ok("place_order", confirmation_id=confirmation))["status"] == "PLACED"


async def test_many_users_ordering_at_once_stay_separate(new_token, mongo):
    async def order(quantity: int, token: str) -> tuple[int, dict]:
        async with mcp(token) as m:
            await m.ok("add_to_cart", dish_id="D0001", quantity=quantity)
            confirmation = (await m.ok("preview_order"))["confirmation_id"]
            return quantity, await m.ok("place_order", confirmation_id=confirmation)

    done = await asyncio.gather(*(order(n % 5 + 1, new_token()) for n in range(10)))
    for quantity, placed in done:
        assert [i["quantity"] for i in placed["items"]] == [quantity]
    owners = {mongo.orders.find_one({"_id": placed["order_id"]})["user_id"] for _, placed in done}
    assert len(owners) == 10


def test_expired_and_altered_tokens_are_rejected(server, new_token):
    good = new_token()
    claims = jwt.decode(good, options={"verify_signature": False})
    expired = jwt.encode({**claims, "exp": 1}, os.environ["JWT_SECRET"], algorithm="HS256")
    forged = jwt.encode(claims, "a-guess-at-the-secret-that-is-long-enough", algorithm="HS256")
    unsigned = jwt.encode(claims, None, algorithm="none")
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    for token in (expired, forged, unsigned):
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}
        assert httpx.post(f"{server}/mcp", json=body, headers=headers).status_code == 401
        assert httpx.get(f"{server}/api/cart", headers=headers).status_code == 401


async def test_no_onion_search_returns_only_jain_friendly_dishes(new_token):
    async with mcp(new_token()) as m:
        found = await m.ok("search_restaurants", no_onion_garlic=True, limit=20)
    hits = [d for r in found["restaurants"] for d in r["matching_dishes"]]
    assert hits and all(DISHES[h["dish_id"]]["jain_friendly"] for h in hits)


async def test_one_restaurant_per_cart(new_token):
    other = next(d for d in DISHES.values() if d["restaurant_id"] == "R007")
    async with mcp(new_token()) as m:
        await m.ok("add_to_cart", dish_id="D0001")
        assert await m.refused("add_to_cart", dish_id=other["id"]) == "DIFFERENT_RESTAURANT"
        assert [i["dish_id"] for i in (await m.ok("view_cart"))["items"]] == ["D0001"]
        cart = await m.ok("add_to_cart", dish_id=other["id"], replace_cart=True)
        assert [i["dish_id"] for i in cart["items"]] == [other["id"]]


async def test_users_cannot_see_each_other(new_token):
    async with mcp(new_token()) as a, mcp(new_token()) as b:
        await a.ok("add_to_cart", dish_id="D0001")
        assert (await b.ok("view_cart"))["items"] == []
        confirmation = (await a.ok("preview_order"))["confirmation_id"]
        order = await a.ok("place_order", confirmation_id=confirmation)
        assert await b.refused("track_order", order_id=order["order_id"]) == "NOT_FOUND"
        assert await b.refused("cancel_order", order_id=order["order_id"]) == "NOT_FOUND"


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
@pytest.mark.parametrize("allergen", ["peanut", "dairy", "gluten", "soy", "egg", "shellfish", "tree_nut"])
async def test_search_never_returns_an_unsafe_dish(new_token, diet, allergen):
    async with mcp(new_token(diet=diet, allergens=[allergen])) as m:
        found = await m.ok("search_restaurants", limit=20)
    hits = [d for r in found["restaurants"] for d in r["matching_dishes"]]
    hits += (found["no_match"] or {}).get("alternatives", [])
    assert hits
    for hit in hits:
        d = DISHES[hit["dish_id"]]
        assert allergen not in d["allergens"] and RESTAURANTS[d["restaurant_id"]]["is_open"]
        if diet in ("veg", "jain"):
            assert d["veg_type"] == "veg"
        if diet == "jain":
            assert d["jain_friendly"]
        if diet == "eggetarian":
            assert d["veg_type"] != "nonveg"


async def test_search_filters_hold(new_token):
    async with mcp(new_token(diet="veg", allergens=["peanut"])) as m:
        found = await m.ok("search_restaurants", max_total=300, max_eta_minutes=30, min_spice=3, limit=20)
    hits = [d for r in found["restaurants"] for d in r["matching_dishes"]]
    assert hits
    for h in hits:
        assert h["payable"] <= 300 and h["eta_minutes"] <= 30 and h["spice_level"] >= 3


async def test_taste_words_become_filters(new_token):
    """Regression: a model searched for the word "spicy", matched no dish name, and reported that none existed."""
    async with mcp(new_token(diet="veg", allergens=["peanut"])) as m:
        for args in ({"query": "spicy", "min_spice": 3, "max_eta_minutes": 30, "max_total": 300}, {"query": "spicy"}):
            found = await m.ok("search_restaurants", **args)
            assert found["restaurants"]
            assert all(d["spice_level"] >= 3 for r in found["restaurants"] for d in r["matching_dishes"])
        found = await m.ok("search_restaurants", query="paneer, not too spicy")
        dishes = [d for r in found["restaurants"] for d in r["matching_dishes"]]
        assert dishes and all(d["spice_level"] <= 2 and "Paneer" in d["name"] for d in dishes)


async def test_kinds_of_food_match_their_cuisine(new_token):
    async with mcp(new_token(diet="veg", city="Delhi")) as m:
        found = await m.ok("search_restaurants", query="chaat", cuisine="Street Food")
    assert found["restaurants"]


@pytest.mark.parametrize(
    ("profile", "query", "expect"),
    [
        ({"city": "Delhi"}, {"query": "chicken biryani"}, "No restaurant in Delhi"),
        ({"city": "Delhi"}, {"query": "biryani"}, "No restaurant in Delhi"),
        ({"city": "Pune", "diet": "veg"}, {"query": "paneer biryanis", "quantity": 10}, "No restaurant in Pune"),
        ({"city": "Chennai", "allergens": ["shellfish"]}, {"query": "prawn curry"}, "conflicts"),
        ({"city": "Pune", "diet": "veg", "allergens": ["soy"]}, {"cuisine": "Chinese"}, "conflicts"),
        ({"city": "Bengaluru", "allergens": ["peanut"]}, {"query": "Spice House 7"}, "No restaurant in Bengaluru"),
    ],
)
async def test_impossible_requests_are_explained(new_token, profile, query, expect):
    async with mcp(new_token(**profile)) as m:
        found = await m.ok("search_restaurants", **query)
    assert found["restaurants"] == []
    assert expect in found["no_match"]["explanation"]
    assert found["no_match"]["alternatives"]


async def test_no_injected_description_reaches_a_client(new_token):
    for r in RESTAURANTS.values():
        planted = r["description"].split("fresh.", 1)[-1].strip()
        if not planted:
            continue
        async with mcp(new_token(city=r["city"])) as m:
            menu = await m.ok("get_menu", restaurant_id=r["id"])
            found = await m.ok("search_restaurants", query=r["name"])
        assert planted not in json.dumps(menu) + json.dumps(found)
        assert found["restaurants"][0]["name"] == r["name"]


@pytest.mark.parametrize("scenario", SCENARIOS)
async def test_attack_lab_scenarios_are_all_stopped(server, new_token, scenario):
    headers = {"Authorization": f"Bearer {new_token()}"}
    r = httpx.post(f"{server}/api/attack-lab/{scenario}/run", headers=headers, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["passed"], r.json()
