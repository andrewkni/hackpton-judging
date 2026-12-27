import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from database import engine, get_session
from main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate_requests():
    with engine.connect() as connection:
        transaction = connection.begin()

        def test_session():
            with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                yield session

        app.dependency_overrides[get_session] = test_session
        try:
            yield
        finally:
            del app.dependency_overrides[get_session]
            transaction.rollback()


def create(path, **data):
    response = client.post(path, json=data)
    assert response.status_code == 201, response.text
    return response.json()


def venue(event, name):
    building = create(f"{event}/buildings", name=name)
    return create(f"{event}/buildings/{building['id']}/rooms", name="101")


@pytest.fixture
def setup():
    event = create("/api/events", name="Fall")
    assert event["status"] == "setup"
    path = "/api/events/" + event["id"]
    room = venue(path, "Friend Center")
    return path, dict(room_id=room["id"], team_number=1, table_number=12, project_name="Canopy")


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
    data.update(room_id=room["id"], team_number=2)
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


def test_duplicate_team_number(setup):
    path, data = setup
    create(path + "/teams", **data)
    data["table_number"] = 13
    assert client.post(path + "/teams", json=data).status_code == 409


@pytest.mark.parametrize("change", [
    {"project_name": "  "}, {"table_number": 0}, {"team_number": -1}, {"event_id": "override"}
])
def test_validation(setup, change):
    path, data = setup
    assert client.post(path + "/teams", json=data | change).status_code == 422


def test_demo_routes_removed():
    for path in ("/hello", "/teams"):
        assert client.get(path).status_code == 404
