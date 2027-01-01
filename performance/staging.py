"""Provision a temporary event through the staging frontend's normal HTTPS API."""
from contextlib import contextmanager
from getpass import getpass
import time
from uuid import UUID

import httpx

ORIGIN = "https://hackprinceton-judging-staging-frontend.onrender.com"
ACCOUNTS = "/api/organizer-accounts"


def populate(client, base, count, day=False):
    def post(path, **kwargs):
        return client.post(base + path, **kwargs).raise_for_status().json()

    client.patch(base + "/settings", json={
        "max_batches_per_judge": 5, "target_reviews_per_team": 4,
    }).raise_for_status()
    building = post("/buildings", json={"name": "Main"})
    room = post(f"/buildings/{building['id']}/rooms", json={"name": "101"})
    post(f"/rooms/{room['id']}/tables", json=list(range(1, 332)))
    post("/devpost/import", json={"projects": [
        {"url": f"https://devpost.com/software/rehearsal-{i:03}", "title": f"Project {i}",
         "track": "Main", "sponsors": []} for i in range(1, 332)
    ]})
    post("/teams/assign-tables")
    roster = "Name\n" + "".join(f"Judge {i:02}\n" for i in range(1, 91))
    post("/judges/import", files={"file": ("judges.csv", roster, "text/csv")})
    if not day:
        post("/judges/check-in-all")
        post("/judges/assign-buildings")
    codes = post("/judges/access-codes/generate")["codes"]
    if len(codes) != 90:
        raise RuntimeError("Expected 90 judge codes")
    fixture = {"codes": [entry["code"] for entry in codes]}
    if day:
        practice = post("/practice/organizer", json={"open": True})
        if count or not practice["open"] or len(practice["judges"]) != 90 or any(
            j["checked_in"] for j in practice["judges"]
        ):
            raise RuntimeError("Expected a fresh practice roster")
        return dict(fixture, building_id=building["id"], judge_ids=[entry["judge_id"] for entry in codes])
    post("/live/start")
    # Use real assignments. Network setup time is excluded from measured traffic.
    for i in range(count):
        if i % 25 == 0:
            print(f"Preparing prior batches: {i}/{count}", flush=True)
        portal = f"/live/judges/{codes[i % 90]['judge_id']}"
        batch = post(portal + "/batch", json={})["attempt"]
        if not batch:
            raise RuntimeError(f"No eligible batch during setup at {i}/{count}")
        post(portal + f"/batches/{batch['id']}/submit", json={
            "version": batch["version"], "outcomes": ["evaluated"] * 5, "ranking": [1, 2, 3],
        })
    dashboard = client.get(base + "/live/dashboard").raise_for_status().json()
    teams, judges = dashboard["teams"], dashboard["judges"]
    if (len(teams) != 331 or len(judges) != 90 or dashboard["event_status"] != "live"
            or sum(t["submitted"] for t in teams) != count * 5
            or sum(t["points"] for t in teams) != count * 6 or any(j["batch"] for j in judges)):
        raise RuntimeError("Staging event failed preflight")
    return fixture


@contextmanager
def rehearsal(client, label, count, day=False):
    events = "/api/events"
    previous = {e["id"] for e in client.get(events, params={"include_archived": True}).raise_for_status().json()}
    print(f"Creating {label}", flush=True)
    event = client.post(events, json={"name": label}).raise_for_status().json()
    event_id = str(UUID(event["id"]))
    if event_id in previous or event["name"] != label or event["status"] != "setup":
        raise RuntimeError("Could not identify a new benchmark event")
    base = f"{events}/{event_id}"
    try:
        fixture = populate(client, base, count, day)
        yield {"event": event_id, "join": event["join_code"], **fixture,
               "organizer_session": client.cookies["organizer_session"]}
    finally:
        try:
            roster = client.get(events, params={"include_archived": True}).raise_for_status().json()
            current = next(e for e in roster if e["id"] == event_id and e["name"] == label)
            if current["status"] == "live":
                client.post(base + "/live/end").raise_for_status()
            client.delete(base).raise_for_status()
            print(f"Removed {label}")
        except Exception as exc:
            raise RuntimeError(f"Cleanup incomplete. Check My Events for {label}") from exc


@contextmanager
def staging_session():
    print(f"Checking {ORIGIN}", flush=True)
    with httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, timeout=120, trust_env=False) as client:
        for attempt in range(3):
            response = client.get(ACCOUNTS + "/session")
            if response.status_code < 500:
                break
            if attempt < 2:
                time.sleep(5)
        if response.status_code != 401:
            raise RuntimeError(f"Unexpected staging session response: HTTP {response.status_code}")
        identifier = input("Staging owner username or email: ").strip()
        client.post(ACCOUNTS + "/login", json={
            "identifier": identifier, "password": getpass("Staging owner password: "),
        }).raise_for_status()
        try:
            yield client
        finally:
            client.post(ACCOUNTS + "/sign-out").raise_for_status()


def verify_rankings(client, base):
    log = client.get(base + "/live/batch-log").raise_for_status().json()
    if len(log) != 4 or len({row["judge_id"] for row in log}) != 4:
        raise RuntimeError("Expected four separate judge ballots")
    for row in log:
        batch = client.get(base + "/live/batch-log/" + row["id"]).raise_for_status().json()
        if batch["state"] != "submitted" or batch["ranking"] != [1, 2, 3]:
            raise RuntimeError("Saved ranking differs from smoke submission")
