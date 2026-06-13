"""Replay mode: redraft from a run's *stored* tool outputs instead of calling
the live APIs again.

A run is never byte reproducible - the web moves and the APIs are flaky - but the
model step is, if you freeze its inputs. We persisted every tool output in
runs.agent_trace.evidence, so this reruns just the drafting against that frozen
evidence and shows what the model writes now. Handy for debugging a bad email or
A/Bing a prompt/model change without rehitting (or repaying) the tools.

    python -m app.agent.replay <run_id>
"""

import asyncio
import sys

import anthropic
from sqlalchemy import select

from app.agent.prompts import DRAFT_INSTRUCTION, SYSTEM_PROMPT
from app.config import settings
from app.domain.groundedness import check_groundedness
from app.schemas import DraftedEmail
from app.store.db import SessionLocal
from app.store.models import Email, Run


async def draft_from_evidence(domain: str, evidence: list[str], client=None) -> DraftedEmail:
    """Same system prompt + draft step as a live run, but the research is handed
    in as frozen text rather than fetched. Isolates the model from the live web."""
    client = client or anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    evidence_text = "\n\n".join(evidence) if evidence else "(no research available)"
    messages = [
        {"role": "user", "content": f"Research and draft an email for: {domain}"},
        {"role": "user", "content": f"Research already gathered by the tools:\n\n{evidence_text}"},
        {"role": "user", "content": DRAFT_INSTRUCTION},
    ]
    parsed = await client.messages.parse(
        model=settings.anthropic_model,
        max_tokens=1024,
        temperature=0.2,
        system=SYSTEM_PROMPT,
        messages=messages,
        output_format=DraftedEmail,
    )
    return parsed.parsed_output


async def replay(run_id: str) -> None:
    async with SessionLocal() as s:
        run = await s.get(Run, run_id)
        if run is None:
            print(f"no run {run_id}")
            return
        email = (
            await s.execute(select(Email).where(Email.run_id == run_id))
        ).scalar_one_or_none()
        evidence = (run.agent_trace or {}).get("evidence", [])

    print(f"replaying {run.domain} (run {run_id[:8]}) against {len(evidence)} stored evidence block(s)\n")
    if email:
        print(f"ORIGINAL  {email.subject}\n          {email.body[:300]}\n")

    new = await draft_from_evidence(run.domain, evidence)
    gnd = check_groundedness([c.model_dump() for c in new.claims], evidence)
    print(f"REPLAYED  {new.subject}\n          {new.body[:300]}\n")
    print(f"claims {len(new.claims)} | grounded {gnd['grounded']} ({gnd['score'] * 100:.0f}%)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python -m app.agent.replay <run_id>")
        sys.exit(1)
    asyncio.run(replay(sys.argv[1]))
