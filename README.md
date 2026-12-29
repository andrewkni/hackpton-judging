# HackPrinceton Judging

A web platform for assigning projects to judges, collecting rankings, and tracking judging progress at HackPrinceton.

[Project plan](PLAN.md) · [UI prototype](docs/layout.html)

## Local event setup API

From the project root with Docker running and Python 3.13 installed, run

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

Create the owner account before accessing setup. Run `python -m pytest -q` from the activated backend environment with PostgreSQL running.

## Organizer frontend

Keep FastAPI running on port 8000. In another terminal from the project root, use Node.js 24 and run

```sh
cd frontend
npm ci
npm run dev
```

Open [event setup](http://127.0.0.1:3000/admin/setup). Next.js forwards /api requests to FastAPI.

## Hackathon settings

New events default to five batches per judge, four reviews per team and five projects per batch. You can change the review target and batch limit during live judging. Each batch has five projects. New assignments use the updated settings. In-progress batches keep their projects and every submitted review counts toward the team's average. Each judge awards 3, 2 and 1 points to their top three evaluated projects. The batch limit counts submitted live batches.

## Devpost import

On **Venues & tables**, add buildings and rooms. Save each room’s table numbers as ranges or lists such as `1-20, 25, 30-35`. During setup, **Move tables** relocates tables and their assigned projects together. On **Teams & Devpost**, choose **Import Devpost CSV**. Teams receive event-specific IDs. **Delete table assignments** clears placements for this event while keeping IDs, project data and the venue map. New submissions remain unassigned until you select **Assign table numbers**. Automatic assignment requires all teams to be unassigned and lets you enter overrides before previewing and saving. Remaining projects fill free tables in submission URL order. Edit table numbers in the roster and save together to swap locations. Clear a cell to unassign a team. Try the [sample CSV](docs/examples/devpost.csv) in a test event. Review the column mapping and project preview before importing. The preview makes no writes. Use UTF-8 CSV up to 30 MB, 20,000 rows and 1,000 projects.

Rows sharing a submission URL form one project with one main track and any number of sponsor entries from Opt-In Prize. Keep Opt In separate. With Project Status mapped, nonempty statuses other than Submitted and its parenthesized variants are skipped. Fix conflicting tracks in the file before retrying.

A successful import replaces the current event’s project roster, sponsor entries, and table assignments. The venue map stays in place. Import is available during setup only.

## Organizer account

From the activated backend environment, run `alembic upgrade head`, then `python create_owner.py`. Enter your email, username, and password. Sign in on `/admin/setup` with your username or email and password. To reset the password, rerun the command with the same email and username. This signs out the owner's existing sessions.

Set `APP_ORIGIN` in `backend/.env` to the exact browser address. Use HTTPS when the app is shared outside localhost.

### Render staging

The root `render.yaml` defines a free staging frontend, API and PostgreSQL database in Oregon. In Render, create a **New Blueprint Instance**, connect this repository and the branch you want to deploy, then apply the Blueprint. Render asks for `JUDGE_CODE_ENCRYPTION_KEY`; generate one locally with:

```sh
cd backend
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

Keep that value in Render only. The API runs Alembic migrations at startup and receives the database's internal connection URL. The frontend and API URLs are wired into `API_ORIGIN` and `APP_ORIGIN` automatically.

After the services are ready, copy the database's **External Database URL** from Render. In a local terminal, temporarily set `DATABASE_URL` to that URL and run `python create_owner.py` from `backend` to create the staging organizer account. Then unset `DATABASE_URL`. Do not put the external URL in Git or use the staging database for live event data.

This free setup is for short-lived development review: web services sleep when idle and the free Postgres database expires after 30 days. Upgrade the services and database in Render if the staging data needs to persist.

### Judge check-in and practice round

1. Open **Judges & check-in** and select **Generate personal codes** to fill the **Personal code** column. Active codes stay visible after refresh. Download the judge names and codes as a CSV when needed. Give each judge their own code at check-in. Use **Code** beside a judge to issue an individual replacement.
2. Share the event ID at the judging meeting. Judges enter it with their personal code on `/judge` after check-in. They can use the same code to sign in again while the event is open. Each sign-in replaces the judge's previous session. Unchecking a judge signs them out and blocks sign-in until they check in again. Issuing a replacement invalidates the old code.
3. Assign buildings and open **Practice round**. Signed-in judges can wait on the portal and will see the practice batch when it becomes available. Practice outcomes, rankings and notes stay in the browser and are discarded when judges leave or reload. They never affect live judging.

Sign in as the organizer to issue judge codes. Set `APP_ORIGIN` to the shared HTTPS frontend address before the meeting. Local loopback addresses only work on the machine running the app.

For a fresh installation, generate a key with `python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'`. Keep it in `JUDGE_CODE_ENCRYPTION_KEY` in `backend/.env` or the deployment secret store, then restart FastAPI. Use the same key across restarts.

### Live judging

Close practice, resolve the checklist in **Live judging**, and select **Start live judging**. Judges request full batches of eligible teams in their building, displayed in table order.

Use the **Judges** and **Teams** views to monitor progress and pause or resume assignments. Pausing preserves existing work. **Abandon batch** releases the remaining reservations, discards that batch's pending reviews, and pauses the judge.

### Spreadsheet backup and recovery

Select an event and click **Export spreadsheet**. The filename includes the
snapshot time in UTC. Import the XLSX into Google Sheets to use the original
manual judging formulas. Share one copy with the organizers and reconcile
any updates since the download. Edits stay in the spreadsheet.

In **Judge Dispatch**, enter a judge in column B of the next empty row.
Copy **Next 5** from E–I for the appropriate building and paste values only
into D–H of that judge's row. Enter the winning table numbers in I–K.
Column L calculates the status. The first pick scores the row.

The export uses current table numbers for past visits. Submitted batches
include the final picks. Active batches have blank picks, and abandoned
batches and practice rounds are omitted. As in the manual log, absences
go in Notes and unpicked tables receive zero on scored rows. Use **Skip?**
in the settings sheet to remove a table from suggestions. The spreadsheet
uses its own dispatch and ranking formulas, including its own review target.

### Live judging absences

The first submitted absence for a team releases its review slot without a score.
Each later absence counts as one review worth zero points in the team's average.
An active batch holds the team until submission. Abandoned batches do not count.
The Teams tab shows submitted absences. In the batch log, a dash means no score
and a zero counts toward the review target. Previously excused absences keep
their original scores and count toward the team's absence history.

### Batch selector

See [How the batch optimizer chooses a batch](docs/batch-optimizer.md) for a worked example and a walkthrough of the C++ search.

Edit [selector.cpp](backend/optimizer/selector.cpp) to change the selection policy. Both judge and organizer requests use the same selector. Python supplies eligible teams in table order and checks the result before reserving teams. Each [candidate](backend/optimizer/selector.hpp) has a stable event-local team number, current table number, submitted review count and pending review count. Return five distinct **team numbers** in visit order for a five-team request.

The selector shortlists up to 20 teams with the fewest submitted plus pending reviews, shuffling ties. It compares every five-team combination by total review load, then the number of repeated team pairs across active and submitted batches, then the span between table numbers. Exact ties are random. Python uses the same policy when the extension is absent. CI builds the extension before running backend tests.

From the repository root, with a C++20 compiler installed, run

```sh
cd backend
source .venv/bin/activate
python -m pip install -r optimizer/requirements.txt
cmake -S optimizer -B optimizer/build -DCMAKE_BUILD_TYPE=Release
cmake --build optimizer/build
```

After C++ edits, rerun `cmake --build optimizer/build` from `backend` and restart FastAPI. If you change candidate fields, update [bindings.cpp](backend/optimizer/bindings.cpp) and the Python fallback alongside the header.
