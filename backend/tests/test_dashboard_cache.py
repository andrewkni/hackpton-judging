from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import event

from dashboard_cache import DashboardCache, dashboard_cache
from database import engine
from routers import live


def test_expiration_isolation_and_retry(monkeypatch):
    clock = Mock(return_value=10)
    monkeypatch.setattr("dashboard_cache.monotonic", clock)
    first, other = dashboard_cache(uuid4()), dashboard_cache(uuid4())
    build = Mock(side_effect=["one", "two", RuntimeError, "three"])
    assert first.read(build) == "one"
    assert other.read(build) == "two"
    clock.return_value = 11.9
    assert first.read(build) == "one"
    clock.return_value = 12
    with pytest.raises(RuntimeError):
        first.read(build)
    assert first.read(build) == "three"


def test_overlapping_polls_share_build_and_writes_invalidate_inflight_data():
    cache = DashboardCache()
    started, release = Event(), Event()

    def build():
        started.set()
        assert release.wait(3)
        return "original"

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(cache.read, build)
        assert started.wait(3)
        second = pool.submit(cache.read, lambda: "duplicate")
        release.set()
        assert first.result() == second.result() == "original"

    def interrupted():
        cache.invalidated = monotonic()
        return "old"

    cache.invalidated = monotonic()
    assert cache.read(interrupted) == "old"
    assert cache.read(lambda: "new") == "new"


def test_dashboard_polls_authorize_refresh_and_invalidate(rehearsal, monkeypatch):
    r = rehearsal
    alice = r.judge(r.alice)
    assert r.issue(r.brad).is_success
    base = r.base + "/live"
    assert r.owner.post(base + "/start").is_success
    build = Mock(wraps=live.build_dashboard)
    monkeypatch.setattr(live, "build_dashboard", build)
    poll = base + "/dashboard?poll=true"
    first = r.owner.get(poll)
    assert first.headers["cache-control"] == "no-store"
    assert alice.get(poll).status_code == 401
    second = r.owner.get(poll).json()
    assert first.json()["judges"] == second["judges"]
    assert first.json()["server_time"] != second["server_time"]
    assert build.call_count == 1
    assert r.owner.get(base + "/dashboard").is_success
    assert build.call_count == 2
    batch = alice.post(base + "/judge/batch").json()["attempt"]
    assert any(j["batch"] for j in r.owner.get(poll).json()["judges"])
    assert build.call_count == 3
    assert r.owner.post(base + "/end").is_success
    assert r.owner.get(poll).json()["event_status"] == "closed"
    assert batch and build.call_count == 4


def test_active_judge_poll_uses_two_statements(rehearsal):
    r = rehearsal
    alice = r.judge(r.alice)
    assert r.issue(r.brad).is_success
    base = r.base + "/live"
    assert r.owner.post(base + "/start").is_success
    assigned = alice.post(base + "/judge/batch").json()
    assert assigned["attempt"]
    statements = []

    def record(conn, cursor, statement, *args):
        if statement.startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        assert alice.get(base + "/judge").json() == assigned
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert len(statements) == 2
