from datetime import datetime

from pydantic import BaseModel, Field


class Claim(BaseModel):
    text: str = Field(description="factual claim made in the email body")
    evidence_ref: str = Field(
        description="quoted snippet from tool output that supports this claim"
    )


class DraftedEmail(BaseModel):
    subject: str
    body: str
    claims: list[Claim] = Field(default_factory=list)


class RunRequest(BaseModel):
    domain: str


class ToolCall(BaseModel):
    name: str
    args: dict
    ok: bool
    latency_ms: int
    error: str | None = None


class RunResult(BaseModel):
    id: str
    domain: str
    status: str
    company: dict | None = None
    email: DraftedEmail | None = None
    grounded: bool | None = None
    groundedness_notes: dict | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    eval_scores: dict | None = None
    error: str | None = None
    model_id: str | None = None
    prompt_version: str | None = None
    latency_ms: int | None = None
    token_usage: dict | None = None
    created_at: datetime | None = None


class RunSummary(BaseModel):
    """One row in the runs list."""

    id: str
    domain: str
    status: str
    model_id: str | None = None
    prompt_version: str | None = None
    latency_ms: int | None = None
    token_usage: dict | None = None
    error: str | None = None
    created_at: datetime | None = None
