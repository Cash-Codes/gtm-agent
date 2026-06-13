import httpx
from httpx import ASGITransport

from app.main import app
from app.schemas import RunResult
from app.store import repo
from app.store.db import get_session
from app.store.models import RunStatus


async def _client():
    return httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://t")


async def test_post_run_returns_result(monkeypatch):
    # mock pipeline so the endpoint test stays off the model + db
    async def fake_pipeline(domain, session, client=None):
        return RunResult(id="r1", domain=domain, status="success",
                         email={"subject": "Hi", "body": "B"}, grounded=True)

    monkeypatch.setattr("app.main.run_pipeline", fake_pipeline)

    async def _no_session():
        yield None

    app.dependency_overrides[get_session] = _no_session
    try:
        async with await _client() as ac:
            r = await ac.post("/runs", json={"domain": "stripe.com"})
    finally:
        app.dependency_overrides.clear()

    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["email"]["subject"] == "Hi"


async def test_get_run_roundtrip(session):
    # seed a real run & email, then read it back through the endpoint
    run = await repo.create_run(session, "stripe.com", "m", "v1")
    await repo.save_email(session, run.id, None, "Hi", "Body", grounded=True, notes={"score": 1.0})
    await repo.finalize_run(session, run, status=RunStatus.success, trace={"tool_calls": []})

    async def _yield():
        yield session

    app.dependency_overrides[get_session] = _yield
    try:
        async with await _client() as ac:
            r = await ac.get(f"/runs/{run.id}")
    finally:
        app.dependency_overrides.clear()

    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["email"]["subject"] == "Hi"
    assert body["grounded"] is True


async def test_list_runs_returns_metadata(session):
    # two runs in, list should come back newest first with metadata
    r1 = await repo.create_run(session, "stripe.com", "claude-sonnet-4-6", "v1")
    await repo.finalize_run(session, r1, status=RunStatus.success, latency_ms=900,
                            token_usage={"input": 100, "output": 50})
    r2 = await repo.create_run(session, "bad!!", "claude-sonnet-4-6", "v1")
    await repo.finalize_run(session, r2, status=RunStatus.failed, error="not a valid domain")

    async def _yield():
        yield session

    app.dependency_overrides[get_session] = _yield
    try:
        async with await _client() as ac:
            r = await ac.get("/runs")
    finally:
        app.dependency_overrides.clear()

    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 2
    domains = {row["domain"] for row in rows}
    assert {"stripe.com", "bad!!"} == domains
    stripe = next(row for row in rows if row["domain"] == "stripe.com")
    assert stripe["model_id"] == "claude-sonnet-4-6"
    assert stripe["latency_ms"] == 900
    assert stripe["token_usage"]["input"] == 100


async def test_get_missing_run_404(session):
    async def _yield():
        yield session

    app.dependency_overrides[get_session] = _yield
    try:
        async with await _client() as ac:
            r = await ac.get("/runs/does-not-exist")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 404
