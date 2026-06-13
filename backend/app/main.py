from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.domain.orchestrator import run_pipeline
from app.ratelimit import rate_limit
from app.schemas import RunRequest, RunResult, RunSummary
from app.store import repo
from app.store.db import engine, get_session
from app.store.models import Base, Company, Email, Run
from eval.judge import judge_email


@asynccontextmanager
async def lifespan(_: FastAPI):
    # create tables on boot so 'docker compose up' + run is enough - no migration step
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="GTM Agent", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/runs", response_model=RunResult, dependencies=[Depends(rate_limit)])
async def create_run(req: RunRequest, session: AsyncSession = Depends(get_session)):
    return await run_pipeline(req.domain, session)


@app.get("/runs", response_model=list[RunSummary])
async def list_runs(session: AsyncSession = Depends(get_session)):
    runs = await repo.list_runs(session)
    return [
        RunSummary(
            id=r.id, domain=r.domain, status=r.status.value,
            model_id=r.model_id, prompt_version=r.prompt_version,
            latency_ms=r.latency_ms, token_usage=r.token_usage,
            error=r.error, created_at=r.created_at,
        )
        for r in runs
    ]


@app.post("/runs/{run_id}/score", dependencies=[Depends(rate_limit)])
async def score_run(run_id: str, session: AsyncSession = Depends(get_session)):
    """On demand LLM judge read for one run's email, shown in the UI. This is a
    live judge opinion for display - the drift protected regression gate stays
    offline in pytest. Persists the scores (+ per dimension reasons) on the email."""
    run = await session.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    email = (
        await session.execute(select(Email).where(Email.run_id == run_id))
    ).scalar_one_or_none()
    if email is None:
        raise HTTPException(status_code=400, detail="run has no email to score")

    evidence = (run.agent_trace or {}).get("evidence", [])
    scores = await judge_email(email.subject, email.body, evidence)
    email.eval_scores = scores
    await session.commit()
    return scores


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
        "eval_scores": email_row.eval_scores if email_row else None,
        "tool_calls": trace.get("tool_calls", []),
        # reproducibility metadata the store already keeps
        "model_id": run.model_id,
        "prompt_version": run.prompt_version,
        "latency_ms": run.latency_ms,
        "token_usage": run.token_usage,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "error": run.error,
    }
