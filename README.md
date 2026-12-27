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

In [Swagger UI](http://127.0.0.1:8000/docs), create an event, building and room, then POST an array of table numbers to the room’s tables endpoint before registering teams. Use each returned ID in the next request. Run `python -m pytest -q` from the activated backend environment with PostgreSQL running.

## Organizer frontend

Keep FastAPI running on port 8000. In another terminal from the project root, use Node.js 24 and run

```sh
cd frontend
npm ci
npm run dev
```

Open [event setup](http://127.0.0.1:3000/admin/setup). Next.js forwards /api requests to FastAPI. Use synthetic data until sign-in is available.

## Devpost import

On **Venues & tables**, add buildings and rooms. Save each room’s table numbers as ranges or lists such as `1-20, 25, 30-35`. During setup, **Move tables** relocates tables and their assigned projects together. On **Teams & Devpost**, choose **Import Devpost CSV**. Teams receive permanent event-specific IDs. **Delete table assignments** clears placements for this event while keeping IDs, project data and the venue map. New submissions remain unassigned until you select **Assign table numbers**. Automatic assignment requires all teams to be unassigned and lets you enter overrides before previewing and saving. Remaining projects fill free tables in submission URL order. Edit table numbers in the roster and save together to swap locations. Clear a cell to unassign a team. Try the [sample CSV](docs/examples/devpost.csv) in a test event. Review column mapping and project matches before confirming the import. The preview makes no writes. Use UTF-8 CSV up to 30 MB, 20,000 rows and 1,000 projects.

Rows sharing a submission URL form one project with one main track and any number of sponsor entries from Opt-In Prize. Keep Opt In separate. With Project Status mapped, nonempty statuses other than Submitted and its parenthesized variants are skipped. Fix conflicting tracks in the file before retrying.

Existing links keep their location. Review similar names manually and link any renamed projects to the correct team. Confirming updates the project title, main track and nonempty description and adds sponsor entries. It does not remove earlier sponsor entries or projects missing from the file. Import is available during setup only.
