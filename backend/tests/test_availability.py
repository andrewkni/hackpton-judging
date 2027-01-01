from time import monotonic
from unittest.mock import Mock
from uuid import uuid4

import availability
from dashboard_cache import building_cache, dashboard_cache
from test_live import check_in


def test_buildings_share_only_event_invalidation():
    first, other = dashboard_cache(uuid4()), dashboard_cache(uuid4())
    building = uuid4()
    a = building_cache(first, building, 4)
    b = building_cache(first, uuid4(), 4)
    c = building_cache(other, building, 4)
    assert a.read(lambda: 1) == 1
    assert b.read(lambda: 2) == 2
    assert c.read(lambda: 3) == 3
    first.availability_invalidated = monotonic()
    assert a.read(lambda: 4) == 4
    assert b.read(lambda: 5) == 5
    assert c.read(lambda: 6) == 3

    def interrupted():
        first.availability_invalidated = monotonic()
        return 7

    first.availability_invalidated = monotonic()
    assert a.read(interrupted) == 7
    assert a.read(lambda: 8) == 8


def test_availability_expires_after_five_seconds(monkeypatch):
    clock = Mock(return_value=10)
    monkeypatch.setattr("dashboard_cache.monotonic", clock)
    cache = building_cache(dashboard_cache(uuid4()), uuid4(), 4)
    assert cache.read(lambda: 1) == 1
    clock.return_value = 14.9
    assert cache.read(lambda: 2) == 1
    clock.return_value = 15
    assert cache.read(lambda: 2) == 2


def test_poll_shares_build_but_not_history(rehearsal, monkeypatch):
    r = rehearsal
    r.set_review_target(4)
    alice = r.judge(r.alice)
    assert r.issue(r.brad).is_success
    _, second = check_in(r, "Second")
    live = r.base + "/live"
    path = live + "/judge"
    assert r.owner.post(live + "/start").is_success
    build = Mock(wraps=availability.build_availability)
    monkeypatch.setattr(availability, "build_availability", build)
    assert alice.get(path).json()["status"] == second.get(path).json()["status"] == "ready"
    assert build.call_count == 1
    batch = alice.post(path + "/batch").json()["attempt"]
    assert second.get(path).json()["status"] == "waiting"
    draft = {"version": 0, "notes": "Demo", "outcomes": [None] * 5, "ranking": []}
    assert alice.patch(path + "/batches/" + batch["id"], json=draft).is_success
    assert second.get(path).json()["status"] == "waiting"
    assert build.call_count == 2
    assert r.owner.post(live + f"/judges/{r.alice}/abandon", json={"batch_id": batch["id"]}).is_success
    assert second.get(path).json()["status"] == "ready"
    assert build.call_count == 3
    batch = second.post(path + "/batch").json()["attempt"]
    assert r.owner.post(live + f"/judges/{r.alice}/pause", json={"paused": False}).is_success
    assert alice.get(path).json()["status"] == "waiting"
    result = second.post(path + "/batches/" + batch["id"] + "/submit", json={
        "version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3],
    })
    assert result.json()["status"] == "insufficient_teams"
    assert build.call_count == 4  # Neither assignment nor submission reads the cache.
    assert alice.get(path).json()["status"] == "ready"
    assert second.get(path).json()["status"] == "insufficient_teams"
    assert build.call_count == 5


def test_poll_distinguishes_pending_complete_and_target_increase(rehearsal):
    r = rehearsal
    r.set_review_target(1)
    alice = r.judge(r.alice)
    assert r.issue(r.brad).is_success
    _, other = check_in(r, "Other")
    live = r.base + "/live"
    path = live + "/judge"
    assert r.owner.post(live + "/start").is_success
    team = r.owner.get(r.base + "/teams").json()[0]
    assert r.owner.post(live + f"/teams/{team['id']}/pause", json={"paused": True}).is_success
    batch = alice.post(path + "/batch").json()["attempt"]
    assert other.get(path).json()["status"] == "waiting"
    save = path + "/batches/" + batch["id"]
    progress = {"version": 0, "notes": "Demo", "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
    assert alice.patch(save, json=progress).is_success
    assert other.get(path).json()["status"] == "awaiting_submissions"
    assert alice.post(save + "/submit", json=progress | {"version": 1}).is_success
    assert other.get(path).json()["status"] == "building_complete"
    r.set_review_target(2)
    assert other.get(path).json()["status"] == "ready"
