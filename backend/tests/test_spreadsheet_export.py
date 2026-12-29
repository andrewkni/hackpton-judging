import re
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from database import engine
from models.judge import Judge
from models.live import LiveBatch, LiveVisit
from models.team import SponsorEntry, Team
from models.venue import Event, Room, VenueTable
from spreadsheet_export import Snapshot, build_workbook, read_snapshot
from test_live import add_tables, check_in
from test_practice import browser, rehearsal


def test_snapshot_uses_repeatable_read(monkeypatch):
    # The API fixtures use an outer rollback transaction. Exercise the normal
    # engine-bound path independently without committing an event.
    def check_snapshot(session, event_id):
        assert session.connection().get_isolation_level() == "REPEATABLE READ"
        return Event(id=event_id, name="Snapshot")

    monkeypatch.setattr("spreadsheet_export.require_event", check_snapshot)
    with Session(engine) as session:
        snapshot = read_snapshot(session, uuid4())
        assert not session.in_transaction()
        assert not snapshot.teams and not snapshot.batches


def test_export_access_and_empty_event(rehearsal):
    r = rehearsal
    assert browser().get(r.base + "/export.xlsx").status_code == 401
    assert r.owner.get(f"/api/events/{uuid4()}/export.xlsx").status_code == 403
    response = r.owner.get(r.other + "/export.xlsx")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert 'filename="Other-fixture-Judging-' in response.headers["content-disposition"]
    book = load_workbook(BytesIO(response.content))
    assert book["(EDIT) TableJudge Settings"]["G3"].value is None
    assert book["Judge Dispatch"]["B8"].value is None
    assert book["Judge Dispatch"]["B3"].value is None


def test_live_export_matches_dashboard(rehearsal):
    r = rehearsal
    live = r.base + "/live"
    add_tables(r, 15)
    alice = r.judge(r.alice)
    second_id, second = check_in(r, "Second")
    _, third = check_in(r, "Third")
    code = r.issue(r.brad).json()["code"]
    assert r.owner.post(live + "/start").is_success
    batch = alice.post(live + "/judge/batch").json()["attempt"]
    data = {"version": 0, "ranking": [1, 2, 3], "outcomes": ["evaluated"] * 4 + ["absent"]}
    assert alice.post(live + "/judge/batches/" + batch["id"] + "/submit", json=data).is_success
    edit = data | {"version": 1, "ranking": [3, 2, 1], "reason": "fix order", "notes": "=1+1"}
    assert r.owner.patch(live + "/batch-log/" + batch["id"], json=edit).is_success
    abandoned = second.post(live + "/judge/batch").json()["attempt"]
    assert r.owner.post(live + f"/judges/{second_id}/abandon", json={"batch_id": abandoned["id"]}).is_success
    active = third.post(live + "/judge/batch").json()["attempt"]
    draft = {"version": 0, "ranking": [1], "outcomes": ["evaluated", "absent", None, None, None]}
    assert third.patch(live + "/judge/batches/" + active["id"], json=draft).is_success
    dashboard = r.owner.get(live + "/dashboard").json()
    book = load_workbook(BytesIO(r.owner.get(r.base + "/export.xlsx").content))
    dispatch = book["Judge Dispatch"]
    assert [dispatch[f"B{i}"].value for i in range(8, 11)] == ["Alice", "Third", None]
    assert dispatch["M8"].data_type == "s"
    assert dispatch["M8"].value == f"=1+1\n{batch['projects'][4]['table']} absent"
    assert dispatch["I9"].value is None
    assert dispatch["M9"].value == f"{active['projects'][1]['table']} absent"
    for row, attempt in enumerate([batch, active], 8):
        assert [dispatch[c + str(row)].value for c in "DEFGH"] == [p["table"] for p in attempt["projects"]]
    picks = [dispatch[c + "8"].value for c in "IJK"]
    assert picks == [batch["projects"][i]["table"] for i in [2, 1, 0]]
    for team in dashboard["teams"]:
        table = team["table"]
        assert team["points"] == (3 - picks.index(table) if table in picks else 0)
        assert team["submitted"] == int(table in [dispatch[c + "8"].value for c in "DEFG"])
    for sheet in book:
        for row in sheet.values:
            for cell in row:
                if isinstance(cell, str):
                    assert code not in cell and "DUMMYFUNCTION" not in cell and "#REF!" not in cell


def example_snapshot(team_count=15, judge_count=4):
    now = datetime.now(timezone.utc)
    event = Event(name="HackPrinceton rehearsal", status="live", target_reviews_per_team=4,
                  max_batches_per_judge=5, main_tracks=["Health", "Education"], sponsor_tracks=["Hardware"])
    room = Room(name="101", building_id=uuid4())
    other = Room(name="202", building_id=uuid4())
    buildings = {room.building_id: "Main", other.building_id: "Annex"}
    teams = [Team(id=uuid4(), project_name=f"Project {i:02}", team_number=i, table_number=i,
                  location=VenueTable(room=room if i <= 12 else other),
                  status="paused" if i == 12 else "active", main_track=event.main_tracks[i % 2],
                  entries=[SponsorEntry(track="Hardware")] if i % 3 == 0 else [])
             for i in range(1, team_count + 1)]
    judges = [Judge(id=uuid4(), name="Alex" if i < 2 else f"Judge {i+1}",
                    building_id=room.building_id, checked_in=True) for i in range(judge_count)]
    batches = []
    for j, state, start, outcomes, picks in [
        (0, "submitted", 0, ["evaluated"] * 4 + ["absent"], [2, 1, 3]),
        (1, "active", 5, ["evaluated", "absent", None, None, None], [1]),
        (2, "abandoned", 0, [None] * 5, []),
    ]:
        visits = [LiveVisit(team_id=teams[start+i].id, position=i+1, outcome=outcome,
                            rank=picks.index(i+1)+1 if i+1 in picks else None)
                  for i, outcome in enumerate(outcomes)]
        batches.append(LiveBatch(judge_id=judges[j].id, state=state, assigned_at=now, visits=visits))
    return Snapshot(now, event, buildings, teams, judges, batches,
                    [(t.table_number, t.building_id) for t in teams])


def test_original_manual_workflow():
    book = load_workbook(BytesIO(build_workbook(example_snapshot())))
    assert book.sheetnames == ["!!! READ ME BEFORE USING !!!", "(EDIT) Devpost Project Opt-in E",
                               "(EDIT) TableJudge Settings", "(VIEW) CategorySponsor Table Li",
                               "GENERAL Judge Scores", "Judge Dispatch", "Rankings", "Dispatch Calc"]
    settings = book["(EDIT) TableJudge Settings"]
    assert settings["G3"].value == "Alex" and settings["G4"].value == "Alex (2)"
    assert settings["F14"].value is False  # No app-specific pause rule.
    dispatch = book["Judge Dispatch"]
    assert dispatch.freeze_panes == "A8"
    assert [c.value for c in dispatch["B3:D3"][0]] == ["Main", 1, 12]
    assert [c.value for c in dispatch["B4:D4"][0]] == ["Annex", 13, 15]
    assert dispatch["B5"].value is None
    assert dispatch["C7"].value is None
    assert "Paste a Next 5 set" in dispatch["L8"].value
    calc = book["Dispatch Calc"]
    assert calc.sheet_state == "hidden"
    for row in range(3, 7):
        assert "SMALL(" in dispatch[f"E{row}"].value
        assert "COUNT(" in dispatch[f"J{row}"].value
    assert "C3" in calc["R3"].value and "D3" in calc["R3"].value
    assert "COUNT(" in calc["H8"].value
    assert ">=10,9,5" in calc["V6"].value
    assert '"Allocated"' in calc["E2"].value
    assert "MATCH(" in book["GENERAL Judge Scores"]["J3"].value
    assert "INDEX(" in book["Rankings"]["C4"].value

    # XLSX cannot contain Google-only array syntax or half-open ranges.
    for sheet in book:
        for row in sheet.rows:
            for cell in row:
                if cell.data_type != "f":
                    continue
                assert not re.search(r"ARRAYFORMULA|ARRAY_CONSTRAIN|QUERY\(|SORTN\(|DUMMYFUNCTION", cell.value)
                assert not re.search(r"[A-Z]\$?\d+:(?:\$?[A-Z]+\b(?!\$)|\d+\b)", cell.value)



def test_larger_event_keeps_building_and_dispatch_references():
    snapshot = example_snapshot(401, 301)
    snapshot.venue = [(i, list(snapshot.buildings)[i % 2]) for i in range(1, 6)]
    snapshot.batches = [snapshot.batches[0]] * 311
    book = load_workbook(BytesIO(build_workbook(snapshot)))
    dispatch = book["Judge Dispatch"]
    assert dispatch["B8"].value == "Judge"
    assert dispatch["B319"].value == "Alex"
    calc = book["Dispatch Calc"]
    assert "H9:H344" in calc["I2"].value
    assert "B9" in calc["B2"].value
    assert "B403" in calc["I403"].value
    assert "C7" in calc["AL3"].value
    assert "$G$303" in book["GENERAL Judge Scores"].cell(403, 310).value
