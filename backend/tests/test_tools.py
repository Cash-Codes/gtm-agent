import os

import httpx
import pytest

from app.agent import tools


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_enrich_company_parses_hunter(monkeypatch):
    def handler(req):
        return httpx.Response(
            200,
            json={
                "data": {
                    "organization": "Stripe",
                    "industry": "Fintech",
                    "country": "US",
                    "headcount": "1000+",
                    "pattern": "{first}@stripe.com",
                    "emails": [
                        {
                            "value": "cash@stripe.com",
                            "first_name": "Cash",
                            "last_name": "Steve",
                            "position": "Product Eng",
                        }
                    ],
                }
            },
        )

    monkeypatch.setattr(tools, "_make_client", lambda: _client(handler))
    out = await tools.enrich_company("stripe.com")
    assert out["organization"] == "Stripe"
    assert out["industry"] == "Fintech"
    assert out["contacts"][0]["email"] == "cash@stripe.com"


async def test_search_web_parses_exa(monkeypatch):
    def handler(req):
        return httpx.Response(
            200,
            json={
                "results": [
                    {"title": "Stripe", "url": "https://stripe.com", "text": "Payments " * 5}
                ]
            },
        )

    monkeypatch.setattr(tools, "_make_client", lambda: _client(handler))
    out = await tools.search_web("stripe payments")
    assert out["results"][0]["url"] == "https://stripe.com"
    assert "Payments" in out["results"][0]["snippet"]


async def test_retry_then_fail_on_timeout(monkeypatch):
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        raise httpx.ReadTimeout("slow", request=req)

    monkeypatch.setattr(tools, "_make_client", lambda: _client(handler))
    with pytest.raises(tools.ToolError) as e:
        await tools.search_web("stripe")
    assert calls["n"] == 2  # original + one retry
    assert e.value.retryable is True


async def test_429_retries_then_raises_retryable(monkeypatch):
    def handler(req):
        return httpx.Response(429, headers={"Retry after": "0"}, json={})

    monkeypatch.setattr(tools, "_make_client", lambda: _client(handler))
    with pytest.raises(tools.ToolError) as e:
        await tools.search_web("x")
    assert e.value.retryable is True


async def test_4xx_not_retried(monkeypatch):
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(401, json={})

    monkeypatch.setattr(tools, "_make_client", lambda: _client(handler))
    with pytest.raises(tools.ToolError) as e:
        await tools.enrich_company("stripe.com")
    assert calls["n"] == 1  # client errors are not retried
    assert e.value.retryable is False


# --- live smoke ---
pytestmark_live = pytest.mark.skipif(
    os.getenv("RUN_LIVE_TESTS") != "1", reason="live API test"
)


@pytestmark_live
async def test_live_hunter_stripe():
    out = await tools.enrich_company("stripe.com")
    assert out["organization"]
