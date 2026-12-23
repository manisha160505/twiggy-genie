import pytest

from app.agent import intent_rules as rules


@pytest.mark.parametrize(
    "text", ["yes", "Yes!", "yes please", "haan ji", "ok go ahead", "place the order", "kar do", "Confirm"]
)
def test_plain_yes(text):
    assert rules.is_yes(text)


@pytest.mark.parametrize(
    "text",
    ["yes but make it two", "yes?", "no", "is it spicy", "ok what about dessert", "yes and add a coke", "order biryani",
     "now", "", "don't place the order", "do not order it", "yes to 221B Baker Street"],
)  # fmt: skip
def test_not_a_yes(text):
    assert not rules.is_yes(text)


@pytest.mark.parametrize("text", ["no", "nope", "no thanks", "cancel", "don't order it", "nahi"])
def test_plain_no(text):
    assert rules.is_no(text)


@pytest.mark.parametrize("text", ["no onions please", "no, make it two", "yes"])
def test_not_a_no(text):
    assert not rules.is_no(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian", {"peanut"}),
        ("a vegetarian dinner without dairy under 350", {"dairy"}),
        ("jain food, gluten free", {"gluten"}),
        ("chinese food, I am allergic to soy", {"soy"}),
        ("I'm allergic to peanuts, eggs and shellfish", {"peanut", "egg", "shellfish"}),
        ("bina dairy ke kuch", {"dairy"}),
        ("no problem, add paneer", set()),
        ("egg fried rice please", set()),
        ("no thanks, get butter chicken", set()),
        ("not too spicy", set()),
        ("free delivery on egg biryani", set()),
        ("no tree nuts", {"tree_nut"}),
    ],
)
def test_stated_allergens(text, expected):
    assert rules.stated_allergens(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("something spicy under 300 that arrives in 30 minutes", 300),
        ("dinner under ₹1,500", 1500),
        ("within 30 minutes", None),
        ("within 300 min", None),
        ("300 ke andar kuch spicy", 300),
        ("order 10 paneer biryanis", None),
        ("dosas under 200 each", None),
        ("budget is 600", 600),
        ("max rs 450 please", 450),
    ],
)
def test_stated_cap(text, expected):
    assert rules.stated_cap(text) == expected


@pytest.mark.parametrize("text", ["something nice", "I'm hungry", "order food please", "mujhe bhook lagi hai"])
def test_nothing_to_go_on(text):
    assert rules.gives_nothing_to_go_on(text)


@pytest.mark.parametrize(
    "text", ["something spicy", "chaat", "good biryani", "food under 300", "something in 20 minutes", "yes"]
)
def test_something_to_go_on(text):
    assert not rules.gives_nothing_to_go_on(text)


def test_reference_without_anything_to_refer_to():
    assert rules.refers_to_nothing("make it two", cart_empty=True, first_message=True)
    assert not rules.refers_to_nothing("make it two", cart_empty=False, first_message=True)
    assert not rules.refers_to_nothing("make me a deal on biryani", cart_empty=True, first_message=True)
