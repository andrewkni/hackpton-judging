# Judging performance plan

**Next up** — Repeat the [staging smoke test](README.md#render-free-staging) after deploying the eligibility change.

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
- [ ] Compare dashboard, judge status and assignment latency after the eligibility change. Check remaining bandwidth before increasing load.
- [ ] Run 105 users for 30 minutes per starting state — fresh (0 prior batches), mid (132) and late (237).
- [ ] Compare latency, failures, bandwidth and available resource metrics with local results. Recommend an event-day configuration based on measured capacity.

Revisit dashboard eligibility, shared snapshots, polling or database tuning only if staging measurements show a bottleneck.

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
