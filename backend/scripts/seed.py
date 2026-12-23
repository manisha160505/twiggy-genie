"""Force a re-seed: python scripts/seed.py (from backend/, with src on PYTHONPATH)."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.database import session  # noqa: E402


async def main() -> None:
    await session.create_indexes()
    await session.seed(force=True)
    await session.close()
    print("Seeded.")


asyncio.run(main())
