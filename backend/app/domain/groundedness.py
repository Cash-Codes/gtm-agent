import re


def _norm(s: str) -> str:
    # lowercase, drop punctuation, squeeze whitespace so matching isn't brittle
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def _token_overlap(ref: str, corpus: str) -> float:
    # how much of the claim's wording actually shows up in the evidence
    toks = [t for t in _norm(ref).split() if len(t) > 2]
    if not toks:
        return 0.0
    hits = sum(1 for t in toks if t in corpus)
    return hits / len(toks)


def check_groundedness(
    claims: list[dict], evidence_snippets: list[str], threshold: float = 0.8
) -> dict:
    """Check each claim against what the tools actually returned.

    A claim passes if its evidence_ref turns up in the evidence - exact match or
    close enough by token overlap. No claims, nothing to fake, so it passes.
    just string matching, no LLM, so it stays cheap and can't drift.
    """
    corpus = _norm(" ".join(evidence_snippets))
    verdicts: list[dict] = []
    unsupported: list[str] = []

    for c in claims:
        ref = c.get("evidence_ref", "")
        supported = _norm(ref) in corpus or _token_overlap(ref, corpus) >= threshold
        verdicts.append({"text": c.get("text"), "supported": supported})
        if not supported:
            unsupported.append(c.get("text"))

    score = 1.0 if not claims else sum(v["supported"] for v in verdicts) / len(claims)
    return {
        "grounded": not unsupported,
        "score": score,
        "verdicts": verdicts,
        "unsupported": unsupported,
    }
