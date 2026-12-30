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

## Recommended order after 4C

1. **Measure the current version locally.** Complete the Phase 3 comparison.
   The first [fresh and mid-event runs](../docs/performance.md#fresh-start-at-expected-load)
   met all latency targets. At opening, 24 judges waited for a first batch
   because only 66 full batches fit at once. Review opening logistics
   separately from API latency. Finish the late mixed workload, repeats
   and opening bursts.
2. **Render staging checks complete.** Compare expected load and opening
   bursts with local results using the verified native selector and Brotli.
3. **Local dashboard comparison complete.** [One versus 15 organizers](../docs/performance.md#dashboard-polling-comparison)
   raised steady API CPU from 12.24% to 28.61% of one core. Dashboard p95
   reached 130 ms and judge status p95 reached 73 ms. Defer 4D and 4E
   pending mixed expected load and staging results. If dashboard CPU
   becomes a constraint, try sharing overlapping builds (4E) first.
4. **Choose a change only if needed.** If expected load meets the targets
   with headroom and transfer costs are acceptable, proceed to Phase 5 and
   final Render sizing. Otherwise use the Phase 4 options below independently.
   Change one thing at a time and keep gains that exceed run-to-run variation
   while preserving judging correctness and dashboard freshness.

### Evidence behind the priorities

In the [Phase 4C comparison](../docs/phase4c.md), overall request p95 fell
from 180 ms to 95 ms. The 60-second accelerated local run had 43 judges and
7 organizers. Dashboard p95 was 130 ms at 78 requests per minute. With all
15 dashboards visible, expect about 180 requests per minute. The 500 ms
target applies to realistic load, which still needs validation.

In the 60-second late-event run, dashboard responses totaled 6.87 MB and batch
log responses totaled 1.56 MB. Together they were 93.5% of measured response
body bytes. These local sizes exclude compression. Actual transfer savings
on staging still require encoded and decoded byte counts.

The second staging deploy logged `Batch selector loaded: optimizer._native`
at API startup. Browser responses for both `dashboard` and `batch-log`
included `Content-Encoding: br` (Brotli). Keep the current compression
configuration. Repeat the [staging checks](../docs/setup.md#verify-staging-performance-settings)
if the build or proxy configuration changes.

## Phase 4 — Targeted optimizations · In progress

- [x] **4A.** Load the current batch for active judge polls in both portals.
- [x] **4B.** Return draft saves without reconstructing the event. Allow concurrent
  edits to different batches and reject stale writes to the same batch.
- [ ] Compare repeated realistic runs with the original revision. Confirm that
  gains exceed normal variation and check for regressions on waiting judges.
- [x] **4C.** Shorten assignment and submission lock duration by querying
  building availability and eligible history. Verify reservations and scores.
- [ ] **4D. Within one request, optional.** If eligibility checks account for
  substantial time, compute available projects once per building. Exclude
  each judge's prior visits and stop once five projects qualify. Compare all
  judge statuses with the original results. Each poll still rebuilds the event.
- [ ] **4E. Across requests, deferred.** If extra organizers drive CPU or
  database pressure through duplicate rebuilds, try sharing one in-progress
  snapshot per event among overlapping requests. If polls rarely overlap,
  weigh a short cache lifetime against extra delay after submissions and
  corrections. Measure rebuilds avoided and time until changes appear.
  Defer stored summaries unless individual rebuilds remain too expensive.
- [ ] **4F.** Compare server-sent events with polling only if realistic runs show
  polling load is a meaningful bottleneck. Measure delivery latency, reconnects,
  resynchronization, and behavior across workers.
- [ ] **4G. Deployment tuning, conditional.** If large JSON responses arrive
  uncompressed, compare transfer savings and CPU with compression enabled.
  Tune workers or connection pools only if staging shows sustained resource
  pressure or checkout delays that hurt judge requests.

## Phase 5 — Capacity and reliability

- [ ] Run double capacity (210 users), stress (500 users), and three-hour
  endurance (105 users). Record where latency, failures, or resource use
  first exceed the agreed targets.
- [ ] Exercise disconnects, retries, stale versions, concurrent organizer edits,
  service restarts, database interruptions, and simultaneous reconnections.
- [ ] Reconcile acknowledged submissions with stored rankings and dashboard
  totals. Check exclusive reservations, review limits, and exactly-once scoring.

## Phase 6 — Render validation and sizing

- [x] Verify the selector and response compression on isolated Render staging.
- [ ] Compare resource-limited local configurations. Take the smallest promising
  configuration to staging and confirm the native selector loads when expected.
- [ ] Run expected load, burst, double capacity, and endurance from another
  machine. Compare results with local measurements.
- [ ] Document the least expensive configuration that meets the targets with
  headroom, including worker counts, connection limits, and measured costs.
