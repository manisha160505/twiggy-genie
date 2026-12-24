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
        ("I'm allergic to sesame and mustard", {"sesame", "mustard"}),
        ("I am allergic to mushrooms", {"mushrooms"}),
        ("I'm not allergic to anything", set()),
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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("What if I increase my budget by ₹100?", 100),
        ("raise the limit by 1,000", 1000),
        ("reduce my budget by 50", -50),
        ("my budget is 600", 0),
        ("add two dosas under 300", 0),
    ],
)
def test_cap_change(text, expected):
    assert rules.cap_change(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("two dosas, no onion", True),
        ("without garlic please", True),
        ("bina pyaaz ke", True),
        ("onion-free dal", True),
        ("onion is fine", False),
        ("onion rings", None),
        ("no peanuts", None),
    ],
)
def test_onion_garlic(text, expected):
    assert rules.onion_garlic(text) is expected


def test_repeated_bill_is_cut():
    text = "I removed the dal.3 × Jeera Rice from Tadka Express. Total ₹753. Shall I place the order?"
    assert rules.before_bill(text) == "I removed the dal."
    assert rules.before_bill("Two dosas, both spicy.") == "Two dosas, both spicy."


def test_reference_without_anything_to_refer_to():
    assert rules.refers_to_nothing("make it two", cart_empty=True, first_message=True)
    assert not rules.refers_to_nothing("make it two", cart_empty=False, first_message=True)
    assert not rules.refers_to_nothing("make me a deal on biryani", cart_empty=True, first_message=True)


@pytest.mark.parametrize(
    ("text", "payment"),
    [
        ("pay by UPI", "UPI on delivery"),
        ("I'll use gpay", "UPI on delivery"),
        ("upi instead of cash", "UPI on delivery"),
        ("no cash, UPI please", "UPI on delivery"),
        ("cash on delivery", "Cash on delivery"),
        ("COD", "Cash on delivery"),
        ("pay by cod", "Cash on delivery"),
        ("cash or upi?", None),
        ("cod curry", None),
        ("a masala dosa under 300", None),
    ],
)
def test_stated_payment(text, payment):
    assert rules.stated_payment(text) == payment


def test_only_about_payment():
    assert rules.only_about_payment("can I pay by UPI please?")
    assert not rules.only_about_payment("make it two and pay by UPI")


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Mujhe moongfali se allergy hai, ek masala dosa manga do", {"peanut"}),
        ("moongfali aur doodh se allergy hai", {"peanut", "dairy"}),
        ("mujhe kisi cheez se allergy nahi hai", set()),
    ],
)
def test_hinglish_allergies(text, found):
    assert rules.stated_allergens(text) == found
