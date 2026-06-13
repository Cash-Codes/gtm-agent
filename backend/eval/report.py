"""Human readable eval run: `python -m eval.report`.

Runs every golden case through the real pipeline and prints status + judge
scores. No assertions, this is the calibrating expectations. The pass/fail version is test_eval.py
"""

import asyncio

from app.domain.orchestrator import run_pipeline
from app.store.db import SessionLocal, engine
from app.store.models import Base, Run
from eval.cases import CASES
from eval.judge import judge_email


async def run_case(case):
    async with SessionLocal() as s:
        res = await run_pipeline(case.domain, s)
        run = await s.get(Run, res.id)
        evidence = (run.agent_trace or {}).get("evidence", []) if run else []

    scores = None
    if res.email and case.should_personalize:
        scores = await judge_email(res.email.subject, res.email.body, evidence)
    return res, scores


async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    print(f"{'kind':10}{'domain':34}{'expect':16}{'actual':16}{'grnd':6}scores")
    print("-" * 100)
    for case in CASES:
        res, scores = await run_case(case)
        sc = ""
        if scores:
            sc = f"rel={scores['relevance']:.2f} pers={scores['personalization']:.2f} tone={scores['tone']:.2f}"
        flag = "" if res.status == case.expect_status else "  <-- MISMATCH"
        print(f"{case.kind:10}{case.domain:34}{case.expect_status:16}{res.status:16}"
              f"{str(res.grounded):6}{sc}{flag}")


if __name__ == "__main__":
    asyncio.run(main())
