"""Optional event rehearsal, using the same disposable transaction as other API tests."""
import os
from contextlib import contextmanager
from uuid import UUID

import pytest

from database import get_session
from main import app
from models.judge import Judge
from models.team import Team
from models.venue import VenueTable
from test_practice import browser


@pytest.mark.skipif(os.getenv("RUN_EVENT_REHEARSAL") != "1", reason="full-size event rehearsal")
def test_full_event(rehearsal):
    r = rehearsal
    event = UUID(r.base.split("/")[-1])
    with contextmanager(app.dependency_overrides[get_session])() as session, session.begin():
        building = session.get(Judge, UUID(r.alice)).building_id
        session.add_all(Judge(event_id=event, name=f"Judge {i}", building_id=building, checked_in=True)
                        for i in range(2, 91))
        session.add_all(VenueTable(event_id=event, room_id=UUID(r.room), table_number=i) for i in range(7, 332))
        session.flush()
        session.add_all(Team(event_id=event, project_name=f"Team {i}", table_number=i, team_number=i)
                        for i in range(7, 332))

    codes = r.owner.post(r.base + "/judges/access-codes/generate").json()["codes"]
    clients = []
    for entry in codes:
        if entry["judge_id"] == r.brad:
            continue
        client = browser()
        assert r.redeem(client, entry["code"]).is_success
        clients.append(client)
    assert len(clients) == 90
    live = r.base + "/live"
    assert r.owner.post(live + "/start").is_success
    # Request a whole wave before submitting, so all reservations overlap.
    batches = 0
    visited = [set() for _ in clients]
    for _ in range(6):
        wave = []
        held = set()
        for client, seen in zip(clients, visited, strict=True):
            response = client.post(live + "/judge/batch").json()
            batch = response["attempt"]
            if not batch:
                continue
            tables = {t["table"] for t in batch["projects"]}
            assert len(tables) == 5 and not tables & (held | seen)
            held.update(tables)
            seen.update(tables)
            wave.append((client, batch["id"]))
        print(f"Wave assigned {len(wave)} batches")
        if not wave:
            break
        for client, batch_id in wave:
            assert client.post(live + "/judge/batches/" + batch_id + "/submit", json={
                "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3], "version": 0,
            }).is_success
        batches += len(wave)

    result = r.owner.get(live + "/dashboard").json()
    teams = result["teams"]
    assert len(teams) == 331
    assert all(t["submitted"] <= 4 and not t["pending"] for t in teams)
    assert sum(t["submitted"] for t in teams) == batches * 5 == 1320
    assert sum(t["points"] for t in teams) == batches * 6
    assert sum(j["completed_batches"] for j in result["judges"]) == batches
    print("Teams short of four reviews:", sum(t["submitted"] < 4 for t in teams))
