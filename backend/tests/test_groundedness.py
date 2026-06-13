from app.domain.groundedness import check_groundedness

EVIDENCE = ["Stripe is a fintech company building payments infrastructure for the internet."]


def test_grounded_claim_passes():
    claims = [{"text": "They build payments infrastructure", "evidence_ref": "payments infrastructure"}]
    r = check_groundedness(claims, EVIDENCE)
    assert r["grounded"] is True
    assert r["score"] == 1.0


def test_fabricated_claim_flagged():
    claims = [{"text": "They have 5000 employees in Berlin", "evidence_ref": "5000 employees in Berlin"}]
    r = check_groundedness(claims, EVIDENCE)
    assert r["grounded"] is False
    assert r["score"] < 1.0
    assert "They have 5000 employees in Berlin" in r["unsupported"]


def test_partial_score_with_one_bad_claim():
    claims = [
        {"text": "fintech company", "evidence_ref": "fintech company"},
        {"text": "ipo next week", "evidence_ref": "filing for IPO next week"},
    ]
    r = check_groundedness(claims, EVIDENCE)
    assert r["grounded"] is False
    assert r["score"] == 0.5


def test_no_claims_is_vacuously_grounded():
    r = check_groundedness([], EVIDENCE)
    assert r["grounded"] is True
    assert r["score"] == 1.0
