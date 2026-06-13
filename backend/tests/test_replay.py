"""Replay re-drafts from frozen evidence with no live tool calls. Fake client,
so this just proves the draft step runs off stored evidence and returns an email."""

from app.agent.replay import draft_from_evidence
from app.schemas import DraftedEmail


class FakeParsed:
    def __init__(self, email):
        self.parsed_output = email


class FakeMessages:
    def __init__(self, email):
        self._email = email
        self.seen_messages = None

    async def parse(self, **kw):
        self.seen_messages = kw["messages"]
        return FakeParsed(self._email)


class FakeClient:
    def __init__(self, email):
        self.messages = FakeMessages(email)


async def test_replay_drafts_from_stored_evidence():
    draft = DraftedEmail(subject="Re: payments", body="You build payments.",
                         claims=[{"text": "payments", "evidence_ref": "payments infrastructure"}])
    client = FakeClient(draft)
    out = await draft_from_evidence("stripe.com", ["Stripe builds payments infrastructure"], client=client)

    assert out.subject == "Re: payments"
    # the frozen evidence must actually be in the prompt we sent
    joined = " ".join(m["content"] for m in client.messages.seen_messages)
    assert "payments infrastructure" in joined
