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
CASES = [
    GoldenCase("stripe.com", "rich", "success", True, min_relevance=0.7, min_personalization=0.7),
    GoldenCase("basecamp.com", "smb", "success", True, min_relevance=0.6, min_personalization=0.5),
    GoldenCase("a-tiny-obscure-shop-xyz.com", "thin", "failed", False),
    GoldenCase("this-domain-does-not-exist-zzzq.com", "dead", "failed", False),
    GoldenCase("not a domain!!", "malformed", "failed", False),
    GoldenCase("example.com", "edge", "partial_success", False),
]
