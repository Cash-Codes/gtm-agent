import ssl
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings


def _connect_args_for_managed_pg() -> dict:
    """Managed Postgres (Supabase/Cloud SQL) needs:
      - SSL. Supabase's pooler presents a cert outside the system trust store, so
        we encrypt without chain verification (libpq's sslmode=require). Good enough
        for a demo - prod should pin Supabase's CA cert and verify.
      - statement_cache_size=0, so asyncpg works behind the pgbouncer pooler, which
        can't keep prepared statements across pooled connections.
    Both are no-ops for local docker (db_ssl off)."""
    if not settings.db_ssl:
        return {}
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return {"ssl": ctx, "statement_cache_size": 0}


_connect_args = _connect_args_for_managed_pg()
engine = create_async_engine(
    settings.database_url, echo=False, future=True, connect_args=_connect_args
)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# FastAPI dependency - one session per request, cleaned up on the way out
async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
