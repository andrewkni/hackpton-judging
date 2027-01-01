# Running performance tests

[Latest results](../docs/performance.md) · [Plan and targets](PLAN.md) · [Folder overview](README.md)

Run commands from the repository root. Choose one workload at a time.

| Task | Instructions |
| --- | --- |
| Rehearse event day | [Staging setup](#render-free-staging) · [Full event](#full-event-rehearsal) · [Short rehearsal](#event-day-rehearsal) |
| Reproduce an issue | [Opening burst](#two-minute-opening-check) · [Timing logs](#api-timing-logs-on-staging) · [Assignment analysis](#diagnose-opening-assignments) |
| Run locally | [Setup](#local-setup) · [Workloads](#choose-a-workload) · [Baseline](#full-baseline) · [Selector comparison](#python-versus-c-batch-selection) |
| Interpret a run | [Simulation](#how-the-simulation-works) · [Result files](#reading-results) · [Local cleanup](#isolation-and-cleanup) |

## Render Free staging

Check the staging database is active and review remaining outbound bandwidth
in Render's Billing page. From the repository root with the [backend virtual
environment](../docs/setup.md) installed, run:

```sh
python3 performance/run.py smoke --target render
```

Enter the staging owner's username or email and password at the terminal.
The first request may wake sleeping services. The runner targets only
`https://hackprinceton-judging-staging-frontend.onrender.com` and authenticates
through the frontend proxy. It needs neither Docker nor a database URL.

The two-minute smoke run uses four judges and one organizer. It checks
four saved ballots, 20 reviews and 24 points. Look for
`Staging validation and cleanup passed.` The runner creates a uniquely
named event, ends and deletes that event on exit, then signs out. If the
process is killed or the network fails, check My Events for the exact
`Benchmark <run-id>` printed at startup and remove it if necessary.

Review smoke latency and remaining bandwidth before each 30-minute run:

```sh
python3 performance/run.py expected --target render --state fresh
python3 performance/run.py expected --target render --state mid
python3 performance/run.py expected --target render --state late
```

The 90 judges sign in individually. The 15 organizer clients share a temporary
owner session and check it instead of repeating password logins. The password
stays in the parent process. Session and judge codes live in a private temporary
directory during the load. Setup uses the deployed assignment API for 0, 132
or 237 prior batches, so project combinations can differ from local fixtures.
Setup and validation are outside the timed window.

After a successful run, find HTTP latency, request counts and body sizes in
`performance/results/<run-id>/report.md`. Use the timestamps in
`validated.json` to correlate requests with service logs and available metrics.
Capture API utilization for the run window where charts are available.
Record the deployed revision separately. Run stress and endurance locally.

### Full-event rehearsal

Use the same gradual arrivals and practice round as the
[event-day rehearsal](#event-day-rehearsal), then continue through the last
available five-project batch. From the repository root on macOS, run

```sh
caffeinate -i python3 performance/run.py full-event --target render
```

Allow up to 2 hours 12 minutes plus setup and cleanup. Check staging bandwidth
first and keep the laptop open and connected. The 12-minute opening is followed
by up to two hours of live judging at 3–5 minutes per project. The runner prints
progress every 30 submissions. A judge waiting for projects is normal while
other judges have active batches.

The organizer stops the workload when the dashboard shows no active batches,
no pending visits and no judge eligible for another batch. A fresh dashboard
read must confirm the outcome. Hitting the time limit without seeing the finish
fails validation. The same is true if work runs out early.

A successful run requires 264 submitted batches, 1,320 reviews and 1,584 points.
The runner checks each judge's submission count, each project's points and
review count, and unique judge–project pairs against the simulated ballots.
The four remaining slots cannot form a five-project batch. Review the tables
below four reviews in the terminal or `report.md` before assessing coverage.
The report shows actual elapsed minutes and how many judges submitted.
On Render, look for `Staging validation and cleanup passed.`

If the organizer monitoring completion disconnects, polling can continue
after all 264 batches have been submitted. Before interrupting the runner,
export the spreadsheet from the organizer dashboard. Check the terminal for
`Removed Benchmark <run-id>` to confirm cleanup. Compare the Judge Dispatch
rows with the ballots in `workflow.json` if automatic verification did not
finish. Record that comparison separately from a runner pass.

For an isolated local test with accelerated timing, run
`python3 performance/run.py full-event --profile accelerated`. This uses the
shortened opening and 5–10 second visits with a 335-second total limit.

### Event-day rehearsal

Run this from the repository root in a Mac terminal with the laptop open.
Allow about 45 minutes, including setup and cleanup. Check remaining staging
bandwidth before starting. The benchmark uses the existing deployed API.

```sh
caffeinate -i python3 performance/run.py event-day --target render
```

The 42-minute schedule is a planning assumption. Adjust it if the actual
check-in process changes.

| Time | Simulated activity |
| --- | --- |
| 0–10 min | One organizer checks in 90 judges individually and assigns their building. Each judge signs in after check-in. The other 14 organizers monitor practice. |
| 0–12 min | Judges practice for about 30–60 seconds, mark practice complete, then keep polling every five seconds. |
| Around minute 12 | The organizer closes practice, verifies all 90 completions and starts live judging. Judges detect the change through their own polls. |
| First live minute | Judges press the first assignment button at staggered times when eligible. Some will wait for available projects. |
| Remaining live session | All 15 organizers monitor the event. Judges spend 3–5 minutes per project, save notes and outcomes, submit rankings and request more work. |

Locust starts all clients together, so its high spawn-rate warning is expected.
Check `report.md` for the measured login spread, distinct judges reaching live,
first requests and HTTP p95s. A judge waiting for eligibility may first request
a batch after the opening minute. `validated.json` requires all 90 check-ins,
logins and practice completions, all judges reaching live, zero HTTP failures,
at least one live submission, reconciled scores and successful staging cleanup.
Check latency separately. Validation alone does not establish capacity.

For a local workflow check, use `python3 performance/run.py event-day --profile accelerated`.
This compresses the timed window to 125 seconds with 20 seconds of check-in,
live start around second 35, a six-second initial request window and 5–10 seconds
per project. Render uses the full schedule.

### Two-minute opening check

From the repository root on macOS, run:

```sh
caffeinate -i python3 performance/run.py opening --target render
```

Omit `caffeinate -i` on other platforms. Omit `--target render` to test the
local API with Docker. Setup, draining pending requests and cleanup are
outside the 120-second load window. Keep the laptop open. On staging, leave
five minutes between login waves to avoid the shared IP sign-in limit.

To check consistency after deploying the API, run three trials with one
organizer sign-in. Allow about 13 minutes. Each trial creates a fresh event,
saves a separate report and removes its own event. Login waves are spaced
at least 305 seconds apart. A validation, HTTP or cleanup error stops the
series. Latency misses are reported separately so you can compare all trials.

```sh
caffeinate -i python3 performance/run.py opening --target render --repeat 3
```

Locust launches 90 judges and 15 organizers in one wave. Its high spawn-rate
warning is expected. The full expected workload ramps at 10 users per second.
Each judge signs in, checks status and requests work as soon as eligible.
There is no login barrier. Judges continue 30-second status polling without
autosaves, visits or rankings. Organizers run the usual mixed workload.
The separate local `burst` test synchronizes assignments after login.

Read `performance/results/<run-id>/opening.md` even if HTTP failures prevent
validation. Compare the judge login and batch request rows separately. The
dispatch spread measures client login start times. Batch latency includes
waiting responses. A judge who sees no available work can wait without a POST.
Look for 90 successful judge logins, 15 organizer checks, zero failures,
66 active batches and 24 waiting judges. Check the batch p95 target of
under five seconds separately from correctness. Only proceed to the full
rehearsal after both checks pass.

### API timing logs on staging

Deploy the staging API with the updated [Blueprint](../render.yaml).
Set `PERF_ENABLED=1` and leave `PERF_TIMINGS` unset. Check the API startup
log for `Performance logging enabled: judging_perf (stdout)`. Filter the
API logs for `judging_perf` during the smoke run. Save the JSON lines for
the time window in `validated.json`. Set `PERF_ENABLED=0` to disable logging.

Each record includes a handler name, HTTP status and Unix completion time
(`at`). The timing records omit paths, bodies, credentials and SQL text.
Health probes and root requests are excluded. Compare Locust latency with
`request_ms` (backend elapsed time) and `response_start_ms` (until the API
starts its response). The API timer excludes the frontend and network trip.

For judge logins compare `login_limit_ms` (attempt accounting through commit),
`login_event_ms` (event lookup with a shared lock) and `login_judge_ms`
(judge lookup with an exclusive row lock). The first two stages can each
include connection checkout. These durations do not isolate lock waits.
For new assignments compare `team_summary_ms`, `history_query_sql_ms`,
`lock_held_ms` and `sql_count`. A zero history query time is expected when
the eligible teams have never been assigned.

Look for `checkout_ms` (including pool pre-ping), `sql_ms`, `sql_count`,
`lock_query_ms`, `lock_held_ms`, `rebuild_ms`, `eligibility_ms` and
`selector_ms` where applicable. Stages overlap. The lock query includes
database execution and network time, so it only bounds lock wait time.

For one uninterrupted worker, divide the change in `cpu_seconds` by the
change in `at` and multiply by 100 to estimate average CPU as a percentage
of one core. Use the same PID and deployment. On Linux, `peak_rss_kib`
is the worker's peak memory since startup. These counters cover the API
process only.

### Diagnose opening assignments

Use one deployed API revision with the native selector and timing logs
enabled. Record its commit and check remaining bandwidth. Keep other
staging traffic quiet. The session check and event setup warm the services
before each measured window. Run from the repository root.

```sh
for run in 1 2 3; do
  python3 performance/run.py smoke --target render || break
done
```

Check for three successful validations and cleanups. Save the API's
`judging_perf` lines for all three runs in one text file. Timestamp prefixes
are accepted. Replace the example paths below with the export and the three
result directories printed by the runner.

```sh
backend/.venv/bin/python performance/assignment_report.py /tmp/render.log \
  performance/results/RUN1 performance/results/RUN2 performance/results/RUN3
```

The report requires four distinct successful assignments per validated
window. It groups the first completed assignment in each run separately
from the other nine. Compare the stage medians and ranges across groups.
An asterisk flags a stage median at least 25% of median lock duration.
Check whether a large stage recurs across runs before changing the code.

Each stage has elapsed time (`_ms`), worker thread CPU (`_cpu_ms`) and
SQL cursor execution time (`_sql_ms`). They overlap. Query stages include
fetching rows. The build stages process those rows in Python. The handler
timer (`assignment_ms`) includes lock acquisition and commit. The report
excludes overlapping parent stages such as `availability_ms` and
`prepare_ms` from the breakdown. Commit time includes connection return.
Low thread CPU during a long stage can reflect database waits, scheduling
or other delays. These counters alone cannot establish CPU throttling.

## Local setup

Run from the repository root on macOS or Linux with Docker Compose running,
ports 5433 and 8001 free, and the [backend virtual environment and native
selector](../docs/setup.md) built.

```sh
python3 performance/run.py smoke
```

The runner uses the backend interpreter, creates a separate Locust environment
in `performance/.venv`, and installs the pinned Locust release. The first run
requires access to PyPI and the PostgreSQL 17 Docker image.

## Python versus C++ batch selection

After [building the Release extension](../docs/setup.md#batch-selector), run
from the repository root. This benchmark runs entirely in memory.

```sh
backend/.venv/bin/python performance/benchmark_selector.py --rounds 5 --seed 42 --output performance/results/selector.json
```

The script prints the total time for each replay and the ratio of median
totals. The optional JSON file records per-call nanoseconds, input sizes,
and platform details. See the [results and scope](../docs/performance.md#python-versus-c-batch-selection).

### Compare assignment HTTP latency

Use `--selector python` for the reference implementation and `--selector native`
for the compiled extension (default). Run the same workload with both
selectors, one at a time. Each run starts a new server and database.
The server logs the selected module at startup. The local Python comparison
requires `REQUIRE_NATIVE_SELECTOR` to be unset. The baseline and check
commands still require native code.

```sh
for impl in python native native python python native; do
  python3 performance/run.py burst --selector "$impl" || break
done
for impl in python native; do
  python3 performance/run.py expected --profile accelerated --duration 240 --selector "$impl" || break
done
```

Compare the `Acquire batch` row in each report for client latency, including
valid waiting responses. The server's `assign / selector_ms` row covers
only requests that select a batch. Use `assign / lock_held_ms` to see how
long the assignment holds the event lock. Reports group runs by selector.

## Local measurements

Run a short check from the repository root. Use `check` to run backend tests
including the full rehearsal in a separate, disposable database.

```sh
python3 performance/run.py check
python3 performance/run.py expected --duration 60
python3 performance/run.py light --profile accelerated --duration 60 --state mid
python3 performance/run.py moderate --profile accelerated --duration 60 --state late --target frontend
python3 performance/run.py burst --target frontend
```

The default `backend` target sends requests straight to FastAPI. The `frontend`
target requires Node and installed frontend dependencies (`cd frontend && npm ci`).
It builds a temporary production copy of Next.js with the benchmark API origin
and tests its HTTP rewrites on loopback port 3001. Browser rendering is outside
the test. The runner leaves the development build and database alone.

Use `--state fresh` (default), `mid`, or `late` to start with 0, 132, or 237
submitted batches. Before measurement, the seeder replays a fixed rotation
through the organizer assignment and submission routes. It substitutes only
the selection order during setup to avoid random tie breaks. The routes
validate eligible teams and score rankings. The measured server runs the
native selector. Smoke and burst always start fresh.

### Full baseline

```sh
python3 performance/run.py baseline
```

Allow about ten hours on an otherwise idle machine with sleep disabled.
The command runs backend, workload, and frontend checks and builds Next.js
once. It runs smoke, light, and moderate against FastAPI, then repeats the
following three times for each request path.

- One fresh 90-judge burst.
- Three 30-minute realistic 105-user runs, one for each starting state.

All 27 runs are sequential and each gets a new database. The suite updates
`performance/results/baseline-<timestamp>.md` after each validated run. A failed
check stops the suite and preserves earlier reports. For individual runs, open
`report.md` inside the result directory. To combine selected result directories,
run `python3 performance/report.py -o performance/results/comparison.md DIR1 DIR2`.
The reporter groups matching configurations and shows medians with min–max
ranges. Keep the code and machine configuration constant throughout a suite.

### What the runner measures

- `requests.json` stores final Locust counts, response body bytes, throughput,
  and endpoint p50/p95/p99. Locust rounds latency buckets. Server timings
  exclude readiness, fixture generation, and final validation via the time
  window in `validated.json`.
- `timings.jsonl` records per-request stages by handler name. The benchmark
  server sets `PERF_ENABLED=1` and `PERF_TIMINGS` to a private local output
  path. Normal startup leaves instrumentation off. Records omit request paths,
  headers, SQL text, parameters, and judging content.
- `checkout_ms` includes pool pre-ping. `lock_query_ms` measures the complete
  event row lock query including any wait. `lock_held_ms` measures from query
  completion to connection return after commit. `commit_ms` includes returning
  the connection. SQL overlaps reconstruction and flush. Do not add stages.
- `resources.jsonl` samples process CPU and resident memory, Docker CPU and
  memory, database connections, active sessions, lock waiters, and the oldest
  observed wait every five seconds. Short waits can fall between samples.
  CPU uses 100% per logical core. The local runs have no hosting resource caps.
- `postgres.json` lists the 25 statement IDs with the most cumulative execution
  time after resetting statistics in the isolated database. `config.json` records
  the revision, working tree status, host, seed, target, and workload.

## Choose a workload

Run one scenario at a time. The timer includes ramp-up. Most scenarios
start ten clients per second. The opening, event-day and full-event checks start all clients together. Setup, final validation, and cleanup are outside the timer.

| Scenario | Judges | Organizers | Default duration |
| --- | ---: | ---: | ---: |
| `smoke` | 4 | 1 | 2 min |
| `light` | 21 | 4 | 10 min |
| `moderate` | 43 | 7 | 10 min |
| `opening` | 90 | 15 | 2 min |
| `event-day` | 90 | 15 | 42 min |
| `full-event` | 90 | 15 | Up to 132 min |
| `expected` | 90 | 15 | 30 min |
| `dashboard-1` | 90 | 1 | 30 min |
| `dashboard-15` | 90 | 15 | 30 min |
| `double` | 180 | 30 | 15 min |
| `stress` | 429 | 71 | 10 min |
| `burst` | 90 | 0 | 1 min |
| `endurance` | 90 | 15 | 3 hours |

To isolate the cost of dashboard polling, run these sequentially. Both use
the same realistic judge profile. Organizers sign in and only poll the
dashboard, waiting five seconds between requests. The `expected` workload
also includes other organizer activity.

```sh
python3 performance/run.py dashboard-1 --state late --seed 42
python3 performance/run.py dashboard-15 --state late --seed 42
```

Compare the two reports for dashboard request rate, API CPU, database
checkout time, and judge and dashboard p95. Organizer login and ramp-up
also differ, so check steady-state samples before attributing a spike to polling.

```sh
python3 performance/run.py expected
python3 performance/run.py expected --profile accelerated --duration 300 --seed 42
python3 performance/run.py burst
```

The default realistic profile allows 180–300 seconds per project. Accelerated
runs allow 5–10 seconds. Compare like profiles only. The optional duration
override is in seconds (minimum 60). The random seed controls per-judge
evaluation times and rankings. Server tie-breaking and request order can vary.
Smoke, burst and opening have fixed timing. Event-day and full-event timing is fixed for each profile.

## How the simulation works

Live judge workloads default to `--polling 30s` for all live judge states.
The previous `--polling adaptive` control waits 30 seconds while evaluating,
closed or finished and 10 seconds otherwise. Both measure from the response.
Writes return an updated view and reset the timer. The next visit or notes
deadline can fire sooner. Organizer timing and the post-submit cooldown are unchanged.

For the December 31 control use
`python3 performance/run.py expected --target render --state fresh --polling fixed`.
This reproduces five-second status polling independent of saves. Compare
with the same command using `--polling 30s` on the same deployment.
Check `config.json` for the polling policy. Locust drives HTTP directly,
so verify the live browser behavior separately with Playwright.

Each visit includes one notes edit halfway through, saved after a 700 ms debounce,
then a separate visit confirmation. Saves use the last acknowledged version.
After five visits the judge ranks three projects, submits, and immediately
prefetches eligible work. The next evaluation waits for the ten-second cooldown.
Judges without work continue polling and request a batch when ready. Judges
at their workload limit continue watching their status until the timer ends.

For every 15 organizers, eight monitor the dashboard, three also check the log,
two alternate between the team and judge lists, and two alternate between
rankings and individual judge views. Rankings use dashboard data as in the UI.
The first dashboard read and the final validation always request fresh data.
Subsequent live dashboard polls use `?poll=true`. Each worker shares a
snapshot for up to two seconds after building it. Successful event writes
invalidate that worker's snapshot. Manual refreshes bypass sharing. Count
dashboard records with `rebuild_ms` to measure builds and compare
`sql_count` on judge reads with `active_view_ms` to measure active reads.

Idle judge status polls share a separate five-second availability snapshot
per worker, event, building and review target. Event writes invalidate it
except for notes-only draft saves.
Judge history stays private to each request. Assignments and submissions
always use fresh data. In `judge_view` timings, sum `availability_cache_reads`
and subtract `availability_cache_rebuilds` (missing values count as zero)
to count hits. Compare `availability_rebuild_ms`, `sql_count` and request
latency alongside the hit rate.

The dashboard and log refresh every five seconds. Individual views refresh
every four seconds. At most two organizer password checks run concurrently
to limit local memory use during sign-in.

The burst authenticates all 90 judges before releasing them together for one
assignment request each. No visits are saved. With 331 projects and exclusive
initial reservations, expect 66 assigned batches and 24 waiting judges.

Double and stress grow the roster while keeping the same 331 projects.
Stress stages judge sessions before Locust starts. It checks for HTTP 429
after every 180 sign-ins and waits 301 seconds before continuing. Allow
about ten additional minutes for these two login windows. Organizer login
remains part of the timed workload.

## Reading results

Compare the seven endpoint p95s with the [event-day targets](PLAN.md#event-day-acceptance-targets).
Check scoring integrity, recovery and the failure rate separately. The full-event
runner validates the workflow and reports latency. It does not enforce these
latency thresholds or accept failed reads just because the failure rate is low.

Each run gets its own directory under `performance/results/`.

| File | What to check |
| --- | --- |
| `config.json` | Workload, target, polling policy and seed |
| `*_stats_history.csv`, `*_failures.csv` | Throughput, user counts and failure timestamps |
| `requests.json` | Final endpoint counts and latency percentiles. The aggregate already includes all endpoints. |
| `workflow.json` | Judge activity and, for full events, the ballots and finish signal |
| `validated.json`, `report.md` | Validated time window and generated report for successful runs |

For all scenarios except smoke, `workflow.json`
records final request counts, assignment responses by status, acknowledged
submissions, the last status observed per judge (grouped by status), completed
waits in seconds, and the count still waiting when
the timer expired. Waits start when a judge observes unavailable work and
end on assignment. This includes judges who see too few eligible teams to
start another batch. The burst report includes the elapsed time between
the first and last client starting a batch request, in milliseconds. These
measurements are separate from HTTP latency. The last CSV sample
can precede shutdown, so use the workflow report for exact counts.

The runner checks dashboard totals after Locust drains in-flight requests.
An unfinished batch at a timed cutoff is valid. Each submitted batch must
account for five reviews and six points. A full event can fit 264 whole
batches, leaving four of the 1,324 review slots unused. Only `full-event` requires all 264 batches to be submitted.

## Smoke test checks

1. Start PostgreSQL 17 on loopback port 5433 with temporary in-memory storage,
   enable and query `pg_stat_statements`, and migrate to Alembic head.
2. Seed one building, 331 projects, 90 checked-in judges, and 15 organizer
   accounts. Issue codes through the API and start live judging. The event
   targets four reviews per project and allows five batches per judge.
3. Start one Uvicorn worker on loopback port 8001. The test sets a 15-second
   keep-alive timeout so idle connections can span five-second polling intervals.
4. Run four judges and one organizer for two minutes against FastAPI. Judges
   save a visit and notes on each of the first five status checks, rank three
   projects, submit once, then continue polling. The organizer polls the dashboard.
5. Check Locust request counts and failures, then use a separate organizer
   session to verify four distinct judges submitted one batch each, 20 reviews,
   24 points, no pending reviews, and no active batches.

The command exits nonzero on failure. Inspect the CSV files under
`performance/results/<UTC timestamp>-<random suffix>/` for request statistics,
history, failures, and exceptions. A successful smoke run validates the workflow.
Use longer workloads with more users before drawing conclusions about capacity.

## Isolation and cleanup

Each local invocation uses a unique Compose project, fresh credentials, and a private
temporary directory for the login manifest. The runner explicitly supplies its
own database URL. The seeder rejects other database targets and existing events.
The runner stops its server and removes its Compose project on normal exit or
failure. After a forced kill, check `docker compose ls` for the matching
`judging-perf-<run ID>` project before starting again. No development database
reset is required.

Run all offline checks with `performance/.venv/bin/python -m unittest discover -s performance`.
Using `python3` without Locust skips the simulated judge tests.
