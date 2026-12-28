from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import select

import create_owner
from database import get_session
from main import app
from models.organizer import Organizer, OrganizerSession
from models.venue import Event
from organizer_security import ORGANIZER_COOKIE, password_hash, token_digest

OWNER = "owner@example.com"
USERNAME = "event_owner"
PASSWORD = "eucalyptus rehearsal phrase"


def browser():
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def run_owner_command(monkeypatch, password, username=USERNAME):
    @contextmanager
    def begin():
        with contextmanager(app.dependency_overrides[get_session])() as session:
            with session.begin():
                yield session

    inputs = iter((OWNER, username))
    monkeypatch.setattr(create_owner, "input", lambda _: next(inputs), raising=False)
    monkeypatch.setattr(create_owner, "getpass", lambda _: password)
    monkeypatch.setattr(create_owner, "SessionLocal", SimpleNamespace(begin=begin))
    create_owner.main()


def test_terminal_owner_can_sign_in_and_reset_password(monkeypatch):
    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            session.add(Event(name="Existing event"))
    client = browser()
    assert client.get("/api/events").status_code == 401
    run_owner_command(monkeypatch, PASSWORD)
    credentials = {"identifier": USERNAME, "password": PASSWORD}
    assert client.post("/api/organizer-accounts/login", json=credentials).is_success
    assert client.get("/api/organizer-accounts/session").is_success
    assert [event["name"] for event in client.get("/api/events").json()] == ["Existing event"]
    assert client.post("/api/events", json={"name": "New event"}).status_code == 201

    replacement = "new event owner passphrase"
    run_owner_command(monkeypatch, replacement, username="")
    assert client.get("/api/events").status_code == 401
    assert client.post("/api/organizer-accounts/login", json=credentials).status_code == 401
    assert client.post("/api/organizer-accounts/login", json=credentials | {"password": replacement}).is_success
    assert client.post("/api/organizer-accounts/sign-out", json={}).is_success
    assert client.get("/api/organizer-accounts/session").status_code == 401


def test_only_the_owner_can_sign_in_or_use_an_existing_session(monkeypatch):
    run_owner_command(monkeypatch, PASSWORD)
    client = browser()
    with contextmanager(app.dependency_overrides[get_session])() as session:
        with session.begin():
            helper = Organizer(email="helper@example.com", password_hash=password_hash(PASSWORD))
            session.add(helper)
            session.flush()
            session.add(OrganizerSession(organizer_id=helper.id, digest=token_digest("previous-helper-session"),
                                         expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            owner = session.scalar(select(Organizer).where(Organizer.is_owner))
            assert owner.username == USERNAME
    assert client.post("/api/organizer-accounts/login", json={
        "email": "helper@example.com", "password": PASSWORD,
    }).status_code == 401
    client.cookies.set(ORGANIZER_COOKIE, "previous-helper-session")
    assert client.get("/api/events").status_code == 401
    assert client.post("/api/organizer-accounts/login", headers={"Origin": "http://other.example.com"},
                       json={"email": OWNER, "password": PASSWORD}).status_code == 403


def test_owner_account_api_exposes_only_session_routes():
    paths = browser().get("/openapi.json").json()["paths"]
    assert {path for path in paths if path.startswith("/api/organizer-accounts/")} == {
        "/api/organizer-accounts/session",
        "/api/organizer-accounts/login",
        "/api/organizer-accounts/sign-out",
    }
