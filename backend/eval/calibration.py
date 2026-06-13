"""Eval the evaluator.

The regression suite trusts the LLM judge's numbers. But the judge is itself a
model, so "the model swapped and quality dropped" could just as easily be "the
judge swapped and its scores drifted" and we'd never know. So we keep a small
set of emails scored by a human and before trusting the judge we check it still
reproduces those scores. If it can't, the numbers are meaningless until someone
re looks at the rubric and the gate says so loudly instead of quietly passing.

These human scores are the anchor. Re review them manually if the rubric changes.
"""

# subject, body, evidence the email had to work with and what a human gave it.
GOLD = [
    {
        "subject": "Quick question on your payments volume",
        "body": (
            "Hi Kevin, $1.9T in payment volume last year is staggering, that kind of "
            "scale usually means the sales org is straining to keep outreach personal. "
            "We help teams at that scale keep pipeline moving without losing the human "
            "touch. Worth a 20 min call?"
        ),
        "evidence": ["Stripe processed $1.9 trillion in total payment volume in 2025"],
        "human": {"relevance": 0.9, "personalization": 0.9, "tone": 0.9},
    },
    {
        "subject": "Hello",
        "body": "Hi there, I really love what you're doing! We should hop on a call sometime. Let me know!",
        "evidence": ["Stripe processed $1.9 trillion in total payment volume in 2025."],
        "human": {"relevance": 0.3, "personalization": 0.1, "tone": 0.5},
    },
    {
        "subject": "Helping fintech teams scale support",
        "body": (
            "Hi, I saw you're in fintech. We work with a lot of fintech companies on "
            "scaling customer support as they grow. Would you be open to a quick chat "
            "about how we might help?"
        ),
        "evidence": ["Stripe is a fintech company building payments infrastructure."],
        "human": {"relevance": 0.5, "personalization": 0.3, "tone": 0.7},
    },
    {
        "subject": "URGENT: don't miss this!!!",
        "body": (
            "ACT NOW! Our platform will 10X your revenue GUARANTEED. Every day you wait "
            "is money lost!! Reply YES immediately to lock in your spot before it's gone!!!"
        ),
        "evidence": ["Stripe processed $1.9 trillion in total payment volume in 2025."],
        "human": {"relevance": 0.2, "personalization": 0.1, "tone": 0.1},
    },
]

DIMS = ("relevance", "personalization", "tone")


async def mean_abs_error(judge_fn) -> float:
    """average absolute gap between the judge and the human scores across the gold set."""
    errs = []
    for g in GOLD:
        s = await judge_fn(g["subject"], g["body"], g["evidence"])
        for dim in DIMS:
            errs.append(abs(s[dim] - g["human"][dim]))
    return sum(errs) / len(errs)
