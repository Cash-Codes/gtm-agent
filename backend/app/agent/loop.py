import json
import time
from dataclasses import dataclass, field

import anthropic

from app.agent.prompts import DRAFT_INSTRUCTION, SYSTEM_PROMPT
from app.agent.tools import ToolError, enrich_company, search_web
from app.config import settings
from app.schemas import DraftedEmail, ToolCall

# safety cap, not a target - a normal run is enrich -> maybe search -> draft (2-3 calls)
# this just stops a confused model looping forever and burning tokens
MAX_ROUNDS = 4

TOOLS = [
    {
        "name": "search_web",
        "description": "Search the web for context about a company",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "enrich_company",
        "description": "firmographics and contacts for a domain via hunter.io",
        "input_schema": {
            "type": "object",
            "properties": {"domain": {"type": "string"}},
            "required": ["domain"],
        },
    },
]
# resolved by name at call time (by run_agent) so the lookup always sees the
# current function - matters for tests that swap a tool and avoids a stale
# import time reference
_ALLOWED_TOOLS = {"search_web", "enrich_company"}


@dataclass
class AgentResult:
    email: DraftedEmail | None
    company: dict | None
    evidence: list[str]
    tool_calls: list[ToolCall]
    token_usage: dict
    degraded: bool = False  # a tool failed and we carried on with less
    tool_failures: list[str] = field(default_factory=list)


def _evidence_from(name: str, out: dict) -> list[str]:
    # pull the human readable bits a claim might cite(per tool)
    if name == "search_web":
        return [r["snippet"] for r in out.get("results", []) if r.get("snippet")]
    parts = [str(out[k]) for k in ("organization", "industry", "location", "size") if out.get(k)]
    return [" ".join(parts)] if parts else []


async def run_agent(domain: str, client=None) -> AgentResult:
    client = client or anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    messages = [{"role": "user", "content": f"Research and draft an email for: {domain}"}]
    evidence: list[str] = []
    tool_calls: list[ToolCall] = []
    company: dict | None = None
    in_tok = out_tok = 0
    degraded = False
    failures: list[str] = []

    for _ in range(MAX_ROUNDS):
        resp = await client.messages.create(
            model=settings.anthropic_model,
            max_tokens=2048,
            temperature=0.2,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )
        in_tok += resp.usage.input_tokens
        out_tok += resp.usage.output_tokens

        # model's done researching - break out and do draft
        if resp.stop_reason != "tool_use":
            break

        # put the model's tool_use turn back into the history before we answer it
        # the tool_result we add next has to point at this turn's id or the API 400s
        messages.append({"role": "assistant", "content": resp.content})

        results = []
        for block in resp.content:
            if getattr(block, "type", None) != "tool_use":
                continue
            t0 = time.monotonic()
            if block.name not in _ALLOWED_TOOLS:
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": f"unknown tool {block.name}", "is_error": True})
                continue
            tool = globals()[block.name]
            try:
                out = await tool(**block.input)
                ms = int((time.monotonic() - t0) * 1000)
                tool_calls.append(ToolCall(name=block.name, args=block.input, ok=True, latency_ms=ms))
                evidence += _evidence_from(block.name, out)
                if block.name == "enrich_company":
                    company = out
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(out)[:4000]})
            except ToolError as e:
                ms = int((time.monotonic() - t0) * 1000)
                degraded = True
                failures.append(f"{block.name}: {e}")
                tool_calls.append(ToolCall(name=block.name, args=block.input, ok=False,
                                           latency_ms=ms, error=str(e)))
                # hand the failure back so the model degrades instead of stalling -
                # and tell it plainly not to fill the gap with invented facts
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": f"TOOL FAILED: {e}. Carry on with what you have, "
                                           "do not invent data to fill the gap.",
                                "is_error": True})
        messages.append({"role": "user", "content": results})

    # final pass: force the structured email so claims/evidence_ref come back typed
    messages.append({"role": "user", "content": DRAFT_INSTRUCTION})
    parsed = await client.messages.parse(
        model=settings.anthropic_model,
        max_tokens=1024,
        temperature=0.2,
        system=SYSTEM_PROMPT,
        tools=TOOLS,
        messages=messages,
        output_format=DraftedEmail,
    )
    usage = getattr(parsed, "usage", None)
    if usage:
        in_tok += usage.input_tokens
        out_tok += usage.output_tokens

    return AgentResult(
        email=parsed.parsed_output,
        company=company,
        evidence=evidence,
        tool_calls=tool_calls,
        token_usage={"input": in_tok, "output": out_tok},
        degraded=degraded,
        tool_failures=failures,
    )
