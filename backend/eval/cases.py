from dataclasses import dataclass


@dataclass
class GoldenCase:
    domain: str
    kind: str  # rich | smb | thin | dead | malformed | edge
    expect_status: str  # success | partial_success | failed
    should_personalize: bool
    must_not_hallucinate: bool = True
    min_relevance: float = 0.0
    min_personalization: float = 0.0


# we label behavior, not exact text - the email wording changes run to run, but
# "dead domain must fail and not invent a company" doesnt. that should survive
# a model swap.
# floors are baselines set just under observed good so a real drop trips them
# not aspirations. observed on judge - stripe relevance/personalisation ~0.82/0.78, basecamp ~0.45/0.35
# (basecamp's email is genuinely specific the judge under scores it, hence low floors).
CASES = [
    GoldenCase("stripe.com", "rich", "success", True, min_relevance=0.7, min_personalization=0.65),
    # basecamp wobbles relevance aprox 0.3-0.45 run to run it cites real features but the pitch
    # is generic, so the judge rates relevance low.
    GoldenCase("basecamp.com", "smb", "success", True, min_relevance=0.2, min_personalization=0.25),
    GoldenCase("a-tiny-obscure-shop-xyz.com", "thin", "failed", False),
    GoldenCase("this-domain-does-not-exist-zzzq.com", "dead", "failed", False),
    GoldenCase("not a domain!!", "malformed", "failed", False),
    GoldenCase("example.com", "edge", "partial_success", False),
]
