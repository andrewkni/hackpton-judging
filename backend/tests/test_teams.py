from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from database import get_session
from main import app
from models.organizer import Organizer
from organizer_security import password_hash

client = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


@pytest.fixture(autouse=True)
def sign_in_for_setup(isolate_requests):
    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.add(Organizer(email="owner@example.com", is_owner=True,
                                  password_hash=password_hash("setup test passphrase")))
    response = client.post("/api/organizer-accounts/login", json={
        "email": "owner@example.com", "password": "setup test passphrase",
    })
    assert response.is_success, response.text
    yield
    client.cookies.clear()


def create(path, **data):
    response = client.post(path, json=data)
    assert response.status_code == 201, response.text
    return response.json()


def venue(event, name):
    building = create(f"{event}/buildings", name=name)
    room = create(f"{event}/buildings/{building['id']}/rooms", name="101")
    numbers = [13] if name == "McCosh" else [3, 12]
    assert client.post(f"{event}/rooms/{room['id']}/tables", json=numbers).status_code == 200
    return room


@pytest.fixture
def setup():
    event = create("/api/events", name="Fall")
    assert event["status"] == "setup"
    path = "/api/events/" + event["id"]
    room = venue(path, "Friend Center")
    return path, dict(room_id=room["id"], table_number=12, project_name="Canopy")


def test_setup(setup):
    path, data = setup
    team = create(path + "/teams", **data)
    assert team["building_id"] == client.get(path + "/buildings").json()[0]["id"]
    assert team["room_id"] == client.get(path + "/rooms").json()[0]["id"]
    assert client.get(path + "/teams").json() == [team]
    assert client.get(path + "/teams/" + team["id"]).json() == team


def test_cross_event(setup):
    path, data = setup
    team = create(path + "/teams", **data)
    other = "/api/events/" + create("/api/events", name="Spring")["id"]
    assert client.get(other + "/teams").json() == []
    assert client.get(other + "/teams/" + team["id"]).status_code == 404
    assert client.post(other + "/teams", json=data).status_code == 404
    assert client.post(other + "/buildings/" + team["building_id"] + "/rooms",
                       json={"name": "102"}).status_code == 404


def test_table_scope(setup):
    path, data = setup
    team = create(path + "/teams", **data)
    room = create(path + "/buildings/" + team["building_id"] + "/rooms", name="102")
    data.update(room_id=room["id"] )
    assert client.post(path + "/teams", json=data).status_code == 409
    data["room_id"] = venue(path, "McCosh")["id"]
    assert client.post(path + "/teams", json=data).status_code == 409
    data["table_number"] = 13
    create(path + "/teams", **data)


def test_table_reuse_across_events(setup):
    path, data = setup
    create(path + "/teams", **data)
    other = "/api/events/" + create("/api/events", name="Spring")["id"]
    data["room_id"] = venue(other, "Friend Center")["id"]
    create(other + "/teams", **data)


@pytest.mark.parametrize("change", [
    {"project_name": "  "}, {"table_number": 0}, {"team_number": -1}, {"event_id": "override"}
])
def test_validation(setup, change):
    path, data = setup
    assert client.post(path + "/teams", json=data | change).status_code == 422


def test_demo_routes_removed():
    for path in ("/hello", "/teams"):
        assert client.get(path).status_code == 404


def preview_csv(path, rows):
    header = "Project Title,Submission Url,Main Track,Opt-In Prize,Opt In,Project Status\n"
    response = client.post(path + "/devpost/preview", files={"file": ("projects.csv", header + rows)})
    assert response.status_code == 200
    return response.json()


def test_devpost_import(setup):
    path, data = setup
    url = "https://event.devpost.com/submissions/42"
    result = preview_csv(path, f'Canopy,{url},Climate,Maps,yes,Submitted\n'
                         f'Canopy,{url}/,Climate,Data,yes,Submitted (Gallery/Visible)\n'
                         f'Canopy,{url}?ref=foo,Climate,Maps,yes,Submitted\n'
                         'Sketch,,,,yes,Draft\n')
    assert result["errors"] == []
    assert result["skipped"] == 1
    project, = result["projects"]
    assert project["sponsors"] == ["Maps", "Data"]
    assert client.get(path + "/teams").json() == []
    payload = {"projects": [project]}
    assert client.post(path + "/devpost/import", json=payload).status_code == 200
    team, = client.get(path + "/teams").json()
    assert team["team_number"] == 1 and team["table_number"] is None
    assert team["devpost_url"] == url and team["sponsors"] == ["Data", "Maps"]
    assert client.post(path + "/devpost/import", json=payload).status_code == 200
    assert len(client.get(path + "/teams").json()) == 1


def test_devpost_validation(setup):
    path, _ = setup
    url = "https://devpost.com/software/project"
    result = preview_csv(path, f'A,{url},Climate,,,Submitted\nA,{url},Health,,,Submitted\n')
    assert "disagree" in result["errors"][0]
    assert preview_csv(path, f'A,{url},,,,Submitted\n')["errors"]
    assert preview_csv(path, 'A,https://example.org/example,Health,,,Submitted\n')["errors"]


def test_devpost_replacement_titles_order_and_outdated_data(setup):
    path, data = setup
    old = {"title": "Old", "url": "https://devpost.com/software/test", "track": "Science",
           "sponsors": ["Old sponsor"], "description": "Old description"}
    assert client.post(path + "/devpost/import", json={"projects": [old]}).status_code == 200
    other = "/api/events/" + create("/api/events", name="Spring")["id"]
    second = {"title": "Same title", "url": "https://devpost.com/software/z", "track": "Science", "sponsors": ["New"]}
    third = {"title": "Same title", "url": "https://devpost.com/software/a", "track": "Arts", "sponsors": []}
    invalid = client.post(path + "/devpost/import", json={"projects": [second, {**third, "url": "bad"}]})
    assert invalid.status_code == 422
    assert client.get(path + "/teams").json()[0]["project_name"] == "Old"
    assert client.post(other + "/devpost/import", json={"projects": [third]}).status_code == 200
    assert client.post(path + "/devpost/import", json={"projects": [second, third]}).status_code == 200
    result = client.get(path + "/teams").json()
    assert [(t["team_number"], t["devpost_url"], t["project_name"]) for t in result] == [
        (1, third["url"], "Same title"), (2, second["url"], "Same title")]
    assert result[0]["sponsors"] == [] and result[1]["sponsors"] == ["New"]
    assert result[0]["table_number"] is None
    assert client.get(path + "/teams").json() != client.get(other + "/teams").json()


def test_devpost_import_invalid_rollback_and_event_isolation(setup):
    path, data = setup
    existing = create(path + "/teams", **data)
    other = "/api/events/" + create("/api/events", name="Spring")["id"]
    payload = {"title": "Good", "url": "https://devpost.com/software/good", "track": "Science", "sponsors": []}
    invalid = {"title": "Bad", "url": "https://devpost.com/software/good/", "track": "Science", "sponsors": []}
    response = client.post(path + "/devpost/import", json={"projects": [payload, invalid]})
    assert response.status_code == 422
    assert client.get(path + "/teams").json() == [existing]
    assert client.get(other + "/teams").json() == []


def test_table_map(setup):
    path, data = setup
    endpoint = f"{path}/rooms/{data['room_id']}/tables"
    other = venue(path, "McCosh")
    assert client.post(endpoint, json=[12, 13]).status_code == 409
    assert client.post(endpoint, json=[0]).status_code == 422
    assert client.post(path + "/teams", json=data | {"table_number": 99}).status_code == 409
    assert client.post(path + "/teams", json=data | {"room_id": other["id"]}).status_code == 409
    create(path + "/teams", **data)
    assert client.post(endpoint, json=[]).status_code == 409
    assert client.post(endpoint, json=[12, 15]).status_code == 200
    assert [t["table_number"] for t in client.get(path + "/tables").json()] == [12, 13, 15]


def test_move_tables_with_teams(setup):
    path, data = setup
    team = create(path + "/teams", **data)
    assert team["team_number"] == 1
    other = venue(path, "McCosh")
    move = dict(source_room=data["room_id"], destination_room=other["id"], tables=[3, 12])
    endpoint = path + "/tables/move"
    assert client.post(endpoint, json=move | {"tables": [12, 99]}).status_code == 409
    assert client.post(endpoint, json=move).json() == {"moved": 2}
    assert client.post(endpoint, json=move).status_code == 409
    updated = client.get(path + "/teams/" + team["id"]).json()
    assert updated == team | {"room_id": other["id"], "building_id": other["building_id"]}


def test_import_then_assign(setup):
    path, data = setup
    projects = [dict(url="https://devpost.com/software/" + name, title=name, track="Art", sponsors=[])
                for name in ("zulu", "alpha")]
    assert client.post(path + "/devpost/import", json={"projects": projects}).status_code == 200
    teams = client.get(path + "/teams").json()
    assert all(t["table_number"] is None and t["building_id"] is None for t in teams)
    a, z = [t["id"] for t in teams]
    url = path + "/teams/assign-tables"
    assert client.post(url).status_code == 200
    assert client.post(url).status_code == 409
    endpoint = path + "/teams/table-assignments"
    swap = {a: {"previous": 3, "number": 12}, z: {"previous": 12, "number": 3}}
    assert client.post(endpoint, json={a: swap[a]}).status_code == 409
    assert client.post(endpoint, json={a: {"previous": 3, "number": 99}}).status_code == 409
    assert client.post(endpoint, json=swap).status_code == 200
    assert client.post(endpoint, json=swap).status_code == 409
    rows = client.get(path + "/teams").json()
    assert {t["id"]: t["table_number"] for t in rows} == {a: 12, z: 3}
    assert client.post(endpoint, json={a: {"previous": 12, "number": None}}).status_code == 200
    assert client.post(url).status_code == 409
    assert client.delete(endpoint).status_code == 200
    assert client.post(url, json={"overrides": {a: 3, z: 3}}).status_code == 409
    assert client.post(url, json={"overrides": {a: 99}}).status_code == 409
    request = {"overrides": {z: 3}}
    plan = client.post(url, json=request).json()
    assert plan == {z: 3, a: 12}
    assert client.post(url, json=request | {"confirm": {}}).status_code == 409
    assert all(t["table_number"] is None for t in client.get(path + "/teams").json())
    assert client.post(url, json=request | {"confirm": plan}).status_code == 200
    rows = client.get(path + "/teams").json()
    assert [(t["id"], t["table_number"], t["table_override"]) for t in rows] == [
        (z, 3, True), (a, 12, False)]
    assert client.post(url, json=request).status_code == 409


def test_room_deletion(setup):
    path, data = setup
    create(path + "/teams", **data)
    assert client.delete(path + "/rooms/" + data["room_id"]).status_code == 409
    room = venue(path, "McCosh")
    assert client.delete(path + "/rooms/" + room["id"]).status_code == 200
    assert len(client.get(path + "/tables").json()) == 2


def test_clear_assignments_preserves_roster_and_map(setup):
    path, data = setup
    team = create(path + "/teams", **data)
    other = "/api/events/" + create("/api/events", name="Other")["id"]
    second = create(other + "/teams", **(data | {"room_id": venue(other, "Other")["id"]}))
    endpoint = path + "/teams/table-assignments"
    assert client.delete(endpoint).json() == {"cleared": 1}
    assert client.delete(endpoint).json() == {"cleared": 0}
    assert client.get(path + "/teams").json() == [team | {
        "table_number": None, "room_id": None, "building_id": None, "table_override": False}]
    assert len(client.get(path + "/tables").json()) == 2
    assert client.get(other + "/teams").json() == [second]
    assert create(path + "/teams", **data)["team_number"] == 2
