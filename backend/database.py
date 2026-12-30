import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

load_dotenv()

database_url = os.environ["DATABASE_URL"]
if database_url.startswith("postgres://"):
    database_url = "postgresql+psycopg://" + database_url.removeprefix("postgres://")
elif database_url.startswith("postgresql://"):
    database_url = "postgresql+psycopg://" + database_url.removeprefix("postgresql://")

import perf  # noqa: E402 - Reads PERF_ENABLED after load_dotenv().

options = {"poolclass": perf.MeasuredPool} if perf.ENABLED else {}
engine = create_engine(database_url, pool_pre_ping=True, **options)
SessionLocal = sessionmaker(bind=engine)


def get_session():
    with SessionLocal() as session:
        yield session
