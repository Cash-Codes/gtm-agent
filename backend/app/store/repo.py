from datetime import datetime, timezone

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.store.models import Company, Email, Run, RunStatus


async def list_runs(s: AsyncSession, limit: int = 25) -> list[Run]:
    rows = await s.execute(select(Run).order_by(desc(Run.created_at)).limit(limit))
    return list(rows.scalars().all())


async def create_run(s: AsyncSession, domain: str, model_id: str, prompt_version: str) -> Run:
    run = Run(
        domain=domain,
        status=RunStatus.running,
        model_id=model_id,
        prompt_version=prompt_version,
    )
    s.add(run)
    await s.commit()
    await s.refresh(run)
    return run


async def upsert_company(s: AsyncSession, domain: str, **fields) -> Company:
    existing = (
        await s.execute(select(Company).where(Company.domain == domain))
    ).scalar_one_or_none()
    if existing:
        for k, v in fields.items():
            setattr(existing, k, v)
        company = existing
    else:
        company = Company(domain=domain, **fields)
        s.add(company)
    await s.commit()
    await s.refresh(company)
    return company


async def finalize_run(
    s: AsyncSession,
    run: Run,
    *,
    status: RunStatus,
    trace: dict | None = None,
    token_usage: dict | None = None,
    latency_ms: int | None = None,
    error: str | None = None,
) -> None:
    run.status = status
    run.agent_trace = trace
    run.token_usage = token_usage
    run.latency_ms = latency_ms
    run.error = error
    run.finished_at = datetime.now(timezone.utc)
    await s.commit()


async def save_email(
    s: AsyncSession,
    run_id: str,
    company_id: str | None,
    subject: str,
    body: str,
    grounded: bool,
    notes: dict | None,
) -> Email:
    email = Email(
        run_id=run_id,
        company_id=company_id,
        subject=subject,
        body=body,
        grounded=grounded,
        groundedness_notes=notes,
    )
    s.add(email)
    await s.commit()
    await s.refresh(email)
    return email
