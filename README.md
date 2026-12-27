# HackPrinceton Judging

A web platform for assigning projects to judges, collecting rankings, and tracking judging progress at HackPrinceton.

[Project plan](PLAN.md) · [UI prototype](docs/layout.html)

## Local event setup API

Use synthetic data on localhost until authentication is implemented. From the project root with Docker running and Python 3.13 installed, run

```sh
docker compose up -d --wait db
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
alembic upgrade head
fastapi dev main.py
```

In [Swagger UI](http://127.0.0.1:8000/docs), create an event, building, room and team in order. Use each returned ID in the next request. Run `python -m pytest -q` from the activated backend environment with PostgreSQL running.
