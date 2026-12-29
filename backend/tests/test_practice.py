from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import update

from database import get_session
from main import app
from models.judge import Judge
from models.organizer import Organizer
from models.team import Team
from models.venue import Event
from organizer_security import password_hash
from routers.judge_access import JUDGE_COOKIE


def browser():
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


@dataclass
class Rehearsal:
    owner: TestClient
    base: str
    event_code: str
    other: str
    other_code: str
    alice: str
    brad: str
    room: str

    @property
    def practice(self):
        return self.base + "/practice"

    def set_review_target(self, target):
        result = self.owner.patch(self.base + "/settings", json={
            "name": "Practice fixture", "max_batches_per_judge": 5, "target_reviews_per_team": target,
        })
        assert result.is_success, result.text

    def issue(self, judge_id):
        return self.owner.post(f"{self.base}/judges/{judge_id}/access-code")

    def redeem(self, client, code, event_code=None):
        return client.post("/api/judge-access/redeem", json={"event_id": event_code or self.event_code, "code": code})

    def judge(self, judge_id):
        issued = self.issue(judge_id)
        assert issued.is_success, issued.text
        client = browser()
        response = self.redeem(client, issued.json()["code"])
        assert response.is_success, response.text
        return client


@pytest.fixture
def rehearsal(monkeypatch):
    monkeypatch.setenv("JUDGE_CODE_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.add(Organizer(email="owner@example.com", password_hash=password_hash("rehearsal owner password"),
                                  is_owner=True))
    owner = browser()
    assert owner.post("/api/organizer-accounts/login", json={
        "identifier": "owner@example.com", "password": "rehearsal owner password",
    }).is_success

    def create(path, **data):
        response = owner.post(path, json=data)
        assert response.status_code == 201, response.text
        return response.json()

    event = create("/api/events", name="Practice fixture")
    base = "/api/events/" + event["id"]
    building = create(base + "/buildings", name="Main")["id"]
    empty = create(base + "/buildings", name="Empty")["id"]
    room = create(base + f"/buildings/{building}/rooms", name="101")["id"]
    assert owner.post(base + f"/rooms/{room}/tables", json=[1, 2, 3, 4, 5, 6]).is_success
    for table in range(1, 7):
        create(base + "/teams", room_id=room, project_name=f"Project {table}", table_number=table)
    alice = create(base + "/judges", name="Alice", building_id=building, checked_in=True)["id"]
    brad = create(base + "/judges", name="Brad", building_id=empty)["id"]
    other = create("/api/events", name="Other fixture")
    return Rehearsal(owner, base, event["join_code"], "/api/events/" + other["id"],
                     other["join_code"], alice, brad, room)


def test_private_code_can_be_reused_before_practice_opens(rehearsal):
    r = rehearsal
    guest = browser()
    assert guest.post(r.practice + "/attempt").status_code == 401
    assert guest.post(f"{r.base}/judges/{r.alice}/access-code").status_code == 401
    assert r.owner.post(f"{r.other}/judges/{r.alice}/access-code").status_code == 404
    issued = r.issue(r.alice)
    assert issued.is_success, issued.text
    code = issued.json()["code"]

    assert r.redeem(guest, code, r.other_code).status_code == 401
    response = r.redeem(guest, " " + code.lower().replace("-", " ") + " ")
    assert response.is_success, response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    assert JUDGE_COOKIE in guest.cookies
    assert guest.get(r.base + "/judges").status_code == 401
    assert guest.get(r.practice + "/organizer").status_code == 401
    assert guest.post(r.other + "/practice/attempt").status_code == 401
    status = guest.post(r.practice + "/attempt").json()
    assert status["judge_name"] == "Alice" and not status["open"] and status["attempt"] is None
    replacement_session = browser()
    assert r.redeem(replacement_session, code).is_success
    assert guest.post(r.practice + "/attempt").status_code == 401
    assert replacement_session.post(r.practice + "/attempt").is_success


def test_bulk_codes_require_check_in_and_preserve_existing_access(rehearsal):
    r = rehearsal
    guest = browser()
    path = r.base + "/judges/access-codes/generate"
    assert guest.post(path).status_code == 401
    other_judge = r.owner.post(r.other + "/judges", json={"name": "Casey"})
    assert other_judge.status_code == 201

    response = r.owner.post(path)
    assert response.is_success, response.text
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["event_id"] == r.event_code
    assert result["skipped"] == 0
    codes = {entry["judge_id"]: entry["code"] for entry in result["codes"]}
    assert codes.keys() == {r.alice, r.brad}
    assert codes[r.alice] != codes[r.brad]
    roster = r.owner.get(r.base + "/judges")
    assert roster.headers["cache-control"] == "no-store"
    assert {judge["id"]: judge["personal_code"] for judge in roster.json()} == codes
    assert guest.get(r.base + "/judges").status_code == 401
    assert r.owner.get(r.other + "/judges").json()[0]["personal_code"] is None
    with contextmanager(app.dependency_overrides[get_session])() as session:
        stored = session.get(Judge, UUID(r.brad))
        assert stored.encrypted_code is not None and stored.encrypted_code != codes[r.brad]

    blocked = r.redeem(guest, codes[r.brad])
    assert blocked.status_code == 403
    assert JUDGE_COOKIE not in guest.cookies
    assert guest.post(r.practice + "/attempt").status_code == 401
    assert r.redeem(browser(), codes[r.brad], r.other_code).status_code == 401

    alice = browser()
    assert r.redeem(alice, codes[r.alice]).is_success
    assert {row["id"]: row["personal_code"] for row in r.owner.get(r.base + "/judges").json()} == codes
    repeated = r.owner.post(path).json()
    assert repeated["codes"] == [] and repeated["skipped"] == 2
    assert alice.post(r.practice + "/attempt").is_success

    assert r.owner.patch(r.base + f"/judges/{r.brad}", json={"checked_in": True}).is_success
    assert r.redeem(guest, codes[r.brad]).is_success
    assert guest.post(r.practice + "/attempt").json()["judge_name"] == "Brad"
    assert r.redeem(browser(), codes[r.brad]).is_success


def test_replacement_checkout_expiry_and_signout(rehearsal):
    r = rehearsal
    first = r.judge(r.alice)
    old_code = r.issue(r.alice).json()["code"]
    code = r.issue(r.alice).json()["code"]
    assert r.redeem(browser(), old_code).status_code == 401
    assert first.post(r.practice + "/attempt").status_code == 401
    second = browser()
    assert r.redeem(second, code).is_success
    assert second.post("/api/judge-access/sign-out", json={}).is_success
    assert second.post(r.practice + "/attempt").status_code == 401
    assert r.redeem(second, code).is_success

    assert r.owner.patch(f"{r.base}/judges/{r.alice}", json={"checked_in": False}).is_success
    assert second.post(r.practice + "/attempt").status_code == 401
    assert r.redeem(second, code).status_code == 403
    assert r.owner.patch(f"{r.base}/judges/{r.alice}", json={"checked_in": True}).is_success
    assert r.redeem(second, code).is_success

    expired = r.issue(r.alice).json()["code"]
    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.execute(update(Judge).where(Judge.id == UUID(r.alice))
                            .values(encrypted_code=None,
                                    code_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
    assert r.redeem(browser(), expired).status_code == 401


def test_readiness_requires_buildings_and_usable_codes(rehearsal):
    r = rehearsal
    path = r.base + "/readiness"
    judge = r.judge(r.alice)
    assert judge.get(path).status_code == 401
    assert browser().get(path).status_code == 401
    initial = r.owner.get(path).json()
    assert {issue["code"] for issue in initial["blockers"]} == {"assigned_without_codes"}
    assert initial["assigned_judges"] == 2
    assert initial["judges_with_usable_codes"] == 1
    assert initial["checked_in_judges"] == initial["staffed_judges"] == 1

    assert r.issue(r.brad).is_success
    checked_in = r.owner.post(r.base + "/judges", json={"name": "Casey", "checked_in": True})
    assert checked_in.status_code == 201
    casey_id = checked_in.json()["id"]
    assert {issue["code"] for issue in r.owner.get(path).json()["blockers"]} == {"checked_in_without_buildings"}
    building = next(row["id"] for row in initial["buildings"] if row["name"] == "Main")
    assert r.owner.patch(r.base + f"/judges/{casey_id}", json={"building_id": building}).is_success
    assert r.issue(casey_id).is_success

    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.execute(update(Judge).where(Judge.id == UUID(r.alice)).values(encrypted_code="unreadable"))
    assert judge.post(r.practice + "/attempt").is_success
    assert {issue["code"] for issue in r.owner.get(path).json()["blockers"]} == {"assigned_without_codes"}
    assert r.issue(r.alice).is_success
    ready = r.owner.get(path).json()
    assert ready["ready"] and ready["blockers"] == []
    assert ready["judges_with_usable_codes"] == 3
    assert ready["staffed_judges"] == 2
    assert {issue["code"] for issue in ready["warnings"]} == {"building_few_judges", "building_partial_batch"}
    assert "encrypted_code" not in ready and "code_digest" not in ready


def test_readiness_counts_active_teams_and_keeps_events_unchanged(rehearsal):
    r = rehearsal
    path = r.base + "/readiness"
    assert r.issue(r.alice).is_success and r.issue(r.brad).is_success
    empty = r.owner.get(r.other + "/readiness").json()
    assert {issue["code"] for issue in empty["blockers"]} == {
        "no_tables", "no_active_teams", "no_checked_in_judges",
    }
    teams = r.owner.get(r.base + "/teams").json()
    event_id = UUID(r.base.rsplit("/", 1)[-1])
    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.execute(update(Team).where(Team.id == UUID(teams[0]["id"])).values(status="paused"))
            session.execute(update(Team).where(Team.id == UUID(teams[1]["id"])).values(table_number=None))
            session.execute(update(Event).where(Event.id == event_id).values(max_batches_per_judge=2))
    assert r.owner.post(r.practice + "/organizer", json={"open": True}).is_success
    snapshot = r.owner.get(r.base + "/teams").json()
    response = r.owner.get(path)
    assert response.headers["cache-control"] == "no-store"
    report = response.json()
    assert report["mapped_tables"] == 6
    assert report["active_teams"] == 5 and report["placed_teams"] == 4
    assert {issue["code"] for issue in report["blockers"]} == {
        "building_short_batch", "teams_without_tables", "practice_open",
    }
    assert {issue["code"] for issue in report["warnings"]} == {"building_few_judges", "building_low_capacity"}
    assert r.owner.get(path).json() == report
    assert r.owner.get(r.base + "/teams").json() == snapshot
    assert report["event_status"] == "setup"

    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.execute(update(Team).where(Team.id == UUID(teams[1]["id"])).values(table_number=2))
            session.execute(update(Judge).where(Judge.id == UUID(r.alice)).values(checked_in=False))
            hidden = Event(name="Outside owner membership")
            session.add(hidden)
            session.flush()
            hidden_id = hidden.id
    assert r.owner.get(f"/api/events/{hidden_id}/readiness").status_code == 403
    assert r.owner.post(r.practice + "/organizer", json={"open": False}).is_success
    unstaffed = r.owner.get(path).json()
    assert {issue["code"] for issue in unstaffed["blockers"]} == {"no_checked_in_judges", "building_unstaffed"}
    assert unstaffed["active_teams"] == unstaffed["placed_teams"] == 5
    assert r.owner.patch(r.base + f"/judges/{r.alice}", json={"checked_in": True}).is_success
    assert r.owner.get(path).json()["ready"]

    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.execute(update(Event).where(Event.id == event_id).values(status="closed"))
    closed = r.owner.get(path).json()
    assert closed["event_status"] == "closed" and not closed["ready"]
    assert closed["blockers"] == closed["warnings"] == []


def test_practice_completion_survives_reload_without_scores(rehearsal):
    r = rehearsal
    judge = r.judge(r.alice)
    assert r.owner.post(r.practice + "/organizer", json={"open": True}).is_success
    initial = judge.post(r.practice + "/attempt").json()["attempt"]
    result = judge.post(r.practice + "/complete").json()
    assert result["attempt"]["submitted_at"]
    assert result["attempt"] == initial | {"submitted_at": result["attempt"]["submitted_at"]}
    assert judge.post(r.practice + "/complete").json() == result
    assert judge.post(r.practice + "/attempt").json() == result
    rows = r.owner.get(r.practice + "/organizer").json()["judges"]
    assert next(row for row in rows if row["id"] == r.alice)["progress"] == "submitted"


def test_practice_snapshot_resume_and_scoring_isolation(rehearsal):
    r = rehearsal
    live = r.owner.get(r.base + "/teams").json()
    alice = r.judge(r.alice)
    assert r.owner.post(r.practice + "/organizer", json={"open": True}).is_success
    initial = alice.post(r.practice + "/attempt").json()["attempt"]
    assert [p["table"] for p in initial["projects"]] == [1, 2, 3, 4, 5]
    assert all(not p["sample"] for p in initial["projects"])
    payload = {"outcomes": ["evaluated", "absent", "evaluated", "absent", "evaluated"],
               "ranking": [3, 1, 5], "version": initial["version"]}
    draft = alice.patch(r.practice + "/attempt", json=payload)
    assert draft.is_success, draft.text
    saved = draft.json()["attempt"]
    assert alice.post(r.practice + "/attempt").json()["attempt"] == saved
    assert alice.patch(r.practice + "/attempt", json=payload).status_code == 409
    payload["version"] = saved["version"]
    assert alice.post(r.practice + "/submit", json={**payload, "ranking": [2]}).status_code == 422

    assert r.owner.patch(r.base + "/judges/" + r.brad, json={"checked_in": True}).is_success
    assert r.owner.post(r.practice + "/organizer", json={"open": False}).is_success
    assert alice.post(r.practice + "/submit", json=payload).status_code == 409
    assert alice.post(r.practice + "/attempt").json()["attempt"] == saved
    assert r.owner.post(r.practice + "/organizer", json={"open": True}).is_success

    brad = r.judge(r.brad)
    samples = brad.post(r.practice + "/attempt").json()["attempt"]
    assert all(project["sample"] for project in samples["projects"])
    assert samples["ranking"] == []
    absent = brad.post(r.practice + "/submit", json={"outcomes": ["absent"] * 5, "ranking": [], "version": 0})
    assert absent.is_success, absent.text

    first = alice.post(r.practice + "/submit", json=payload)
    assert first.is_success, first.text
    assert alice.post(r.practice + "/submit", json=payload).json() == first.json()
    progress = r.owner.get(r.practice + "/organizer").json()["judges"]
    assert all(v["progress"] == "submitted" for v in progress)
    assert r.owner.get(r.base + "/teams").json() == live
    assert r.owner.post(r.base + "/devpost/import", json={"projects": [{
        "url": "https://devpost.com/software/new-project", "title": "New project",
        "track": "Arts", "sponsors": [],
    }]}).is_success
    assert alice.post(r.practice + "/attempt").json()["attempt"] == first.json()["attempt"]


def test_short_batch_and_live_status(rehearsal):
    r = rehearsal
    for team in r.owner.get(r.base + "/teams").json()[2:]:
        assert r.owner.delete(r.base + "/teams/" + team["id"]).is_success
    assert r.owner.post(r.practice + "/organizer", json={"open": True}).is_success
    client = r.judge(r.alice)
    batch = client.post(r.practice + "/attempt").json()["attempt"]
    assert [item["sample"] for item in batch["projects"]] == [False, False, True, True, True]
    factory = app.dependency_overrides[get_session]
    with contextmanager(factory)() as session:
        session.execute(update(Event).where(Event.id == UUID(r.base.split("/")[-1])).values(status="live"))
        session.commit()
    assert not client.post(r.practice + "/attempt").json()["open"]
    assert r.owner.post(r.practice + "/organizer", json={"open": True}).status_code == 409
