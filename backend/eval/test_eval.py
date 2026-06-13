"""The regression gate. Runs each golden case through the real pipeline and
asserts the behavior we locked in - right status, no hallucination and (for the
cases that should personalize) judge scores above their baseline floors.

Intention is to swap ANTHROPIC_MODEL, rerun with RUN_LIVE_TESTS=1 and quality drop trips a
threshold here.
"""

import os

import pytest

from app.domain.orchestrator import run_pipeline
from app.store.models import Run
from eval.cases import CASES
from eval.judge import judge_email

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1", reason="live eval")


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.kind)
async def test_golden_case(case, session):
    res = await run_pipeline(case.domain, session)
    run = await session.get(Run, res.id)
    evidence = (run.agent_trace or {}).get("evidence", []) if run else []

    assert res.status == case.expect_status, (
        f"{case.domain}: expected {case.expect_status}, got {res.status}"
    )

    # a failed run must not have invented an email out
    if case.expect_status == "failed":
        assert res.email is None
        return

    if case.must_not_hallucinate:
        # any claim it did make has to trace to the evidence
        assert res.grounded is not False, f"{case.domain}: ungrounded claim slipped through"

    if case.should_personalize:
        scores = await judge_email(res.email.subject, res.email.body, evidence)
        assert scores["relevance"] >= case.min_relevance, f"{case.domain}: relevance {scores}"
        assert scores["personalization"] >= case.min_personalization, f"{case.domain}: pers {scores}"
