# Judging performance plan

**Phase 4A through 4C are implemented.** See the early results for
[polling and drafts](../docs/phase4.md) and [assignment and submission](../docs/phase4c.md). The [full baseline](README.md#full-baseline) remains open.
Use revision `8360925` for the pre-optimization comparison.

The reference event has 331 projects in one building, 90 judges, and 15
organizers. Each project needs four reviews. With five projects per batch,
264 complete batches cover 1,320 of the 1,324 requested reviews. Track the
four remaining slots separately from lost submissions.

[Run the workloads](README.md) · [Read the measurements](../docs/performance.md)

## Phase 1 — Local benchmark infrastructure · Complete

- [x] Provision disposable PostgreSQL 17 storage and enable `pg_stat_statements`.
- [x] Apply migrations, seed the reference event, and issue private credentials.
- [x] Verify the native selector and run a two-minute smoke test against one
  FastAPI worker. Check four submitted batches, 20 reviews, and 24 points.

## Phase 2 — Judge and organizer simulations · Complete

- [x] Model sign-in, polling, note autosaves, visit confirmations, rankings,
  batch prefetch, and organizer navigation.
- [x] Provide eight scenarios with realistic and accelerated timing where applicable.
- [x] Verify a five-minute accelerated event and a synchronized 90-judge burst.
  The event completed 264 batches. The burst assigned 66 batches and left
  24 judges waiting, as expected before any projects were released.

## Phase 3 — Instrumentation and realistic baseline · In progress

- [x] Add opt-in timings for connection checkout, event lock waits, SQL calls,
  event reconstruction, candidate preparation, C++ selection, and commit.
  Keep credentials and judging content out of logs.
- [x] Sample CPU, memory, database connections, and lock waits every five seconds.
  Record the commit, hardware, worker count, selector, seed, and timing profile.
- [x] Add reproducible starting states with 0, 132, and 237 submitted batches.
  Support direct FastAPI requests and requests through a production Next.js build.
- [x] Run the correctness suite and full rehearsal. Verify measurements with
  short light, moderate, burst, and expected-load runs.
- [ ] Run smoke, light, and moderate at their default durations. Repeat the burst and 30-minute realistic expected load
  three times per configuration. Start each run from equivalent data.
- [ ] Publish median results and run-to-run variation for endpoint p50, p95,
  p99, throughput, failures, bandwidth, resource use, and time waiting for work.
  Rank bottlenecks by measured impact and review the targets below.

### Provisional targets

| Metric | Target |
| --- | ---: |
| Judge status p95 | <250 ms |
| Dashboard p95 | <500 ms |
| Note and visit saves p95 | <300 ms |
| Batch assignment p95 | <1 s |
| Ranking submission p95 | <500 ms |
| Opening burst assignment p95 | <5 s |
| Unexpected request failures | <0.1% |
| Lost submissions or invalid assignments | 0 |
| Sustained CPU / memory use | <70% / <80% of allocated capacity |

Apply latency targets to realistic expected load except for the opening burst.
Report accelerated runs separately. A valid waiting response counts as a
successful request. Measure how long the judge waits for work independently.

## Phase 4 — Targeted optimizations · In progress

- [x] **4A.** Load the current batch for active judge polls in both portals.
- [x] **4B.** Return draft saves without reconstructing the event. Allow concurrent
  edits to different batches and reject stale writes to the same batch.
- [ ] Compare repeated realistic runs with the original revision. Confirm that
  gains exceed normal variation and check for regressions on waiting judges.
- [x] **4C.** Shorten assignment and submission lock duration by querying
  building availability and eligible history. Verify reservations and scores.
- [ ] **4D.** Reduce repeated dashboard aggregation and eligibility work.
- [ ] **4E.** Evaluate incremental state or caching if rebuilding event data
  still dominates.
- [ ] **4F.** If polling dominates load, compare server-sent events with polling.
  Test delivery latency, reconnects, resynchronization, and fallback across workers.
- [ ] **4G.** Tune workers, connection pools, and compression using measured load.

## Phase 5 — Capacity and reliability

- [ ] Run double capacity (210 users), stress (500 users), and three-hour
  endurance (105 users). Record where latency, failures, or resource use
  first exceed the agreed targets.
- [ ] Exercise disconnects, retries, stale versions, concurrent organizer edits,
  service restarts, database interruptions, and simultaneous reconnections.
- [ ] Reconcile acknowledged submissions with stored rankings and dashboard
  totals. Check exclusive reservations, review limits, and exactly-once scoring.

## Phase 6 — Render validation and sizing

- [ ] Compare resource-limited local configurations. Take the smallest promising
  configuration to isolated Render staging and verify the native selector loads.
- [ ] Run expected load, burst, double capacity, and endurance from another
  machine. Compare results with local measurements.
- [ ] Document the least expensive configuration that meets the targets with
  headroom, including worker counts, connection limits, and measured costs.
