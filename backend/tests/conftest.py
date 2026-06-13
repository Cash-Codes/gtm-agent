import pytest

from app.store.db import SessionLocal, engine
from app.store.models import Base


@pytest.fixture
async def session():
    """Fresh schema per test, on the real Postgres from docker-compose."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        yield s
