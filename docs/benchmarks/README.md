# Benchmark history

[Current results](../performance.md) · [Plan](../../performance/PLAN.md) · [Workload guide](../../performance/README.md)

These reports record the measurements and recommendations at each phase.
For the current priorities, see the performance plan.

- [Phase 2 simulations](#phase-2-verification)
- [Phase 3 instrumentation](#phase-3-verification)
- [Phases 4A and 4B](#polling-and-drafts)
- [Phase 4C](#assignment-and-submission)

## Phase 2 verification

On December 29, 2026, a five-minute accelerated run with 90 judges and 15
organizers completed 9,066 requests with zero HTTP failures. Judges acknowledged
1,320 notes saves and 1,320 visits. The final dashboard confirmed 264 submitted
batches, 1,320 reviews, 1,584 points, and no active batches. Four review slots
remained because a batch requires five projects. All 90 judges continued polling
with no further complete batch available.

| Request | Count | p95 |
| --- | ---: | ---: |
| Judge status | 4,701 | 1.8 s |
| Organizer dashboard | 720 | 3.0 s |
| Request batch | 426 | 2.9 s |
| Autosave notes | 1,320 | 2.8 s |
| Save visit | 1,320 | 2.9 s |
| Submit ranking | 264 | 2.9 s |

The batch endpoint returned 264 assignments, 160 temporary waits, and two
responses with too few eligible projects. The table includes all three outcomes.

These timings describe a single run with 5–10 seconds per project and seed 42.
Use the 30-minute realistic profile with 3–5 minutes per project for the next
baseline. Measure lock waits and event reconstruction time alongside client
latency before choosing an optimization.

### Opening assignment burst

In a separate fresh event, all 90 judges signed in before the first batch
request. Locust started the 90 assignment requests within 13.4 ms. The API
returned 66 five-project batches and 24 waiting responses, matching the initial
reservation limit. There were no failed requests. Assignment p95 was 1.4 s
against the provisional 5 s burst target.

## Phase 3 verification

These one-minute checks on December 29, 2026 used a single Uvicorn worker,
the native selector, PostgreSQL 17, and seed 42. Each used a separate database.
The frontend target includes production Next.js HTTP rewrites. Workload size
and starting state differ across runs, so these results cannot isolate proxy
overhead or establish event capacity.

| Check | Target | Prior submissions | Requests | Failures | Overall p95 |
| --- | --- | ---: | ---: | ---: | ---: |
| 25 users, accelerated | FastAPI | 132 | 663 | 0 | 140 ms |
| 50 users, accelerated | Next.js | 237 | 1,018 | 0 | 240 ms |
| 90-judge assignment burst | Next.js | 0 | 180 | 0 | 1,300 ms |
| 105 users, realistic opening minute | FastAPI | 0 | 1,411 | 0 | 110 ms |

The realistic run ended before the first 3–5 minute evaluation could finish.
It covers the opening ramp, sign-in, assignment, and polling. The mid-event run added 21 submitted batches. The late-event run added all
27 remaining complete batches. The burst included 90 logins followed by 90
assignment requests, producing 66 batches and 24 waiting responses.

### What to investigate in the full baseline

1. **Connection checkout and event locking during bursts.** In the Next.js burst,
   assignment p95 was 1,300 ms. Pool checkout p95 was 396 ms and the event lock
   query p95 was 239 ms. Checkout includes connection checks. The lock query
   includes SQL and network time, so its duration is an upper bound on lock wait.
2. **Repeated event reconstruction.** In the late-event run, 512 judge status
   requests spent 26.4 cumulative seconds rebuilding event state out of 41.9
   cumulative server seconds. These totals include overlapping requests.
3. **Selector runtime.** The 66 native calls in the burst took 10.1 ms combined.
   Recheck under longer workloads before spending time optimizing the selector.

Stage percentiles cannot be added together. Use the [full baseline](../../performance/README.md#full-baseline)
to compare matched workloads and evaluate the provisional targets.

## Polling and drafts

Phases 4A and 4B · [Detailed measurements](phase4-measurements.csv)

### Results

All three runs completed the remaining 27 batches with zero request failures.
Each saved 135 notes and 135 visits, ending with 264 submitted batches,
1,320 scored reviews, 1,584 points, and no pending reviews or active batches.
All 43 judges reached `insufficient_teams` because four remaining review
slots cannot fill a five-project batch.

Client latency in milliseconds. Each cell shows **median / p95**. The last
column compares the combined p95 with the baseline. Negative values mean
lower latency. Locust rounds response times into buckets.

| Request | Baseline | 4A | 4A + 4B | p95 change |
| --- | ---: | ---: | ---: | ---: |
| Judge status | 74 / 170 | 43 / 150 | 43 / 150 | -11.8% |
| Autosave notes | 80 / 240 | 67 / 170 | 16 / 75 | -68.8% |
| Save visit | 74 / 230 | 70 / 250 | 16 / 81 | -64.8% |
| Submit ranking | 100 / 170 | 77 / 200 | 47 / 120 | -29.4% |
| Acquire batch | 160 / 390 | 200 / 460 | 190 / 410 | +5.1% |
| Dashboard | 110 / 190 | 120 / 200 | 110 / 170 | -10.5% |
| Aggregated | 85 / 230 | 65 / 250 | 40 / 180 | -21.7% |

| Run metric | Baseline | 4A | 4A + 4B |
| --- | ---: | ---: | ---: |
| Requests | 1016 | 1011 | 1020 |
| Failures | 0 | 0 | 0 |
| Average API CPU (%) | 62.1 | 55.3 | 41.7 |
| Peak API memory (MiB) | 374.0 | 372.6 | 372.1 |
| Judge status rebuilds | 512 | 316 | 326 |
| Draft rebuilds | 270 | 270 | 0 |
| Draft event lock held p95 (ms) | 129.6 | 95.7 | 47.6 |

#### Where time changed

These are server request durations in milliseconds, split by the work performed.
Each cell shows **median / p95** and the number of requests in parentheses.

| Operation | Baseline | 4A | 4A + 4B |
| --- | ---: | ---: | ---: |
| Poll with active batch | 71.7 / 186.1 (189) | 12.6 / 57.7 (191) | 12.2 / 62.0 (189) |
| Poll without active batch | 73.6 / 163.4 (323) | 64.1 / 159.8 (316) | 60.6 / 158.6 (326) |
| Save draft | 72.3 / 210.4 (270) | 66.2 / 192.9 (270) | 14.0 / 79.2 (270) |

In this fixture, all judges remained checked in and below their workload
limit. Polls without an active batch ran the eligibility check, so its
timing marker distinguishes them in the original trace. The new trace also
marks active responses with `active_view_ms`.

**4A helped active judges most.** The 326 polls without a batch in the final
run still rebuilt the event. Those polls now issue five SQL statements
instead of four. They account for most of the remaining judge-status latency.

**4B eliminated all 270 full event reconstructions during saves.** Comparing
4A alone with both changes, notes p95 fell from 170 to 75 ms and visit p95
from 250 to 81 ms. Draft lock duration measures time after the event lock
query through connection return. The combined run used a shared event lock.

**Regressions to check.** Overall p95 rose from 230 to 250 ms after 4A alone.
After both changes, batch acquisition p95 was still 20 ms above baseline.
The baseline had 59 requests and the combined run had 60, including 27
assignments in each. The remaining requests returned waiting or insufficient
teams. This is one short run per stage. Repeat matched trials before attributing
the difference to the code or extrapolating to a full event.

### What changed

**4A — Polling.** When a judge has an active batch, both portals fetch that
batch, its visits and the five project locations. A count of earlier submitted
batches preserves the displayed batch number. Judges without a batch still
use the full eligibility calculation after one additional lookup.

**4B — Draft writes.** Notes, rankings and visit confirmations return the
active batch directly. Drafts take a shared event lock followed by an exclusive
batch lock before checking the version. Different batches can save concurrently.
An assignment, final submission, abandonment or event closure still takes an
exclusive event lock. The selector, scoring rules and API response shapes are
unchanged.

### How to reproduce

Run once per revision from the repository root with Docker running and the
native selector built.

```sh
python3 performance/run.py moderate --state late --profile accelerated --duration 60 --seed 42
```

On December 29, 2026 we used one FastAPI worker, PostgreSQL 17, and local
Locust on the same 14-core Apple silicon machine with 24 GiB of RAM. Each
run started from a newly seeded event with 331 projects, 237 submitted
batches, 43 simulated judges and seven organizers. The 60 seconds include
ramp-up. Judges evaluated a project every 5–10 seconds. No Next.js proxy
or browser rendering was involved.

| Stage | Source | Run ID |
| --- | --- | --- |
| Baseline | `8360925` | `20261229-164601-bc3fc637` |
| 4A | Baseline plus active polling change | `20261229-164824-e7c30004` |
| 4A + 4B | Both changes | `20261229-165111-92c45f9d` |

The two modified working tree measurements share a Git revision. Keep
their run IDs separate when comparing results. The CSV preserves the three
columns individually. Blank cells mean no samples. HTTP response sizes count
body bytes, server stage durations use milliseconds, SQL counts are unitless,
and CPU uses 100% per logical core. Server stages can overlap.

### Correctness checks

The 65 backend tests passed, including the full event rehearsal and concurrent
reservation, submission, and correction tests. The 20 workload tests also passed.

- The active response matched the original assignment on the second batch
  in both portals. The test disallows full event reconstruction during polls
  and organizer draft saves, checks pause and closure, and rejects a late edit.
- A barrier after flush verified that two separate draft transactions can both
  reach response construction before either commits.
- Two concurrent edits at the same version produced one success and one HTTP
  409. Both portals returned the winning draft and version.

## Assignment and submission

Phase 4C · [Detailed measurements](phase4c-measurements.csv)

### Late-event results

The 50-user accelerated workload started with 237 submitted batches. Both
runs completed the remaining 27, recorded 135 visit confirmations and 135
note saves, and validated 1,320 reviews and 1,584 points. All 1,020 requests
succeeded in each run. The client latency columns show **median / p95** in ms.

| Request | Before | After | p95 reduction |
| --- | ---: | ---: | ---: |
| Acquire batch | 190 / 410 | 27 / 69 | 83% |
| Submit ranking | 47 / 120 | 20 / 72 | 40% |
| Judge status | 43 / 150 | 16 / 73 | 51% |
| Save visit | 16 / 81 | 16 / 65 | 20% |
| Autosave notes | 16 / 75 | 15 / 60 | 20% |
| Dashboard | 110 / 170 | 93 / 130 | 24% |
| All requests | 40 / 180 | 18 / 95 | 47% |

Batch acquisition includes both successful assignments and requests without
enough eligible projects. There were 60 requests before and 59 after, with
27 assignments in each run. Server p95 for a judge polling **without an active
batch** fell from 158.6 ms (326 requests) to 79.1 ms (328 requests).
Average API CPU fell from 41.7% to 21.0% of one core.

| Server measurement at p95 | Before | After |
| --- | ---: | ---: |
| Assignment event lock held | 140.3 ms | 17.4 ms |
| Assignment lock query | 308.9 ms | 52.9 ms |
| Assignment SQL statement count | 6 | 9 |
| Submission event lock held | 104.7 ms | 42.7 ms |
| Submission lock query | 5.5 ms | 15.6 ms |

**Tradeoffs.** Assignment issued more, smaller queries. The submission lock
query got slower even as the time holding the lock fell. This metric includes
SQL execution and network latency, so it cannot establish the exact time
spent waiting. Recheck both costs under sustained load. The dashboard code
did not change. Its timing includes the effects of other concurrent requests.

### Opening burst

All 90 judges sent one request after signing in. Both runs assigned 66
batches and returned 24 waiting responses, with zero failures across 180
requests each. Median assignment latency stayed at 510 ms. Assignment p95
fell from 900 to 800 ms, within the provisional five-second target.

At p95, time holding the event lock fell from 16.6 to 11.5 ms. Connection
checkout rose from 255 to 273 ms and the event lock query rose from 154 to
165 ms. These percentiles describe different requests and cannot be added.

### What changed in 4C

Assignment and submission still hold the exclusive event lock. The change
reduces the data read and processed while that lock is held. Waiting judges
use the same availability calculation without acquiring a write lock.

- The API looks up the judge's batch states. When an eligibility check is
  needed, PostgreSQL returns one summary per active team in the judge's building.
  This includes held reservations, occupied review slots, submitted and pending
  counts, and whether the judge already visited the project.
- The judge and dashboard paths share the rules for readiness, workload,
  and review limits. The dashboard still loads full event data.
- Only a new assignment needs selection history. The query keeps eligible
  projects in non-abandoned batches. Groups with fewer than two eligible
  projects cannot contribute a pair to the overlap score.
- An identical submission retry checks the stored ballot. The organizer
  receives the requested batch, even if the judge has started another one.
  Version checks, score calculation and the native selector are unchanged.

### Reproduction

Run each command from the repository root on a separate fresh database.
The runner provisions and removes the database automatically.

```sh
python3 performance/run.py check
performance/.venv/bin/python -m unittest discover -s performance
python3 performance/run.py moderate --state late --profile accelerated --duration 60 --seed 42
python3 performance/run.py burst
```

Both workloads used local FastAPI with one worker, PostgreSQL 17, the native
selector, and a 331-project event on December 29, 2026. The late-event
comparison uses the recorded Phase 4B result that became revision `4818793`.
The burst baseline was measured directly on that revision. These are single
60-second checks per configuration. They cover a compressed end of judging
and a synchronized opening. A repeated 30-minute realistic comparison is still pending.

| Local run IDs | Before | After |
| --- | --- | --- |
| Late event | `20261229-165111-92c45f9d` | `20261229-170022-ece9580e` |
| Opening burst | `20261229-165757-03d82c57` | `20261229-170138-48f0072f` |

The CSV contains endpoint counts, response bytes, throughput, p50/p95/p99,
resource samples summarized by mean and peak, and server stage statistics.
Times are in milliseconds unless marked otherwise. CPU uses 100% per logical
core. Empty cells indicate a metric without samples.

### Correctness

All 66 backend tests passed, including the full event rehearsal. All 20
workload tests passed. The new regression test compares readiness with the
dashboard, checks that an excused absence stays in the overlap history,
excludes an abandoned batch, and retries a submission. It fails if the judge
routes try to reconstruct the full event. The existing rollback test now
injects a failure at the new response construction point after flushing
reservations.
