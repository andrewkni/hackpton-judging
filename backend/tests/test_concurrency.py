"""Use real commits and separate connections for simultaneous requests."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from database import engine, get_session
from main import app
from models import Base
from models.judge import Judge, JudgeLoginLimit
from models.live import LiveBatch, LiveVisit
from routers import live as live_routes
from test_live import add_tables, check_in, tables
from test_practice import browser


@pytest.fixture(autouse=True)
def isolate_requests(monkeypatch):
    # The usual test transaction hides uncommitted fixtures from other connections.
    for name in ("APP_ORIGIN",):
        monkeypatch.delenv(name, raising=False)
    schema = "race_" + uuid4().hex
    isolated = create_engine(engine.url, connect_args={"options": f"-csearch_path={schema} -clock_timeout=5000"})

    def sessions():
        with Session(isolated) as session:
            yield session

    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        Base.metadata.create_all(isolated)
        monkeypatch.setitem(app.dependency_overrides, get_session, sessions)
        yield isolated
    finally:
        isolated.dispose()
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


def race(*requests):
    barrier = Barrier(len(requests), timeout=10)

    def run(request):
        barrier.wait()
        return request()

    with ThreadPoolExecutor(len(requests)) as pool:
        return list(pool.map(run, requests))


@pytest.fixture
def live(rehearsal):
    r = rehearsal
    add_tables(r, 10)
    alice = r.judge(r.alice)
    _, second = check_in(r, "Second")
    assert r.issue(r.brad).is_success
    assert r.owner.post(r.base + "/live/start").is_success
    return r.base + "/live", alice, second


def test_concurrent_reservations_and_retries(live):
    base, alice, second = live
    requests = [lambda client=c: client.post(base + "/judge/batch") for c in (alice, second)]
    first, other = [response.json()["attempt"] for response in race(*requests)]
    assert sorted(tables(first) + tables(other)) == list(range(1, 11))
    assert [r.json()["attempt"] for r in race(*requests)] == [first, other]


def test_failure_after_flush_releases_every_reservation(live, isolate_requests, monkeypatch):
    base, alice, _ = live

    def fail(session, event, judge, batch):
        assert batch.id and batch.judge_id == judge.id
        raise RuntimeError("simulated failure after flush")

    with monkeypatch.context() as patch:
        patch.setattr(live_routes, "active_view", fail)
        with pytest.raises(RuntimeError, match="simulated failure"):
            alice.post(base + "/judge/batch")
    with Session(isolate_requests) as session:
        for model in (LiveBatch, LiveVisit):
            assert session.scalar(select(func.count()).select_from(model)) == 0
    assert len(tables(alice.post(base + "/judge/batch").json()["attempt"])) == 5


def test_two_devices_cannot_silently_submit_different_scores(live, rehearsal, isolate_requests):
    base, alice, _ = live
    proxy = base + "/judges/" + rehearsal.alice
    judge = base + "/judge"
    devices = [(alice, judge), (rehearsal.owner, proxy)]
    batches = race(*(lambda c=c, p=p: c.post(p + "/batch") for c, p in devices))
    batch, duplicate = [response.json()["attempt"] for response in batches]
    assert batch == duplicate
    path = "/batches/" + batch["id"] + "/submit"
    payload = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3], "notes": "phone"}
    other = payload | {"ranking": [3, 2, 1], "notes": "organizer"}
    responses = race(lambda: alice.post(judge + path, json=payload),
                     lambda: rehearsal.owner.post(proxy + path, json=other))
    assert sorted(r.status_code for r in responses) == [200, 409]
    winner = payload if responses[0].is_success else other
    retry = rehearsal.owner.post(proxy + path, json=winner).json()["attempt"]
    assert retry["batch_number"] == 1
    assert retry["ranking"] == winner["ranking"]
    for change in ({"notes": "different"}, {"ranking": [2, 1, 3]}, {"outcomes": ["evaluated"]*4 + ["absent"]}):
        assert alice.post(judge + path, json=winner | change).status_code == 409
    with Session(isolate_requests) as session:
        saved = session.scalars(select(LiveBatch)).one()
        assert saved.notes == winner["notes"] and saved.version == 1
        assert (saved.organizer_updated_by is not None) == (winner is other)
        assert all(not v.held for v in saved.visits)
        points = {v.position: 4 - v.rank for v in saved.visits if v.rank}
        assert points == dict(zip(winner["ranking"], (3, 2, 1), strict=True))
    rows = rehearsal.owner.get(base + "/dashboard").json()["teams"]
    assert sum(t["submitted"] for t in rows) == 5
    assert sum(t["points"] for t in rows) == 6
    assert sum(t["pending"] for t in rows) == 0


def test_pending_third_review_blocks_concurrent_assignments(rehearsal):
    r = rehearsal
    r.set_review_target(3)
    base = r.base + "/live"
    clients = [r.judge(r.alice)] + [check_in(r, f"Judge {i}")[1] for i in range(2, 6)]
    assert r.issue(r.brad).is_success
    assert r.owner.post(base + "/start").is_success
    sixth = next(t for t in r.owner.get(r.base + "/teams").json() if t["table_number"] == 6)
    assert r.owner.post(base + "/teams/" + sixth["id"] + "/pause", json={"paused": True}).is_success
    for i, client in enumerate(clients[:3]):
        batch = client.post(base + "/judge/batch").json()["attempt"]
        path = base + "/judge/batches/" + batch["id"]
        payload = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
        response = client.post(path + "/submit", json=payload) if i < 2 else client.patch(path, json=payload)
        assert response.is_success
    responses = race(*(lambda c=c: c.post(base + "/judge/batch") for c in clients[3:]))
    for response in responses:
        assert response.json()["attempt"] is None
        assert response.json()["status"] == "awaiting_submissions"
    active = [row for row in r.owner.get(base + "/dashboard").json()["teams"] if row["status"] == "active"]
    assert len(active) == 5
    assert all((team["submitted"], team["pending"]) == (2, 1) for team in active)
    assert sum(t["points"] for t in active) == 12


def test_concurrent_corrections_preserve_one_revision(live, rehearsal):
    base, alice, _ = live
    batch = alice.post(base + "/judge/batch").json()["attempt"]
    payload = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
    assert alice.post(base + "/judge/batches/" + batch["id"] + "/submit", json=payload).is_success
    path = base + "/batch-log/" + batch["id"]
    owner = rehearsal.owner
    responses = race(*(lambda note=note: owner.patch(path, json=payload | {"version": 1, "notes": note})
                       for note in ("one", "two")))
    assert sorted(response.status_code for response in responses) == [200, 409]
    result = owner.get(path).json()
    assert len(result["history"]) == 1
    assert result["history"][0]["after"]["notes"] == result["notes"]


def test_different_batches_can_save_together(live, monkeypatch):
    from routers import live as routes

    base, first, second = live
    path = base + "/judge/batches/"
    batches = [c.post(base + "/judge/batch").json()["attempt"] for c in (first, second)]
    both_flushed = Barrier(2, timeout=5)
    render = routes.active_view

    def synchronize(*args):
        # Both transactions must reach response construction before either commits.
        both_flushed.wait()
        return render(*args)

    monkeypatch.setattr(routes, "active_view", synchronize)
    payload = {"version": 0, "outcomes": ["evaluated"] + [None] * 4, "ranking": []}
    responses = race(*(lambda c=c, b=b: c.patch(path + b["id"], json=payload)
                       for c, b in zip((first, second), batches, strict=True)))
    assert all(response.is_success for response in responses)
    assert all(response.json()["attempt"]["version"] == 1 for response in responses)


def test_concurrent_draft_writes_check_version_under_batch_lock(live, rehearsal):
    base, alice, _ = live
    batch = alice.post(base + "/judge/batch").json()["attempt"]
    suffix = "/batches/" + batch["id"]
    payload = {"version": 0, "outcomes": [None] * 5, "ranking": []}
    proxy = base + "/judges/" + rehearsal.alice
    responses = race(
        lambda: alice.patch(base + "/judge" + suffix, json=payload | {"notes": "phone"}),
        lambda: rehearsal.owner.patch(proxy + suffix, json=payload | {"notes": "organizer"}),
    )
    assert sorted(response.status_code for response in responses) == [200, 409]
    winner = next(response.json()["attempt"] for response in responses if response.is_success)
    assert winner["version"] == 1
    assert winner["organizer_entered"] == (winner["notes"] == "organizer")
    assert alice.get(base + "/judge").json()["attempt"] == winner
    assert rehearsal.owner.get(proxy + "/portal").json()["attempt"] == winner


def test_same_ip_can_sign_in_different_judges_concurrently(rehearsal, isolate_requests):
    r = rehearsal
    second, _ = check_in(r, "Second")
    codes = [r.issue(judge).json()["code"] for judge in (r.alice, second)]
    locks = []
    both_locked = Barrier(2, timeout=5)

    def after_lock(conn, cursor, statement, *args):
        if "FROM judges" in statement and "FOR UPDATE" in statement:
            locks.append(conn)
            both_locked.wait()

    event.listen(isolate_requests, "after_cursor_execute", after_lock)
    try:
        responses = race(*(lambda c=code: r.redeem(browser(), c) for code in codes))
    finally:
        event.remove(isolate_requests, "after_cursor_execute", after_lock)
    assert all(response.is_success for response in responses)
    assert len(locks) == 2
    with Session(isolate_requests) as session:
        assert session.scalar(select(JudgeLoginLimit.count)) == 3  # Includes check_in.


def test_legacy_code_is_still_single_use_under_concurrency(rehearsal, isolate_requests):
    r = rehearsal
    code = r.issue(r.alice).json()["code"]
    with Session(isolate_requests) as session, session.begin():
        session.get(Judge, UUID(r.alice)).encrypted_code = None
    responses = race(lambda: r.redeem(browser(), code), lambda: r.redeem(browser(), code))
    assert sorted(response.status_code for response in responses) == [200, 401]


def test_concurrent_attempts_preserve_shared_ip_limit(rehearsal, monkeypatch):
    monkeypatch.setattr("routers.judge_access.MAX_ATTEMPTS", 2)
    r = rehearsal
    responses = race(*(lambda: r.redeem(browser(), "invalid") for _ in range(3)))
    assert sorted(response.status_code for response in responses) == [401, 401, 429]
