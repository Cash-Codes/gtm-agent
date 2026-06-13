import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.store.models import Base


@pytest.fixture
async def session():
    """Fresh schema + a fresh session per test, on the real Postgres from docker.

    NullPool + a pertest engine on purpose - pytest-asyncio gives each test its own
    event loop, and a pooled asyncpg connection from a previous test's loop blows up
    when reused. No pooling, no stale connections.
    """
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with maker() as s:
        yield s
    # NullPool keeps no idle connections, so there's nothing to dispose and
    # calling dispose() here just races the closing loop ("event loop is closed")
