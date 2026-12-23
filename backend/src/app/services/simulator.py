"""Moves orders through their lifecycle. State lives in MongoDB, so a restart picks up where it left off."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from app.config.constants import ORDER_FLOW
from app.config.settings import get_settings
from app.repositories import orders

log = logging.getLogger(__name__)


async def tick(now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    moved = 0
    for order in await orders.due(now):
        following = ORDER_FLOW[ORDER_FLOW.index(order["status"]) + 1]
        wait = get_settings().sim_stage_seconds.get(following)
        next_at = now + timedelta(seconds=wait) if wait is not None else None
        if await orders.move(order["_id"], order["status"], following, now, next_at):
            moved += 1
    return moved


async def run_forever() -> None:
    while True:
        try:
            await tick()
        except Exception:
            log.exception("Order simulator tick failed; retrying")
        await asyncio.sleep(get_settings().sim_tick_seconds)
