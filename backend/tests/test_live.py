from contextlib import contextmanager
from uuid import UUID

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from database import get_session
from main import app
from models.live import LiveVisit
from models.team import Team
from models.venue import Event
from test_practice import browser


def tables(batch):
    return [project["table"] for project in batch["projects"]]


def test_live_late_arrivals_and_relocations(rehearsal):
    r = rehearsal
    owner, base = r.owner, r.base
    buildings = {b["name"]: b["id"] for b in owner.get(base + "/buildings").json()}
    destination = owner.post(base + f"/buildings/{buildings['Empty']}/rooms", json={"name": "202"}).json()["id"]
    teams = owner.get(base + "/teams").json()
    first = teams[0]["id"]
    assert owner.delete(base + "/teams/" + first).is_success
    with contextmanager(app.dependency_overrides[get_session])() as session, session.begin():
        session.execute(update(Team).where(Team.id == UUID(teams[1]["id"])).values(main_track="Health"))
    assert r.issue(r.alice).is_success and r.issue(r.brad).is_success
    assert owner.post(base + "/live/start").is_success
    project = {"project_name": "Late project", "room_id": r.room, "table_number": 1}
    assert owner.post(base + "/teams", json=project).status_code == 422
    project["main_track"] = "Health"
    late = owner.post(base + "/teams", json=project).json()["id"]
    assert owner.post(base + "/teams", json=project).status_code == 409
    judges = base + "/judges"
    judge = owner.post(judges, json={"name": "Late judge"}).json()["id"]
    path = judges + "/" + judge
    assert owner.patch(path, json={"checked_in": True}).status_code == 409
    assert owner.patch(path, json={"building_id": buildings["Main"]}).is_success
    assert owner.patch(path, json={"checked_in": True}).status_code == 409
    code = r.issue(judge).json()["code"]
    assert owner.patch(path, json={"checked_in": True}).is_success
    client = browser()
    assert r.redeem(client, code).is_success
    # Keep exactly five eligible teams so the late project is guaranteed a visit.
    assert owner.post(base + "/live/teams/" + teams[5]["id"] + "/pause", json={"paused": True}).is_success
    batch = client.post(base + "/live/judge/batch").json()["attempt"]
    assert batch["projects"][0]["name"] == "Late project"
    batch_path = base + "/live/judge/batches/" + batch["id"]
    draft = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
    assert client.patch(batch_path, json=draft).is_success
    move = {"source_room": r.room, "destination_room": destination, "tables": [1, 6]}
    swap = {late: {"previous": 1, "number": 6}, teams[5]["id"]: {"previous": 6, "number": 1}}
    change = {"building_id": buildings["Empty"]}
    assert owner.patch(path, json=change).status_code == 409
    assert owner.patch(path, json={"checked_in": False}).status_code == 409
    assert owner.post(base + "/tables/move", json=move).status_code == 409
    assert owner.post(base + "/teams/table-assignments", json=swap).status_code == 409
    assert client.post(batch_path + "/submit", json=draft | {"version": 1}).is_success
    assert owner.patch(path, json=change).is_success
    assert owner.post(base + "/teams/table-assignments", json=swap).is_success
    assert owner.post(base + "/tables/move", json=move).is_success
    dashboard = owner.get(base + "/live/dashboard").json()
    row = next(t for t in dashboard["teams"] if t["id"] == late)
    assert (row["table"], row["building"], row["main_track"], row["points"], row["submitted"]) == (6, "Empty", "Health", 3, 1)
    assert next(j for j in dashboard["judges"] if j["id"] == judge)["completed_batches"] == 1
    assert client.get(base + "/live/judge").is_success
    assert owner.delete(path).status_code == 409
    assert owner.delete(base + "/teams/" + late).status_code == 409
    assert owner.delete(base + "/teams/table-assignments").status_code == 409
    assert owner.post(judges + "/check-in-all").status_code == 409
    assert owner.post(judges + "/assign-buildings").status_code == 409


def add_tables(r, count):
    assert r.owner.post(r.base + f"/rooms/{r.room}/tables", json=list(range(1, count + 1))).is_success
    for number in range(7, count + 1):
        response = r.owner.post(r.base + "/teams", json={
            "room_id": r.room, "project_name": f"Project {number}", "table_number": number,
        })
        assert response.status_code == 201, response.text


def check_in(r, name):
    building = next(row for row in r.owner.get(r.base + "/buildings").json() if row["name"] == "Main")
    response = r.owner.post(r.base + "/judges", json={
        "name": name, "checked_in": True, "building_id": building["id"],
    })
    assert response.status_code == 201, response.text
    judge_id = response.json()["id"]
    return judge_id, r.judge(judge_id)


def test_live_orders_batches_and_abandon_pauses_and_releases(rehearsal):
    r = rehearsal
    live = r.base + "/live"
    assert r.owner.post(live + "/start").status_code == 409
    assert r.issue(r.brad).is_success
    add_tables(r, 12)
    alice = r.judge(r.alice)
    second_id, second = check_in(r, "Second judge")
    _, third = check_in(r, "Third judge")
    assert alice.get(live + "/dashboard").status_code == 401
    assert alice.post(live + "/judge/batch").json()["status"] == "setup"
    assert r.owner.post(live + "/start").is_success
    assert r.owner.post(live + "/start").is_success

    team_rows = r.owner.get(r.base + "/teams").json()
    team_ids = {team["table_number"]: team["id"] for team in team_rows}
    assert r.owner.post(live + f"/teams/{team_ids[2]}/pause", json={"paused": True}).is_success
    first = alice.post(live + "/judge/batch").json()["attempt"]
    # Several consecutive five-table groups tie for the shortest walk.
    first_tables = tables(first)
    assert first_tables == list(range(first_tables[0], first_tables[0] + 5)) and first_tables[0] >= 3
    assert alice.post(live + "/judge/batch").json()["attempt"]["id"] == first["id"]
    other = second.post(live + "/judge/batch").json()["attempt"]
    remaining = set(team_ids) - {2} - set(first_tables)
    assert len(set(tables(other))) == 5 and set(tables(other)) <= remaining
    assert third.post(live + "/judge/batch").json()["status"] == "waiting"

    first_path = live + "/judge/batches/" + first["id"]
    assert second.patch(first_path, json={"version": 0, "outcomes": [None] * 5, "ranking": []}).status_code == 404
    evaluated, absent = first_tables[:2]
    assert r.owner.post(live + f"/teams/{team_ids[absent]}/pause", json={"paused": True}).is_success
    assert tables(alice.get(live + "/judge").json()["attempt"]) == tables(first)
    draft = {
        "version": 0, "outcomes": ["evaluated", "absent", None, None, None], "ranking": [],
        "notes": "Table 3 was busy when I stopped.",
    }
    assert alice.patch(first_path, json=draft).is_success
    assert alice.patch(first_path, json=draft).status_code == 409
    dashboard = r.owner.get(live + "/dashboard").json()
    assert dashboard["event_status"] == "live"
    assert next(j for j in dashboard["judges"] if j["id"] == r.alice)["batch"]["resolved"] == 2
    assert next(t for t in dashboard["teams"] if t["table"] == evaluated)["pending"] == 1
    assert next(t for t in dashboard["teams"] if t["table"] == absent)["availability"] == "paused"

    abandon = live + f"/judges/{r.alice}/abandon"
    assert r.owner.post(abandon, json={"batch_id": other["id"]}).status_code == 404
    assert r.owner.post(abandon, json={"batch_id": first["id"]}).is_success
    assert alice.patch(first_path, json=draft | {"version": 1}).status_code == 409
    logged = next(row for row in r.owner.get(live + "/batch-log").json() if row["id"] == first["id"])
    assert logged["state"] == "abandoned" and logged["notes"] == draft["notes"]
    stopped = alice.post(live + "/judge/batch").json()
    assert stopped["paused"] and stopped["attempt"] is None and stopped["last_batch_state"] == "abandoned"
    after = r.owner.get(live + "/dashboard").json()
    assert all(team["pending"] == team["points"] == 0 for team in after["teams"])
    new = third.post(live + "/judge/batch").json()["attempt"]
    assert tables(new) == sorted(set(team_ids) - {2, absent} - set(tables(other)))
    assert r.owner.post(live + f"/judges/{r.alice}/pause", json={"paused": False}).is_success
    assert r.owner.post(abandon, json={"batch_id": first["id"]}).is_success
    assert not alice.get(live + "/judge").json()["paused"]
    assert second.get(live + "/judge").json()["attempt"]["id"] == other["id"]
    assert r.owner.post(r.other + f"/live/judges/{second_id}/pause", json={"paused": True}).status_code == 404


def test_live_target_changes_only_affect_new_assignments(rehearsal):
    r = rehearsal
    live = r.base + "/live"
    first = r.judge(r.alice)
    _, second = check_in(r, "Second")
    _, third = check_in(r, "Third")
    assert r.issue(r.brad).is_success
    assert r.owner.post(live + "/start").is_success
    r.set_review_target(2)

    for judge in (first, second):
        batch = judge.post(live + "/judge/batch").json()["attempt"]
        assert len(batch["projects"]) == 5
        if judge is second:
            r.set_review_target(1)
            assert judge.post(live + "/judge/batch").json()["attempt"]["id"] == batch["id"]
        path = live + "/judge/batches/" + batch["id"]
        draft = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
        assert judge.patch(path, json=draft).is_success
        assert judge.post(path + "/submit", json=draft | {"version": 1}).is_success

    teams = r.owner.get(live + "/dashboard").json()["teams"]
    assert sum(team["submitted"] for team in teams) == 10
    assert third.post(live + "/judge/batch").json()["attempt"] is None
    r.set_review_target(4)
    assert len(third.post(live + "/judge/batch").json()["attempt"]["projects"]) == 5


def test_live_submission_scores_once_and_caps_three_reviews(rehearsal):
    r = rehearsal
    r.set_review_target(3)
    live = r.base + "/live"
    assert r.issue(r.brad).is_success
    alice = r.judge(r.alice)
    judge2_id, second = check_in(r, "Second")
    _, third = check_in(r, "Third")
    _, fourth = check_in(r, "Fourth")
    assert r.owner.post(live + "/start").is_success

    # Force all three reviewers to visit the same five teams for the cap check.
    sixth = next(t for t in r.owner.get(r.base + "/teams").json() if t["table_number"] == 6)
    pause_sixth = live + "/teams/" + sixth["id"] + "/pause"
    assert r.owner.post(pause_sixth, json={"paused": True}).is_success
    clients = [alice, second, third]
    second_batch_id = None
    for index, judge in enumerate(clients):
        current = judge.post(live + "/judge/batch").json()["attempt"]
        assert tables(current) == [1, 2, 3, 4, 5]
        path = live + "/judge/batches/" + current["id"]
        draft = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
        progress = judge.patch(path, json=draft)
        assert progress.is_success, progress.text
        if index == 1:
            second_batch_id = current["id"]
            assert r.owner.post(live + f"/judges/{judge2_id}/pause", json={"paused": True}).is_success
            assert judge.post(live + "/judge/batch").json()["attempt"]["id"] == second_batch_id
        if index == 2:
            assert fourth.post(live + "/judge/batch").json()["attempt"] is None
            with contextmanager(app.dependency_overrides[get_session])() as session:
                batch_id = UUID(current["id"])
                with pytest.raises(IntegrityError), session.begin_nested():
                    session.execute(update(LiveVisit).where(LiveVisit.batch_id == batch_id)
                                    .values(review_slot=4))
        swapped = judge.patch(path, json=draft | {"version": 1, "ranking": [3, 1, 2]})
        assert swapped.is_success, swapped.text
        payload = draft | {"version": 2, "ranking": [3, 1, 2]}
        assert judge.post(path + "/submit", json=payload).is_success
        assert judge.post(path + "/submit", json=payload).is_success

    assert r.owner.post(live + f"/judges/{judge2_id}/abandon", json={"batch_id": second_batch_id}).status_code == 409
    assert second.post(live + "/judge/batch").json()["status"] == "paused"
    assert r.owner.post(pause_sixth, json={"paused": False}).is_success
    assert fourth.post(live + "/judge/batch").json()["status"] == "insufficient_teams"
    rows = r.owner.get(live + "/dashboard").json()["teams"]
    assert [team["submitted"] for team in rows] == [3, 3, 3, 3, 3, 0]
    assert [team["points"] for team in rows] == [6, 3, 9, 0, 0, 0]
    assert all(team["pending"] == 0 for team in rows)
    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.execute(update(Event).where(Event.id == UUID(r.base.rsplit("/", 1)[-1])).values(status="closed"))
    assert r.owner.post(live + f"/judges/{judge2_id}/pause", json={"paused": False}).status_code == 409
    assert fourth.post(live + "/judge/batch").json()["status"] == "closed"


def test_live_batch_notes_are_persisted_and_visit_outcomes_are_final(rehearsal):
    r = rehearsal
    live = r.base + "/live"
    assert r.issue(r.brad).is_success
    alice = r.judge(r.alice)
    assert r.owner.post(live + "/start").is_success
    batch = alice.post(live + "/judge/batch").json()["attempt"]
    path = live + "/judge/batches/" + batch["id"]
    assert batch["notes"] == ""
    draft = {
        "version": 0, "outcomes": ["evaluated", "absent", None, None, None], "ranking": [],
        "notes": "Waited for the sponsor judge at table 1.",
    }
    assert alice.patch(path, json=draft | {"notes": "x" * 2001}).status_code == 422
    assert alice.patch(path, json=draft | {"notes": "bad\0note"}).status_code == 422
    saved = alice.patch(path, json=draft)
    assert saved.is_success, saved.text
    assert alice.get(live + "/judge").json()["attempt"]["notes"] == draft["notes"]
    for outcomes in (["absent", "absent", None, None, None], ["evaluated", "evaluated", None, None, None]):
        assert alice.patch(path, json=draft | {"version": 1, "outcomes": outcomes}).status_code == 409

    log = r.owner.get(live + "/batch-log")
    assert log.headers["cache-control"] == "no-store"
    assert [(entry["state"], entry["notes"]) for entry in log.json()] == [("active", draft["notes"])]
    assert alice.get(live + "/batch-log").status_code == 401
    assert r.owner.get(r.other + "/live/batch-log").json() == []

    submitted = alice.post(path + "/submit", json={
        "version": 1, "outcomes": ["evaluated", "absent", "absent", "absent", "absent"], "ranking": [1],
    })
    assert submitted.is_success, submitted.text
    entry, = r.owner.get(live + "/batch-log").json()
    assert entry["id"] == batch["id"]
    assert entry["state"] == "submitted" and entry["notes"] == draft["notes"]


def test_waiting_judge_can_visit_evaluated_team_but_not_absent_team(rehearsal):
    r = rehearsal
    add_tables(r, 9)
    live = r.base + "/live"
    alice = r.judge(r.alice)
    _, second = check_in(r, "Second")
    assert r.issue(r.brad).is_success
    assert r.owner.post(live + "/start").is_success
    first = alice.post(live + "/judge/batch").json()["attempt"]
    absent, evaluated = tables(first)[:2]
    path = live + "/judge/batches/" + first["id"]
    assert second.post(live + "/judge/batch").json()["status"] == "waiting"
    draft = {"version": 0, "ranking": [], "outcomes": ["absent"] + [None] * 4}
    assert alice.patch(path, json=draft).is_success
    assert second.post(live + "/judge/batch").json()["attempt"] is None
    draft.update(version=1, outcomes=["absent", "evaluated"] + [None] * 3)
    assert alice.patch(path, json=draft).is_success
    other = second.post(live + "/judge/batch").json()["attempt"]
    assert set(tables(other)) & set(tables(first)) == {evaluated}

    def availability():
        teams = r.owner.get(live + "/dashboard").json()["teams"]
        return next(t["availability"] for t in teams if t["table"] == absent)

    assert availability() == "absent_held"
    draft.update(version=2, outcomes=["absent"] + ["evaluated"] * 4, ranking=[2, 3, 4])
    assert alice.post(path + "/submit", json=draft).is_success
    assert availability() == "available"


def test_limit_wins_when_last_submission_also_finishes_building(rehearsal):
    r = rehearsal
    r.set_review_target(3)
    live = r.base + "/live"
    clients = [r.judge(r.alice), check_in(r, "Second")[1], check_in(r, "Third")[1]]
    assert r.issue(r.brad).is_success
    with contextmanager(app.dependency_overrides[get_session])() as session, session.begin():
        event = UUID(r.base.split("/")[-1])
        session.execute(update(Event).where(Event.id == event).values(max_batches_per_judge=1))
        session.execute(update(Team).where(Team.event_id == event, Team.table_number == 6).values(status="paused"))
    assert not r.owner.get(r.base + "/readiness").json()["warnings"]
    assert r.owner.post(live + "/start").is_success
    for client in clients:
        batch = client.post(live + "/judge/batch").json()["attempt"]
        payload = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
        result = client.post(live + "/judge/batches/" + batch["id"] + "/submit", json=payload)
        assert result.json()["status"] == "workload_limit"
    assert all(c.get(live + "/judge").json()["status"] == "workload_limit" for c in clients)


def test_organizer_assignment_reused_by_judge(rehearsal):
    r = rehearsal
    alice = r.judge(r.alice)
    assert r.issue(r.brad).is_success
    base = r.base + "/live"
    assert r.owner.post(base + "/start").is_success
    assigned = r.owner.post(base + f"/judges/{r.alice}/batch").json()
    assert len(assigned["attempt"]["projects"]) == 5
    assert alice.post(base + "/judge/batch").json() == assigned


def test_active_poll_matches_assignment_without_event_history(rehearsal, monkeypatch):
    from routers import live

    r = rehearsal
    add_tables(r, 10)
    alice = r.judge(r.alice)
    assert r.issue(r.brad).is_success
    base = r.base + "/live"
    assert r.owner.post(base + "/start").is_success
    first = alice.post(base + "/judge/batch").json()["attempt"]
    assert alice.post(base + "/judge/batches/" + first["id"] + "/submit", json={
        "version": 0, "outcomes": ["evaluated"] * 5, "ranking": [3, 2, 1],
    }).is_success
    expected = alice.post(base + "/judge/batch").json()
    assert expected["attempt"]["batch_number"] == 2
    portal = base + "/judges/" + r.alice
    monkeypatch.setattr(live, "EventBatches", lambda *_: pytest.fail("Unexpected full reconstruction"))
    assert alice.get(base + "/judge").json() == expected
    assert r.owner.get(portal + "/portal").json() == expected
    assert r.owner.post(portal + "/pause", json={"paused": True}).is_success
    assert alice.get(base + "/judge").json() == expected | {"paused": True}
    suffix = "/batches/" + expected["attempt"]["id"]
    draft = {"version": 0, "outcomes": ["evaluated"] + [None] * 4, "ranking": [1], "notes": "demo"}
    saved = r.owner.patch(portal + suffix, json=draft).json()
    assert set(saved) == {"judge_name", "attempt", "status"}
    assert saved["attempt"]["organizer_entered"] and saved["attempt"]["batch_number"] == 2
    expected.update(attempt=saved["attempt"], paused=True)
    assert alice.get(base + "/judge").json() == expected
    assert r.owner.post(base + "/end").is_success
    assert alice.patch(base + "/judge" + suffix, json=draft | {"version": 1}).status_code == 409
    assert alice.get(base + "/judge").json() == expected | {"status": "closed"}


def test_scoped_availability_and_history_match_live_dashboard(rehearsal, monkeypatch):
    from routers import live

    r = rehearsal
    add_tables(r, 10)
    alice = r.judge(r.alice)
    second_id, second = check_in(r, "Second")
    assert r.issue(r.brad).is_success
    base = r.base + "/live"
    assert r.owner.post(base + "/start").is_success
    first = alice.post(base + "/judge/batch").json()["attempt"]
    assert alice.post(base + "/judge/batches/" + first["id"] + "/submit", json={
        "version": 0, "outcomes": ["evaluated"] * 4 + ["absent"], "ranking": [1, 2, 3],
    }).is_success
    second_batch = alice.post(base + "/judge/batch").json()["attempt"]
    assert not set(tables(first)).intersection(tables(second_batch))
    assert r.owner.post(base + f"/judges/{r.alice}/abandon",
                        json={"batch_id": second_batch["id"]}).is_success
    dashboard = r.owner.get(base + "/dashboard").json()
    expected = next(j["status"] for j in dashboard["judges"] if j["id"] == second_id)

    def check_history(candidates, size, history):
        assert len(candidates) == 10 and size == 5
        assert len(history) == 1 and set(history[0]) == set(tables(first))
        return tables(second_batch)

    monkeypatch.setattr(live, "measured_select", check_history)
    monkeypatch.setattr(live, "EventBatches", lambda *_: pytest.fail("Unexpected full reconstruction"))
    assert second.get(base + "/judge").json()["status"] == expected == "ready"
    assigned = second.post(base + "/judge/batch").json()["attempt"]
    assert tables(assigned) == tables(second_batch)
    path = base + "/judge/batches/" + assigned["id"] + "/submit"
    ballot = {"version": 0, "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3]}
    result = second.post(path, json=ballot).json()
    assert result["last_batch_state"] == "submitted" and result["status"] == "ready"
    assert second.post(path, json=ballot).json() == result
