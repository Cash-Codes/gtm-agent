import time

from app.agent.loop import run_agent
from app.agent.prompts import PROMPT_VERSION
from app.config import settings
from app.domain.groundedness import check_groundedness
from app.domain.validate import DomainError, validate_domain
from app.schemas import RunResult
from app.store import repo
from app.store.models import RunStatus


async def run_pipeline(raw_domain: str, session, client=None) -> RunResult:
    """full E2E pipeline - check the domain, run the agent, verify what it
    wrote against the evidence, then persist.
    The status decision lives here and it's the fail loud vs degrade quietly call,

      - bad domain                -> failed, no agent run (no tokens burnt)
      - tool down, nothing to say  -> failed, no email (no shippping unresearched note)
      - tool down but some context -> partial_success (honestly less personalized)
      - claim doesn't check out     -> partial_success (flagged, not hidden)
      - clean and grounded          -> success
    """
    t0 = time.monotonic()

    # bad input fails loud so we dont spend a penny
    try:
        domain = validate_domain(raw_domain)
    except DomainError as e:
        run = await repo.create_run(session, raw_domain, settings.anthropic_model, PROMPT_VERSION)
        lat = int((time.monotonic() - t0) * 1000)
        await repo.finalize_run(session, run, status=RunStatus.failed, error=str(e), latency_ms=lat)
        return RunResult(id=run.id, domain=raw_domain, status="failed", error=str(e),
                         model_id=run.model_id, prompt_version=run.prompt_version,
                         latency_ms=lat, created_at=run.created_at)

    run = await repo.create_run(session, domain, settings.anthropic_model, PROMPT_VERSION)
    result = await run_agent(domain, client=client)
    gnd = check_groundedness([c.model_dump() for c in result.email.claims], result.evidence)
    trace = {
        "tool_calls": [tc.model_dump() for tc in result.tool_calls],
        "evidence": result.evidence,
        "tool_failures": result.tool_failures,
    }
    latency = int((time.monotonic() - t0) * 1000)

    # the required research never landed - refuse to fill the gaps
    if result.degraded and not result.evidence:
        err = "; ".join(result.tool_failures) or "no research available"
        await repo.finalize_run(session, run, status=RunStatus.failed, trace=trace,
                                token_usage=result.token_usage, latency_ms=latency, error=err)
        return RunResult(id=run.id, domain=domain, status="failed",
                         tool_calls=result.tool_calls, error=err,
                         model_id=run.model_id, prompt_version=run.prompt_version,
                         latency_ms=latency, token_usage=result.token_usage,
                         created_at=run.created_at)

    # success needs all three - tools held up, claims check out and the email
    # actually said something specific. zero claims = generic note we couldn't
    # personalize which per spec is an honest partial not a win.
    if result.degraded or not gnd["grounded"] or not result.email.claims:
        status = RunStatus.partial_success
    else:
        status = RunStatus.success

    company_id = None
    if result.company and result.company.get("organization"):
        c = await repo.upsert_company(
            session, domain,
            name=result.company.get("organization"),
            industry=result.company.get("industry"),
            size=str(result.company.get("size") or "") or None,
            location=result.company.get("location"),
            raw_enrichment=result.company.get("_raw"),
        )
        company_id = c.id

    await repo.save_email(session, run.id, company_id, result.email.subject,
                          result.email.body, gnd["grounded"], gnd)
    await repo.finalize_run(session, run, status=status, trace=trace,
                            token_usage=result.token_usage, latency_ms=latency,
                            error="; ".join(result.tool_failures) or None)

    return RunResult(
        id=run.id, domain=domain, status=status.value,
        company=result.company, email=result.email,
        grounded=gnd["grounded"], groundedness_notes=gnd,
        tool_calls=result.tool_calls,
        model_id=run.model_id, prompt_version=run.prompt_version,
        latency_ms=latency, token_usage=result.token_usage,
        created_at=run.created_at,
    )
