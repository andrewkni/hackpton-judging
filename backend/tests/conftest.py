import pytest
from sqlalchemy.orm import Session

from database import engine, get_session
from main import app
from test_practice import rehearsal as rehearsal


@pytest.fixture(autouse=True)
def isolate_requests(monkeypatch):
    for name in ("APP_ORIGIN",):
        monkeypatch.delenv(name, raising=False)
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
