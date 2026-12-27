from fastapi.testclient import TestClient
from main import app

import pytest
from copy import deepcopy
from routers import teams

client = TestClient(app)

@pytest.fixture(autouse=True)
def reset_teams():
    original_teams = deepcopy(teams.teams)

    yield

    teams.teams = original_teams


def test_get_teams():
    response = client.get("/teams")

    assert response.status_code == 200
    assert isinstance(response.json(), list)

def test_get_team():
    response = client.get("/teams/1")

    assert response.status_code == 200
    assert response.json()["name"] == "EcoTrack"
    assert response.json()["table"] == 12

def test_team_not_found():
    response = client.get("/teams/999")

    assert response.status_code == 404

def test_invalid_team_id():
    response = client.get("/teams/abc")
    assert response.status_code == 422

def test_duplicate_table():
    response = client.post(
        "/teams",
        json={"name": "TestTeam", "table": 12}
    )

    assert response.status_code == 409

def test_create_team():
    response = client.post(
        "/teams",
        json={"name": "TigerAI", "table": 24}
    )

    assert response.status_code == 201


def test_create_another_team():
    response = client.post(
        "/teams",
        json={"name": "PrincetonAI", "table": 24}
    )

    assert response.status_code == 201
