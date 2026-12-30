"""Run the real API on a fresh, local Playwright database."""

import os
from uuid import uuid4

import psycopg
import uvicorn
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from psycopg import sql


def serve(name):
    os.environ.update(
        DATABASE_URL=f"postgresql+psycopg://judging:local-development-only@127.0.0.1:5432/{name}",
        APP_ORIGIN="http://127.0.0.1:3100",
        JUDGE_CODE_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
        PYTHON_DOTENV_DISABLED="1",
        PERF_ENABLED="0",
    )
    command.upgrade(Config("alembic.ini"), "head")

    from database import SessionLocal, engine
    from models.organizer import Organizer
    from organizer_security import password_hash

    with SessionLocal.begin() as session:
        session.add(Organizer(email="owner@example.com", is_owner=True,
                              password_hash=password_hash(os.environ["E2E_PASSWORD"])))
    try:
        uvicorn.run("main:app", host="127.0.0.1", port=8100, log_level="warning")
    finally:
        engine.dispose()


def main():
    # Never derive the database to create or drop from application configuration.
    name = "judging_e2e_" + uuid4().hex
    identifier = sql.Identifier(name)
    with psycopg.connect(host="127.0.0.1", port=5432, user="judging", password="local-development-only",
                         dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        try:
            serve(name)
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(identifier))


if __name__ == "__main__":
    main()
