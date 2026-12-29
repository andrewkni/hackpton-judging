# Local performance checks

[Performance plan and targets](../performance/PLAN.md) · [Polling and drafts](phase4.md) · [Assignment and submission](phase4c.md)

See the [workload guide](../performance/README.md) for commands, timing profiles,
and result files. These checks exercise one local FastAPI worker with the native
selector and PostgreSQL 17. Locust runs on the same machine. The frontend target includes the Next.js proxy. Browser rendering and hosted
network latency are outside these measurements.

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

## Opening assignment burst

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

Stage percentiles cannot be added together. Use the [full baseline](../performance/README.md#full-baseline)
to compare matched workloads and evaluate the provisional targets.
