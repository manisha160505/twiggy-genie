"""Opening prompts that suit the time of day in India, plus the user's favourite when there is one."""

from datetime import datetime

from app.config.constants import IST
from app.services import orders

_BY_HOUR = [
    (5, 11, "breakfast", ["A South Indian breakfast", "Idli for two, not spicy", "Something quick in 30 minutes"]),
    (11, 16, "lunch", ["A filling lunch under 400", "Something spicy in 40 minutes", "A healthy bowl, well rated"]),
    (16, 19, "snack time", ["Chaat under 250", "A street food snack, not too hot", "Something sweet"]),
    (19, 23, "dinner", ["North Indian dinner under 500", "Spicy dinner for two", "The best rated place near me"]),
]  # fmt: skip
_LATE = (
    "late night",
    ["A dessert under 200", "Something light, not spicy", "The quickest thing you can get me"],
)


async def for_user(user: dict) -> dict:
    hour = datetime.now(IST).hour
    moment, prompts = next(((m, p) for start, end, m, p in _BY_HOUR if start <= hour < end), _LATE)
    usual = next((u for u in (await orders.usuals(user)).usuals if u.orderable_now), None)
    if usual:
        name = usual.dish.name.split(" (")[0]
        prompts = [f"My usual {name} from {usual.restaurant_name}", *prompts[:2]]
    return {"moment": moment, "prompts": prompts}
