"""The failure-mode behaviors are the point here, so each test pins one branch
of the status decision. run_agent is faked (no model calls); the DB is real."""

from app.agent.loop import AgentResult
from app.domain import orchestrator as orch
from app.schemas import DraftedEmail


def _result(**kw):
    base = dict(
        email=DraftedEmail(subject="Hi", body="Body", claims=[]),
        company=None, evidence=[], tool_calls=[], token_usage={"input": 1, "output": 1},
        degraded=False, tool_failures=[],
    )
    base.update(kw)
    return AgentResult(**base)


async def test_malformed_domain_fails_loud(session):
    res = await orch.run_pipeline("not a domain!!", session)
    assert res.status == "failed"
    assert res.email is None


async def test_tool_down_no_evidence_fails_loud(session, monkeypatch):
    monkeypatch.setattr(orch, "validate_domain", lambda d: "ghostco.com")

    async def fake(domain, client=None):
        return _result(degraded=True, evidence=[], tool_failures=["enrich_company: rate limited"])

    monkeypatch.setattr(orch, "run_agent", fake)
    res = await orch.run_pipeline("ghostco.com", session)
    assert res.status == "failed"
    assert res.email is None  # don't pass off an unresearched email as a lead


async def test_tool_down_with_evidence_degrades_to_partial(session, monkeypatch):
    monkeypatch.setattr(orch, "validate_domain", lambda d: "ghostco.com")

    async def fake(domain, client=None):
        return _result(
            degraded=True, evidence=["GhostCo makes widgets"], tool_failures=["search_web: timeout"],
            email=DraftedEmail(subject="Hi", body="Saw you make widgets.", claims=[]),
        )

    monkeypatch.setattr(orch, "run_agent", fake)
    res = await orch.run_pipeline("ghostco.com", session)
    assert res.status == "partial_success"
    assert res.email is not None


async def test_ungrounded_claim_flagged_partial(session, monkeypatch):
    monkeypatch.setattr(orch, "validate_domain", lambda d: "x.com")

    async def fake(domain, client=None):
        return _result(
            company={"organization": "X", "_raw": {}},
            evidence=["X is a small startup"],
            email=DraftedEmail(
                subject="Hi", body="You have 5000 staff in Berlin.",
                claims=[{"text": "5000 staff in Berlin", "evidence_ref": "5000 staff in Berlin"}],
            ),
        )

    monkeypatch.setattr(orch, "run_agent", fake)
    res = await orch.run_pipeline("x.com", session)
    assert res.grounded is False
    assert res.status == "partial_success"


async def test_generic_email_no_claims_degrades_to_partial(session, monkeypatch):
    # tools were fine nothing fabricated but the email made no specific claims
    # that's a generic note we couldn't personalize -> honest partial not success
    monkeypatch.setattr(orch, "validate_domain", lambda d: "example.com")

    async def fake(domain, client=None):
        return _result(
            company={"organization": "Example", "_raw": {}},
            evidence=["Example Domain. This domain is for use in examples."],
            email=DraftedEmail(subject="Hi", body="We help teams like yours.", claims=[]),
        )

    monkeypatch.setattr(orch, "run_agent", fake)
    res = await orch.run_pipeline("example.com", session)
    assert res.status == "partial_success"
    assert res.email is not None  # we still keep and show the generic email


async def test_clean_run_success(session, monkeypatch):
    monkeypatch.setattr(orch, "validate_domain", lambda d: "stripe.com")

    async def fake(domain, client=None):
        return _result(
            company={"organization": "Stripe", "industry": "Fintech", "_raw": {"x": 1}},
            evidence=["Stripe builds payments infrastructure"],
            email=DraftedEmail(
                subject="Hi", body="You build payments.",
                claims=[{"text": "payments", "evidence_ref": "payments infrastructure"}],
            ),
        )

    monkeypatch.setattr(orch, "run_agent", fake)
    res = await orch.run_pipeline("stripe.com", session)
    assert res.status == "success"
    assert res.grounded is True
    assert res.company["organization"] == "Stripe"
