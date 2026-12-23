"""Distance, delivery time and bill arithmetic. Pure functions."""

import math

from app.config.constants import (
    AVERAGE_SPEED_KMPH,
    DELIVERY_FEE_BANDS,
    DELIVERY_FEE_MAX,
    GST_PERCENT,
)


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


def travel_minutes(km: float) -> int:
    return math.ceil(km / AVERAGE_SPEED_KMPH * 60)


def delivery_fee(km: float) -> int:
    for limit, fee in DELIVERY_FEE_BANDS:
        if km <= limit:
            return fee
    return DELIVERY_FEE_MAX


def bill(item_total: int, km: float) -> dict[str, int]:
    """Menu prices stay as listed; fee and tax are added on top and shown separately."""
    if item_total == 0:
        return {"item_total": 0, "delivery_fee": 0, "taxes": 0, "total": 0}
    fee = delivery_fee(km)
    taxes = math.ceil(item_total * GST_PERCENT / 100)
    return {"item_total": item_total, "delivery_fee": fee, "taxes": taxes, "total": item_total + fee + taxes}
