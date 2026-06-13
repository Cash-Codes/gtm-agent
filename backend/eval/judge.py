import anthropic
from pydantic import BaseModel

from app.config import settings

# bump when the rubric changes - stored alongside every score so a number is
# always traceable to the rubric + model that produced it
JUDGE_VERSION = "judge-v1"

JUDGE_PROMPT = """You score cold outbound emails, strictly. Three scores, each 0.0-1.0:

- relevance: is this clearly about THIS company, with a plausible reason to reach out?
- personalization: does it lean on specific, true facts about the company or is it
  filler that could go to anyone?
- tone: professional, concise, not spammy, one clear ask?

Anchors so the scale doesn't drift
  personalization 1.0 -> cites a real specific fact ("your $1.9T payment volume",
                          "your Rails first stack")
  personalization 0.0 -> generic ("love what you're doing", "saw your website")
  relevance 1.0 -> reason to reach out follows from what the company actually does
  relevance 0.0 -> could be pasted onto any company
  tone 1.0 -> tight, human, one ask     tone 0.0 -> rambling, pushy or spammy

Give a one line reason per score. When unsure, score lower."""


class JudgeReasons(BaseModel):
    relevance: str
    personalization: str
    tone: str


class JudgeScores(BaseModel):
    relevance: float
    personalization: float
    tone: float
    reasons: JudgeReasons


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


async def judge_email(subject: str, body: str, evidence: list[str], client=None) -> dict:
    """Score one email with the LLM as judge. Pinned model + temp 0 + anchored
    rubric so it's as stable as we can make it. Whether the numbers can still be
    trusted is the calibration gate's job (test_calibration) not this function's."""
    client = client or anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    evidence_text = "\n".join(evidence) if evidence else "(none)"
    content = f"EVIDENCE AVAILABLE:\n{evidence_text}\n\nEMAIL:\nSubject: {subject}\n{body}"

    parsed = await client.messages.parse(
        model=settings.judge_model,
        max_tokens=512,
        temperature=0.0,
        system=JUDGE_PROMPT,
        messages=[{"role": "user", "content": content}],
        output_format=JudgeScores,
    )
    s = parsed.parsed_output
    return {
        "relevance": _clamp(s.relevance),
        "personalization": _clamp(s.personalization),
        "tone": _clamp(s.tone),
        "reasons": s.reasons.model_dump(),
        "judge_model": settings.judge_model,
        "judge_version": JUDGE_VERSION,
    }
