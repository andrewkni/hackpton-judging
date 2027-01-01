# Judging performance plan

**Next up** — Investigate late-event latency and test recovery from a disconnected judge before repeating the [full-event rehearsal](README.md#full-event-rehearsal).

[Workload guide](README.md) · [Local results](../docs/performance.md) · [Staging checks](../docs/setup.md#verify-staging-performance-settings)

## Progress

- [x] **Phase 1** — Set up disposable PostgreSQL, event seeding and local smoke tests.
- [x] **Phase 2** — Simulate judges and organizers, including a 90-judge opening burst.
- [x] **Phase 3** — Instrument the API and run the first local baseline with 331 projects, 90 judges and 15 organizers. Three 30-minute runs met all latency targets with zero failures across 119,939 requests.
- [x] **Phases 4A–4C** — Optimize [polling and drafts](../docs/benchmarks/README.md#polling-and-drafts), then [assignment and submission](../docs/benchmarks/README.md#assignment-and-submission).
- [x] Compare one dashboard with 15 locally. Verify the native C++ selector and Brotli compression on Render.

## Phase 6 — Render Free staging · Next

- [x] Implement the Render target with synthetic event creation and cleanup through the frontend.
- [x] [Two staging smoke tests](../docs/performance.md#render-staging-smoke-test) — 286 requests, zero failures, eight verified rankings and successful cleanup.
- [x] Add [API timing logs](README.md#api-timing-logs-on-staging) and process counters to the staging configuration.
- [x] [Measure dashboard eligibility and opening lock queries](../docs/performance.md#instrumented-staging-run) on Render Free.
- [x] Stop status checks after finding five eligible teams. Keep the full candidate list for batch assignment.
- [x] Compare HTTP latency after the eligibility change. Mean dashboard time fell from 848 to 328 ms with zero failures.
- [x] [Compare backend timings](../docs/performance.md#dashboard-eligibility-early-exit). Mean dashboard eligibility fell from 345 to 4.2 ms. Opening lock queries still reached 705 ms.
- [x] Add elapsed, SQL and thread CPU timings for assignment stages and a report for 12 opening requests.
- [x] [Compare 12 opening assignments](../docs/performance.md#opening-assignment-timings) across three runs. Team summary and reservation writes reached 62% and 27% of median lock duration.
- [x] [Compare simultaneous and staggered starts](../docs/performance.md#simultaneous-and-staggered-starts). Median lock query time fell from 443 to 1.85 ms with five-second spacing.
- [ ] Check remaining bandwidth before increasing load.
- [x] Attempt the [fresh 105-user baseline](../docs/performance.md#render-free-expected-load) on Render Free. One login timed out, latency exceeded targets and final reconciliation is unverified.
- [x] Match the live judge polling intervals in Locust and retain the fixed five-second control.
- [x] Repeat fresh with [adaptive polling](../docs/performance.md#adaptive-polling-on-render-free). Judge reads fell 69%, but two logins timed out and latency exceeded targets.
- [x] Measure [both read optimizations](../docs/performance.md#combined-read-optimizations-on-render-free). Four login timeouts preceded a separate interruption when the load generator slept.
- [x] Record the [original hosted opening](../docs/performance.md#simultaneous-sign-in-and-assignment). Correctness passed but batch request p95 was 12 seconds.
- [x] Repeat the [opening stress test](README.md#two-minute-opening-check) three times on Render Free. All three validated with 90 successful logins, 15 organizer checks, 66 active batches, 24 waiting judges and zero failures each. Login dispatch took 18–19 ms. Login p95 was 10, 12 and 12 seconds. Batch p95 was 10, 9.5 and 25 seconds, missing the five-second target in every run.
- [x] [Run the event-day rehearsal](../docs/performance.md#event-day-rehearsal-on-render-free). All 22,074 requests succeeded and 90 rankings reconciled. Assignment p95 was 5.1 seconds and submission p95 was 1.3 seconds.
- [x] [Reach the finish with manual recovery](../docs/performance.md#full-event-on-render-free-with-manual-recovery). Four failed reads prevented automated score verification.
- [ ] Verify all 264 batches in one continuous full-event run. Inspect tables below the four-review target and confirm cleanup.
- [ ] Repeat fresh without interruption. Check sign-ins, failures, validated totals, cleanup and the targets below.
- [ ] After fresh passes, run 105 users for 30 minutes each at mid (132 prior batches) and late (237).
- [ ] Compare latency, failures, bandwidth and available resource metrics with local results. Recommend an event-day configuration based on measured capacity.

If opening still misses targets, compare login stage timings with connection checkout, assignment lock waits and API CPU before changing compute.

## Phase 5 — Local capacity and reliability · After staging

- [ ] Double capacity — 210 users for 15 minutes.
- [ ] Stress — 500 users for 10 minutes.
- [ ] Endurance — 105 users for three hours.
- [ ] Exercise retries, disconnects and restarts. Reconcile rankings, reservations and scores.
- [ ] Complete the [repeated baseline](README.md#full-baseline) across both request paths and compare with revision `8360925`.

## Provisional targets

- **Expected load p95** — Judge status <250 ms, saves <300 ms, dashboard and ranking submission <500 ms, assignment <1 s. Opening burst assignment <5 s.
- **Reliability** — Unexpected failures <0.1%, zero lost submissions or invalid assignments. Track waits for available projects separately.
- **Sustained usage** — CPU <70% and memory <80% of allocated capacity.
