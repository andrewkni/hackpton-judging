# Local performance checks

[Performance plan and targets](../performance/PLAN.md) · [Polling and drafts](phase4.md) · [Assignment and submission](phase4c.md)

See the [workload guide](../performance/README.md) for commands, timing profiles,
and result files. These checks exercise one local FastAPI worker with the native
selector and PostgreSQL 17. Locust runs on the same machine. The frontend target includes the Next.js proxy. Browser rendering and hosted
network latency are outside these measurements.

## Expected load across three starting states

All three 30-minute runs passed validation with **119,939 requests and zero
HTTP failures**. Each used 331 projects, 90 judges, 15 organizers performing
mixed tasks, seed 42 and one local API worker. These are independent runs
from different starting states, with one observation per configuration.

| Metric | Fresh | Mid | Late | Target |
| --- | ---: | ---: | ---: | ---: |
| Starting submissions | 0 | 132 | 237 | — |
| New submissions | 90 | 89 | 27 | — |
| Requests | 40,472 | 40,286 | 39,181 | — |
| Judge status p95 (ms) | 43 | 49 | 69 | <250 |
| Acquire batch p95 (ms) | 52 | 60 | 68 | <1,000 |
| Autosave notes p95 (ms) | 32 | 36 | 52 | <300 |
| Save visit p95 (ms) | 32 | 38 | 56 | <300 |
| Submit ranking p95 (ms) | 41 | 52 | 78 | <500 |
| Dashboard p95 (ms) | 78 | 100 | 130 | <500 |
| Mean API CPU (% of one core) | 19.03 | 21.78 | 28.04 | — |
| Mean DB CPU (% of one core) | 8.64 | 8.75 | 9.33 | — |
| Mean API memory (MiB) | 108.50 | 110.16 | 107.19 | — |

Resource means exclude the first minute. This comparison uses the mixed
late workload, separate from the dashboard polling experiment below.
Defer 4D and 4E while checking whether these margins hold on staging.

### Late event and polling after the last submission

Run `20261230-000022-623f723d` used revision `52b2478a9b3d` with uncommitted
changes. Reproduce with `python3 performance/run.py expected --state late --seed 42`.
All 27 remaining full batches were submitted. The 264 batches covered
1,320 of 1,324 review slots. All 90 judges ended in `insufficient_teams`,
which the workload counts as waiting. Four remaining slots cannot form a
five-project batch. No completed wait durations were recorded.

The last submission finished 22m 15s into the validated window. Over the
remaining 7m 46s, server timings recorded 8,323 judge status requests and
1,285 dashboard requests. If staging shows CPU pressure, measure the effect
of slowing status polls while judges have insufficient teams. Check how
quickly judges see newly available work and event closure before adopting it.

## Fresh start at expected load

**The longest waits were for the first batch.** Run `20261229-232448-54d0e1cc`
validated 40,472 requests with zero failures. All 90 judges submitted once
and had a second batch at the 30-minute cutoff. The run recorded 180
assignments, 585 confirmed visits, 628 note saves and 5,020 dashboard polls.

| Completed waits | Count | Median | Longest | Total judge minutes |
| --- | ---: | ---: | ---: | ---: |
| First batch | 24 | 4m 49s | 8m 03s | 132.2 |
| Second batch | 29 | 47s | 2m 46s | 30.4 |

Each batch reserves five distinct projects until individual visits are
confirmed. With 331 projects, 66 judges can start immediately. The remaining
24 need projects to be released. Eleven waited over five minutes. The split
uses completion order in `workflow.json`. The last acquisition before the
first submission occurred at 8m 11s and the first submission at 17m 31s.
The 76 waiting responses include retries. Only 53 distinct waits completed.
The 47 unfinished waits in the mid-event run make a direct comparison of
completed waits alone misleading.

| Request | Fresh p95 (ms) | Mid-event p95 (ms) | Target (ms) |
| --- | ---: | ---: | ---: |
| Judge status | 43 | 49 | 250 |
| Acquire batch | 52 | 60 | 1,000 |
| Autosave notes | 32 | 36 | 300 |
| Save visit | 32 | 38 | 300 |
| Submit ranking | 41 | 52 | 500 |
| Dashboard | 78 | 100 | 500 |

After the first minute, mean API CPU was 19.03% of one core, database CPU
8.64% and API memory 108.50 MiB. Both runs used 90 judges and 15 mixed
organizers on the local backend. The fresh run used revision `52b2478a9b3d`
with uncommitted changes. Reproduce with
`python3 performance/run.py expected --state fresh --seed 42`.

Keep 4D and 4E deferred. If opening waits matter, compare staggered starts
against the current opening. Measure time from the scheduled event start
to first assignment and total reviews completed so a later login cannot
hide lost judging time.

## Mid-event expected load

**Defer dashboard changes. Investigate judge wait times separately.** Run
`20261229-225157-a2662d30` validated 40,286 requests with zero failures.
This was one 30-minute realistic run with 90 judges, 15 organizers doing
mixed tasks, 331 projects and 132 prior batches. It used the local backend
on revision `52b2478a9b3d` with uncommitted changes, seed 42 and one worker.
Reproduce with `python3 performance/run.py expected --state mid --seed 42`.

| Request | Count | p95 (ms) | Target (ms) |
| --- | ---: | ---: | ---: |
| Judge status | 32,207 | 49 | 250 |
| Acquire batch | 220 | 60 | 1,000 |
| Autosave notes | 561 | 36 | 300 |
| Save visit | 534 | 38 | 300 |
| Submit ranking | 89 | 52 | 500 |
| Dashboard | 5,001 | 100 | 500 |
| Batch log | 1,058 | 57 | — |

After the first minute, API and database CPU averaged 21.78% and 8.75% of
one core respectively. API memory averaged 110.16 MiB. Dashboard eligibility
accounted for 5.5% of summed dashboard request time. The late dashboard
comparison had a different organizer mix and starting state, so it cannot
isolate the effect of judge activity here.

Of 220 batch requests, 132 returned assignments and 88 returned waiting
responses. Judges submitted 89 batches, leaving 221 submitted and 43 active.
At the cutoff, 47 judges were waiting. With 264 batches assigned or submitted,
only four review slots remained outside those batches, too few for another
five-project batch.

Across 28 completed waits, the median was 4m 24s and p95 was 8m 07s.
These measure time until work became available and was acquired. They exclude
ongoing waits at cutoff. Compare with a fresh start to assess how long judges
wait when the event still has plenty of reviews left.

## Dashboard polling comparison

**Keep the current dashboard for the next staging run.** Fourteen extra
organizers added about 0.16 CPU cores of sustained API work locally. All
measured judge and dashboard p95s stayed below the provisional targets.
If staging shows CPU pressure, try sharing a snapshot among overlapping
requests for the same event (4E) first.

Both [dashboard scenarios](../performance/README.md#choose-a-workload)
ran for 30 minutes each in real time with 90 judges, 331 projects, 237 prior
batches, seed 42 and one native FastAPI worker on revision `52b2478a9b3d`.
Organizers signed in and polled only the dashboard. Each run validated
27 new submissions and 135 visits, reaching 264 batches. Most judges spent
the run waiting for work. There were only 27 ranking samples per run.

| Local measurement | 1 organizer | 15 organizers |
| --- | ---: | ---: |
| Run | `20261229-214818-17e3a8b9` | `20261229-221835-b838d126` |
| Total requests / failures | 33,015 / 0 | 37,925 / 0 |
| Dashboard requests and rebuilds | 353 | 5,290 |
| Dashboard requests per second | 0.20 | 2.94 |
| Dashboard response bodies, MB | 31.10 | 466.11 |
| Dashboard p95, ms | 120 | 130 |
| Judge status p95, ms | 45 | 73 |
| Acquire batch p95, ms | 71 | 71 |
| Autosave notes p95, ms | 38 | 49 |
| Save visit p95, ms | 30 | 76 |
| Submit ranking p95, ms | 33 | 63 |
| Dashboard rebuild p50 / p95, ms | 37.13 / 63.21 | 23.91 / 53.44 |
| Dashboard eligibility p50 / p95, ms | 19.72 / 29.64 | 17.72 / 27.54 |
| Dashboard DB checkout p95, ms | 3.91 | 12.36 |
| Judge status DB checkout p95, ms | 9.52 | 11.19 |
| Mean API CPU after first minute, % of one core | 12.24 | 28.61 |
| Mean DB CPU after first minute, % of one core | 7.85 | 9.54 |
| Mean API memory after first minute, MiB | 103.71 | 106.24 |
| Peak API memory over full run, MiB | 238.73 | 368.52 |
| Mean DB connections over full run | 5.05 | 5.09 |

Both memory peaks occurred 15 seconds into startup. After the first minute
the highest API sample was under 113 MiB in both runs. No sampled database
lock waiters appeared. Short waits can fall between samples.

In the 15-organizer run, 3,324 of 5,290 dashboard requests (62.8%) began
while another dashboard request was in progress. Within the validated time
window, sort dashboard timings by start time (completion minus request
duration) and compare each start with the latest prior completion. This
measures whole request overlap. The actual snapshot builds may overlap
less, so the percentage cannot predict savings. Eligibility took about 21%
of summed dashboard request time, which limits the scope of 4D.

This was one run per configuration directly against the local API. Repeat
with mixed organizer activity and more batches available before generalizing.
The body sizes exclude Render's Brotli savings.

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
