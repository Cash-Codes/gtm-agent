import pytest
from fastapi import HTTPException

import app.ratelimit as rl
from app.config import settings


class FakeRequest:
    def __init__(self, ip):
        self.headers = {"x-forwarded-for": ip}
        self.client = None


@pytest.fixture(autouse=True)
def _clear_state():
    rl._ip_hits.clear()
    rl._global_hits.clear()
    yield
    rl._ip_hits.clear()
    rl._global_hits.clear()


async def test_blocks_after_limit_per_ip(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_min", 3)
    monkeypatch.setattr(settings, "global_limit_per_hour", 1000)
    req = FakeRequest("1.2.3.4")
    for _ in range(3):
        await rl.rate_limit(req)  # first 3 ok
    with pytest.raises(HTTPException) as e:
        await rl.rate_limit(req)  # 4th trips
    assert e.value.status_code == 429


async def test_separate_ips_independent(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_min", 1)
    monkeypatch.setattr(settings, "global_limit_per_hour", 1000)
    await rl.rate_limit(FakeRequest("1.1.1.1"))
    await rl.rate_limit(FakeRequest("2.2.2.2"))


async def test_disabled_when_zero(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_min", 0)
    req = FakeRequest("9.9.9.9")
    for _ in range(50):
        await rl.rate_limit(req)
