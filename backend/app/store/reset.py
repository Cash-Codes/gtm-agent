"""Wipe and recreate all tables. Works against whatever DATABASE_URL points at,
so it resets a local docker DB or the deployed one.

    python -m app.store.reset
"""

import asyncio

from app.store.db import engine
from app.store.models import Base


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    print("db reset - dropped and recreated all tables")


if __name__ == "__main__":
    asyncio.run(main())
