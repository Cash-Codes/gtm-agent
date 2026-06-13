from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.orchestrator import run_pipeline
from app.schemas import RunRequest, RunResult
from app.store.db import engine, get_session
from app.store.models import Base, Company, Email, Run


@asynccontextmanager
async def lifespan(_: FastAPI):
    # create tables on boot so 'docker compose up' + run is enough - no migration step
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="GTM Agent", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/runs", response_model=RunResult)
async def create_run(req: RunRequest, session: AsyncSession = Depends(get_session)):
    return await run_pipeline(req.domain, session)


@app.get("/runs/{run_id}")
async def get_run(run_id: str, session: AsyncSession = Depends(get_session)):
    run = await session.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")

    email_row = (
        await session.execute(select(Email).where(Email.run_id == run_id))
    ).scalar_one_or_none()

    email = company = None
    if email_row is not None:
        email = {"subject": email_row.subject, "body": email_row.body}
        if email_row.company_id:
            c = await session.get(Company, email_row.company_id)
            if c:
                company = {"name": c.name, "industry": c.industry,
                           "size": c.size, "location": c.location}

    trace = run.agent_trace or {}
    return {
        "id": run.id,
        "domain": run.domain,
        "status": run.status.value,
        "company": company,
        "email": email,
        "grounded": email_row.grounded if email_row else None,
        "groundedness_notes": email_row.groundedness_notes if email_row else None,
        "tool_calls": trace.get("tool_calls", []),
        "error": run.error,
    }
