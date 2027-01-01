"""Run with the backend interpreter against a fresh benchmark database."""
import json
import os
import secrets
from pathlib import Path
from unittest.mock import patch

from database import SessionLocal, engine
from main import app
from fastapi.testclient import TestClient
from models.judge import Judge
from models.organizer import Organizer, OrganizerEvent
from models.team import Team
from models.venue import Building, Event, Room, VenueTable
from organizer_security import password_hash
from sqlalchemy import select
from scenarios import DAY_RUNS, SCENARIOS, STATES, history_batches


def prefill(client, base, codes, count):
    # Isolate the native selector's random tie breaks to the measured server.
    # The application still checks eligibility, locks, saves and scores each batch.
    with patch("routers.live.measured_select") as choose:
        for index, numbers in history_batches(count, len(codes)):
            choose.return_value = numbers
            portal = f"{base}/live/judges/{codes[index]['judge_id']}"
            batch = client.post(portal + "/batch").raise_for_status().json()["attempt"]
            if not batch or [p["table"] for p in batch["projects"]] != numbers:
                raise RuntimeError("Unable to replay the starting state")
            client.post(portal + "/batches/" + batch["id"] + "/submit", json={
                "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3], "version": batch["version"],
            }).raise_for_status()
    dashboard = client.get(base + "/live/dashboard").raise_for_status().json()
    if (sum(t["submitted"] for t in dashboard["teams"]) != 5 * count
            or sum(t["points"] for t in dashboard["teams"]) != 6 * count
            or any(j["batch"] for j in dashboard["judges"])):
        raise RuntimeError("Incorrect starting state")


def seed():
    url = engine.url
    if (url.host, url.port, url.database, url.username) != (
        "127.0.0.1", 5433, "judging_perf", "judging_perf"
    ) or url.query or url.password != os.environ["PERF_PASSWORD"]:
        raise RuntimeError("Refusing to seed outside the benchmark container")

    scenario = SCENARIOS[os.environ["PERF_SCENARIO"]]
    day = os.environ["PERF_SCENARIO"] in DAY_RUNS
    judges = max(90, scenario.judges)
    accounts = []
    with SessionLocal.begin() as db:
        if db.scalar(select(Event.id).limit(1)) is not None:
            raise RuntimeError("Benchmark database already contains an event")
        event = Event(name="Performance rehearsal", max_batches_per_judge=5, target_reviews_per_team=4)
        db.add(event)
        db.flush()
        event_id, join_code = str(event.id), event.join_code
        building = Building(event_id=event.id, name="Main")
        db.add(building)
        db.flush()
        building_id = str(building.id)
        room = Room(event_id=event.id, building_id=building.id, name="101")
        db.add(room)
        db.flush()
        tables = range(1, 332)
        db.add_all(VenueTable(event_id=event.id, room_id=room.id, table_number=i) for i in tables)
        db.flush()
        db.add_all(Team(event_id=event.id, project_name=f"Project {i}", table_number=i,
                        team_number=i) for i in tables)
        db.add_all(Judge(event_id=event.id, building_id=None if day else building.id, name=f"Judge {i:02}",
                         checked_in=not day) for i in range(1, judges + 1))
        for i in range(max(15, scenario.organizers)):
            email = f"organizer{i}@example.com"
            password = secrets.token_urlsafe(24)
            accounts.append({"identifier": email, "password": password})
            account = Organizer(email=email, password_hash=password_hash(password), is_owner=True)
            db.add(account)
            db.flush()
            db.add(OrganizerEvent(organizer_id=account.id, event_id=event.id, owns_event=i == 0))

    base = f"/api/events/{event_id}"
    with TestClient(app) as client:
        client.post("/api/organizer-accounts/login", json=accounts[0]).raise_for_status()
        codes = client.post(base + "/judges/access-codes/generate").raise_for_status().json()["codes"]
        if len(codes) != judges:
            raise RuntimeError(f"Expected {judges} access codes")
        if day:
            client.post(base + "/practice/organizer", json={"open": True}).raise_for_status()
        else:
            client.post(base + "/live/start").raise_for_status()
            prefill(client, base, codes, STATES[os.environ.get("PERF_STATE", "fresh")])

    data = {"event": event_id, "join": join_code, "organizers": accounts,
            "codes": [entry["code"] for entry in codes]}
    if day:
        data.update(building_id=building_id, judge_ids=[entry["judge_id"] for entry in codes])
    Path(os.environ["PERF_MANIFEST"]).write_text(json.dumps(data))


if __name__ == "__main__":
    seed()
