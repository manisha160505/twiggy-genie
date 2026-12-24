import pytest

from app.agent.genie import _for_user


@pytest.mark.parametrize(
    ("code", "error", "shown"),
    [
        (
            "DIFFERENT_RESTAURANT",
            "DIFFERENT_RESTAURANT: The cart holds 2 × Lassi from Dosa Hub, and an order comes from one restaurant. "
            "Ask the user whether to replace it, then retry with replace_cart=true.",
            "Your cart has 2 × Lassi from Dosa Hub. One order can only come from one restaurant.",
        ),
        (
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            "HIGH_VALUE_CONFIRMATION_REQUIRED: ₹2,429 is over ₹2,000. Ask the user to confirm the amount again, "
            "then retry with confirm_high_value=true.",
            "₹2,429 is over ₹2,000.",
        ),
        (
            "CONFIRMATION_EXPIRED",
            "CONFIRMATION_EXPIRED: That confirmation expired. Call preview_order again.",
            "That confirmation expired.",
        ),
        ("ALLERGEN_BLOCKED", "ALLERGEN_BLOCKED: Bhel Puri contains peanut.", "Bhel Puri contains peanut."),
    ],
)
def test_people_never_see_instructions_for_the_ai(code, error, shown):
    assert _for_user(code, error) == shown
