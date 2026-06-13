from app.schemas import DraftedEmail, RunResult


def test_drafted_email_claims_default_empty():
    e = DraftedEmail(subject="Hi", body="Body")
    assert e.claims == []


def test_drafted_email_with_claims():
    e = DraftedEmail(
        subject="Hi",
        body="They build payments.",
        claims=[{"text": "payments", "evidence_ref": "payments infrastructure"}],
    )
    assert e.claims[0].evidence_ref == "payments infrastructure"


def test_run_result_minimal():
    r = RunResult(id="1", domain="stripe.com", status="failed", error="bad domain")
    assert r.email is None
    assert r.tool_calls == []
