"""Wiring test for the judge - fake client, no model call. Confirms we attach
the judge model + version to every score (so numbers stay traceable) and clamp
into range. The judge's actual quality is covered by the calibration gate."""

from eval.judge import JUDGE_VERSION, JudgeScores, judge_email


class FakeParsed:
    def __init__(self, scores):
        self.parsed_output = scores
        self.usage = None


class FakeMessages:
    async def parse(self, **kw):
        return FakeParsed(
            JudgeScores(
                relevance=1.2,  # deliberately out of range to check clamping
                personalization=0.8,
                tone=0.7,
                reasons={"relevance": "on topic", "personalization": "named the co", "tone": "fine"},
            )
        )


class FakeClient:
    def __init__(self):
        self.messages = FakeMessages()


async def test_judge_wiring_clamps_and_tags():
    out = await judge_email("Subj", "Body", ["some evidence"], client=FakeClient())
    assert out["relevance"] == 1.0  # clamped from 1.2
    assert out["personalization"] == 0.8
    assert out["judge_version"] == JUDGE_VERSION
    assert out["judge_model"]
    assert set(out["reasons"]) == {"relevance", "personalization", "tone"}
