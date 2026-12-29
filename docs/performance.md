# Local performance checks

[Performance plan and targets](../performance/PLAN.md)

See the [workload guide](../performance/README.md) for commands, timing profiles,
and result files. These checks exercise one local FastAPI worker with the native
selector and PostgreSQL 17. Locust runs on the same machine. Browser rendering,
the Next.js proxy, and hosted network latency are outside these measurements.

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
