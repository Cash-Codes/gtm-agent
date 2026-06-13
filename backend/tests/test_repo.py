from app.store import repo
from app.store.models import RunStatus


async def test_run_lifecycle_and_upsert(session):
    run = await repo.create_run(session, "stripe.com", "claude-sonnet-4-6", "v1")
    assert run.status == RunStatus.running
    assert run.id

    c1 = await repo.upsert_company(session, "stripe.com", name="Stripe")
    c2 = await repo.upsert_company(session, "stripe.com", name="Stripe Inc")
    assert c1.id == c2.id  # upsert, not insert
    assert c2.name == "Stripe Inc"  # fields updated

    email = await repo.save_email(
        session, run.id, c2.id, "Hi", "Body", grounded=True, notes={"score": 1.0}
    )
    assert email.run_id == run.id

    await repo.finalize_run(
        session, run, status=RunStatus.success, latency_ms=1200, token_usage={"input": 10}
    )
    assert run.status == RunStatus.success
    assert run.finished_at is not None
