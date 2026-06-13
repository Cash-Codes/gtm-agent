import asyncio

import httpx

from app.config import settings


class ToolError(Exception):
    """A tool call failed - `retryable` tells the agent whether a different
    phrasing/later attempt might succeed (timeout/429/ 5xx) vs a hard
    failure (4xx, bad key) that won't"""

    def __init__(self, message: str, *, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


def _make_client() -> httpx.AsyncClient:
    # Patched in tests to inject a MockTransport.
    return httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=3.0))


async def _request_with_backoff(method: str, url: str, *, max_retries: int = 1, **kw) -> httpx.Response:
    """Single retry with bounded backoff
    429 respects retry After (capped)
    5xx/timeout retry once 
    4xx (except 429) fail loud and not retried"""
    attempt = 0
    while True:
        try:
            async with _make_client() as client:
                resp = await client.request(method, url, **kw)
            if resp.status_code == 429:
                if attempt < max_retries:
                    retry_after = float(resp.headers.get("Retry-After", "2"))
                    await asyncio.sleep(min(retry_after, 5))
                    attempt += 1
                    continue
                raise ToolError("rate limited (429)", retryable=True)
            if resp.status_code >= 500:
                if attempt < max_retries:
                    await asyncio.sleep(2**attempt)
                    attempt += 1
                    continue
                raise ToolError(f"server error {resp.status_code}", retryable=True)
            if resp.status_code >= 400:
                raise ToolError(f"client error {resp.status_code}", retryable=False)
            return resp
        except (httpx.TimeoutException, httpx.TransportError):
            if attempt < max_retries:
                await asyncio.sleep(2**attempt)
                attempt += 1
                continue
            raise ToolError("network error / timeout", retryable=True)


async def search_web(query: str) -> dict:
    """Exa web search, descriptive company context"""
    resp = await _request_with_backoff(
        "POST",
        "https://api.exa.ai/search",
        headers={"x-api-key": settings.exa_api_key},
        json={
            "query": query,
            "numResults": 5,
            "contents": {"text": {"maxCharacters": 600}},
        },
    )
    data = resp.json()
    results = [
        {
            "title": r.get("title"),
            "url": r.get("url"),
            "snippet": (r.get("text") or "")[:600],
        }
        for r in data.get("results", [])
    ]
    return {"results": results}


async def enrich_company(domain: str) -> dict:
    """Hunter.io domain search — firmographics & contact."""
    resp = await _request_with_backoff(
        "GET",
        "https://api.hunter.io/v2/domain-search",
        params={"domain": domain, "api_key": settings.hunter_api_key, "limit": 5},
    )
    d = resp.json().get("data", {})
    return {
        "organization": d.get("organization"),
        "industry": d.get("industry"),
        "location": d.get("country"),
        "size": d.get("headcount"),
        "email_pattern": d.get("pattern"),
        "contacts": [
            {
                "email": e.get("value"),
                "first": e.get("first_name"),
                "last": e.get("last_name"),
                "position": e.get("position"),
            }
            for e in d.get("emails", [])
        ],
        "_raw": d,
    }
