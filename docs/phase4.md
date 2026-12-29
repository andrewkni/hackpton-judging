# Phase 4A and 4B · Live judging performance

[Roadmap](../performance/PLAN.md) · [Benchmark guide](../performance/README.md) · [Detailed measurements](phase4-measurements.csv)

## Results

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

### Where time changed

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

## What changed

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

## How to reproduce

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

## Correctness checks

The 65 backend tests passed, including the full event rehearsal and concurrent
reservation, submission, and correction tests. The 20 workload tests also passed.

- The active response matched the original assignment on the second batch
  in both portals. The test disallows full event reconstruction during polls
  and organizer draft saves, checks pause and closure, and rejects a late edit.
- A barrier after flush verified that two separate draft transactions can both
  reach response construction before either commits.
- Two concurrent edits at the same version produced one success and one HTTP
  409. Both portals returned the winning draft and version.
