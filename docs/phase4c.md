# Phase 4C · Assignment, submission, and waiting judges

[Performance plan](../performance/PLAN.md) · [Earlier optimizations](phase4.md) · [Detailed measurements](phase4c-measurements.csv)

## Late-event results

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

## Opening burst

All 90 judges sent one request after signing in. Both runs assigned 66
batches and returned 24 waiting responses, with zero failures across 180
requests each. Median assignment latency stayed at 510 ms. Assignment p95
fell from 900 to 800 ms, within the provisional five-second target.

At p95, time holding the event lock fell from 16.6 to 11.5 ms. Connection
checkout rose from 255 to 273 ms and the event lock query rose from 154 to
165 ms. These percentiles describe different requests and cannot be added.

## What changed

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

## Reproduction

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

## Correctness

All 66 backend tests passed, including the full event rehearsal. All 20
workload tests passed. The new regression test compares readiness with the
dashboard, checks that an excused absence stays in the overlap history,
excludes an abandoned batch, and retries a submission. It fails if the judge
routes try to reconstruct the full event. The existing rollback test now
injects a failure at the new response construction point after flushing
reservations.
