"""Exercises the loop's control flow with a fake Anthropic client - no network,
no keys. We're testing: does it call the tool the model asks for, collect the
evidence, feed a failed tool back as an error, and still produce a draft?"""

from app.agent.loop import run_agent
from app.schemas import DraftedEmail


class FakeBlock:
    def __init__(self, type, **kw):
        self.type = type
        self.__dict__.update(kw)


class FakeUsage:
    input_tokens = 10
    output_tokens = 5


class FakeResp:
    def __init__(self, content, stop_reason):
        self.content = content
        self.stop_reason = stop_reason
        self.usage = FakeUsage()


class FakeParsed:
    def __init__(self, email):
        self.parsed_output = email
        self.usage = FakeUsage()


class FakeMessages:
    """Round 1: ask to enrich. Round 2: end_turn. Then a structured draft."""

    def __init__(self, draft):
        self.calls = 0
        self._draft = draft

    async def create(self, **kw):
        self.calls += 1
        if self.calls == 1:
            return FakeResp(
                [FakeBlock("tool_use", id="t1", name="enrich_company",
                           input={"domain": "stripe.com"})],
                "tool_use",
            )
        return FakeResp([FakeBlock("text", text="done")], "end_turn")

    async def parse(self, **kw):
        return FakeParsed(self._draft)


class FakeClient:
    def __init__(self, draft):
        self.messages = FakeMessages(draft)


async def test_run_agent_calls_tool_and_drafts(monkeypatch):
    async def fake_enrich(domain):
        return {"organization": "Stripe", "industry": "Fintech",
                "location": "US", "size": "1000+", "_raw": {}, "contacts": []}

    monkeypatch.setattr("app.agent.loop.enrich_company", fake_enrich)
    draft = DraftedEmail(subject="Hi", body="Stripe is fintech.",
                         claims=[{"text": "fintech", "evidence_ref": "Fintech"}])
    result = await run_agent("stripe.com", client=FakeClient(draft))

    assert result.email.subject == "Hi"
    assert any(tc.name == "enrich_company" and tc.ok for tc in result.tool_calls)
    assert result.company["organization"] == "Stripe"
    assert any("Fintech" in e for e in result.evidence)
    assert not result.degraded


async def test_tool_failure_degrades_not_crashes(monkeypatch):
    from app.agent.tools import ToolError

    async def boom(domain):
        raise ToolError("rate limited", retryable=True)

    monkeypatch.setattr("app.agent.loop.enrich_company", boom)
    draft = DraftedEmail(subject="Hi", body="Hope you're well.", claims=[])
    result = await run_agent("stripe.com", client=FakeClient(draft))

    assert result.email is not None  # still drafted
    assert result.degraded is True
    assert result.tool_failures
    assert any(tc.name == "enrich_company" and not tc.ok for tc in result.tool_calls)
