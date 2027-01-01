# Judging performance results

**Expected-load testing is complete on Render Free.** All 264 batches matched
the export. The next deployment check is a rehearsal on the planned 1 CPU
configuration. [Plan and targets](../performance/PLAN.md) · [Run guide](../performance/GUIDE.md) · [Earlier runs](#earlier-runs)

## Full event with 30-second polling

**All 264 batches were submitted without manual scoring.** On December 31,
2026 (Pacific time), run `20270101-020714-c93cf3cc` exercised Render Free
staging at revision `98a2973` for 98 minutes. All 90 judges checked in,
completed practice and submitted rankings. Fifteen organizers monitored
the event. Live judges polled every 30 seconds and the API cached project
availability for five seconds across notes-only saves.

**Score verification.** The exported workbook’s Judge Dispatch rows 8–271
matched all 264 ballots in `workflow.json` by judge, assigned tables and
ranked picks. Recalculating from those picks yielded 1,584 points across
1,320 reviews with no repeated judge–project pairs. Of 331 teams, 327
received four reviews. Tables 259, 278, 307 and 328 received three each.
The four remaining reviews could not fill another five-project batch.

| Operation | Requests | Failures | Median | p95 |
| --- | ---: | ---: | ---: | ---: |
| Judge login | 90 | 0 | 210 ms | 1.4 s |
| Judge status | 13,604 | 18 | 190 ms | 1.1 s |
| Acquire batch | 464 | 0 | 530 ms | 3.6 s |
| Autosave notes | 1,320 | 0 | 240 ms | 1.2 s |
| Save visit | 1,320 | 0 | 260 ms | 1.4 s |
| Submit ranking | 264 | 0 | 510 ms | 2.0 s |
| Dashboard | 10,523 | 12 | 490 ms | 2.3 s |
| Batch log | 2,180 | 2 | 350 ms | 1.3 s |
| Organizer judge view | 880 | 1 | 230 ms | 1.5 s |
| All requests, including setup and practice | 40,164 | 33 | 250 ms | 1.6 s |

The read failure rate across all requests was 0.082%, below the 0.1%
target. All scoring writes succeeded. All seven operations met the
[event-day p95 targets](../performance/PLAN.md#event-day-acceptance-targets)
adopted after this run. The six operations with original engineering goals
remained above those more ambitious thresholds.
Compared with the [previous full event](#full-event-on-render-free-with-manual-recovery),
judge status p95 fell from 3.1 to 1.1 seconds and submission p95 fell from
3.2 to 2.0 seconds. Both polling and caching changed between runs.

**API restart on Render Free.** The restart disrupted 32 reads. At
7:34:24 PM Pacific, the API began a graceful shutdown and two batch log
requests returned HTTP 502. Startup finished at 7:34:52 PM. Between
7:34:54 and 7:34:59 PM, 30 pending reads hit the 30-second timeout.
The logs do not identify what triggered the restart. The other failure
was an earlier dashboard 502 at 7:03:33 PM.

**Automatic validation.** Locust stopped each simulated user after a failed
read, including the organizer that detects completion. The operator exported
the results and stopped the run. The runner never recorded completion
(`finish_seen: false`) or produced `validated.json`. The separate comparison
of the export against all 264 ballots passed.

**Cleanup passed.** After the operator stopped the run, the runner deleted
the temporary staging event and printed `Removed Benchmark 20270101-020714-c93cf3cc`.

## Earlier runs

| Area | Measurements |
| --- | --- |
| Hosted rehearsals | [Previous full event](#full-event-on-render-free-with-manual-recovery) · [Short event-day run](#event-day-rehearsal-on-render-free) · [Expected load](#render-free-expected-load) |
| Staging diagnostics | [Smoke tests](#render-staging-smoke-test) · [Opening check](#adaptive-polling-opening-check) · [Simultaneous sign-in](#simultaneous-sign-in-and-assignment) · [Assignment timings](#opening-assignment-timings) |
| Local comparisons | [Availability cache](#shared-judge-availability-on-the-local-backend) · [Queue experiment](#building-queues-on-the-local-backend) · [Three starting states](#expected-load-across-three-starting-states) · [Dashboards](#dashboard-polling-comparison) |
| Selector and early development | [Python and C++ under load](#python-versus-c-under-load) · [Selector in isolation](#python-versus-c-batch-selection) · [Early benchmarks](benchmarks/README.md) |

Local checks use one FastAPI worker and PostgreSQL 17. The native selector
is the default. Locust runs on the same machine. The frontend target includes
the Next.js proxy. Local measurements exclude browser rendering and hosted
network latency. Recommendations below reflect each run's configuration at
the time. See the [current plan](../performance/PLAN.md) for follow-up work.

## Building queues on the local backend

We removed the experimental queue and kept shared availability polling.
The queue added database work with no meaningful reduction in wait times.

Three accelerated runs used 90 judges and 15 organizers. All 90 judges
submitted in each run. Each verified 264 batches, 1,320 reviews and 1,584
points with zero HTTP failures.

| Metric | Cache only | Initial queue | Revised queue with disconnect |
| --- | ---: | ---: | ---: |
| Run | `20270101-004338-0e2dc884` | `20270101-010259-76214367` | `20270101-010855-990773a4` |
| All HTTP requests | 5,601 | 5,438 | 5,566 |
| Overall HTTP p95 | 50 ms | 38 ms | 46 ms |
| Batch requests | 412 | 354 | 354 |
| Batch request p95 | 34 ms | 33 ms | 42 ms |
| Judge status reads | 604 | 90 | 90 |
| Queue heartbeats | 0 | 469 | 559 |
| Heartbeat p95 | — | 36 ms | 40 ms |
| Batches assigned by heartbeat | 0 | 45 | 42 |
| Completed wait p95 | 20.10 s | 20.09 s | 20.07 s |
| SQL statements across status, batch and heartbeat | 4,613 | 6,681 | 6,313 |

The revised run suspended one waiting client for 70 seconds. It finished
with zero active batches and zero waiting judges. Matching skipped ineligible
judges twice. A batch can still be reserved during the first 60 seconds
offline. Separate backend tests verify expiry, rejoining at the back and
retaining priority when a judge cannot take the available projects.

At five projects per batch, 264 batches leave four reviews short of the
1,324 target. In the revised run tables 316 and 326 had three reviews each
and table 331 had two. The remaining 328 tables had four each.

The queue reduced direct batch requests while adding SQL work to maintain
priority. Client-observed waits include polling delay and barely changed.
These single local runs used different revisions and disconnect conditions.
Measure late-event CPU and submit latency on Render before drawing a
capacity conclusion.

## Shared judge availability on the local backend

Two accelerated full-event rehearsals used 90 judges, 15 organizers, seed 42,
one API worker and adaptive polling. Both verified 264 submissions, 1,320
reviews and 1,584 points with zero HTTP failures.

| Metric | Before | With cache |
| --- | ---: | ---: |
| Run | `20261231-224544-6c1ce58a` | `20270101-004338-0e2dc884` |
| Judge status requests | 569 | 604 |
| Judge status HTTP p95 | 34 ms | 24 ms |
| Mean SQL statements per status | 3.07 | 3.20 |
| Mean SQL time per status | 7.60 ms | 5.46 ms |
| Final 30 seconds, summary queries / status requests | 245 / 245 | 30 / 257 |

The cache served 331 of 604 checks, including 227 of 257 in the last
30 seconds of the validated window. Separating judge history can add a query
on a miss. Overall SQL time per status fell even as the statement count rose.
These are single local runs. Verify the effect on Render with
`caffeinate -i python3 performance/run.py expected --target render --state late`
after deploying the backend.

## Full event on Render Free with manual recovery

Run `20261231-225033-ec523aeb` lasted about 99 minutes. Of 47,746 simulated
requests, three dashboard reads timed out and one judge status connection
reset. Each failure stopped a simulated user. All 1,316 simulated visit saves
and 263 simulated ranking submissions returned successfully. An organizer
reported submitting the remaining batch manually. The runner observed all
90 judges in `insufficient_teams` with no active batches or pending reviews.
The run reached the finish condition, but HTTP failures prevented automated
reconciliation. The final score and review totals remain unverified.

| Operation | Median | p95 |
| --- | ---: | ---: |
| Judge status | 790 ms | 3,100 ms |
| Acquire batch | 790 ms | 5,500 ms |
| Save visit | 380 ms | 2,200 ms |
| Submit ranking | 490 ms | 3,200 ms |
| Organizer portal read | 400 ms | 3,600 ms |
| Dashboard | 580 ms | 6,900 ms |

Across all endpoints, mean latency rose from 0.48 seconds in minutes 37–42
to 2.87 seconds in minutes 94–99, computed from differences in cumulative
request time and count. Request mix varied. Locust did not measure the
organizer's manual edits. These results alone cannot identify a CPU bottleneck.

## Event-day rehearsal on Render Free

Run `20261231-215406-27213f9b` on December 31, 2026 used the
[event-day workload](../performance/GUIDE.md#event-day-rehearsal) with
adaptive polling, 331 projects and 15 organizer clients sharing one session.
All 90 judges signed in over 590 seconds, completed practice and reached live
judging. During 30 minutes of live judging, the runner verified 90 rankings
(450 submitted reviews and 540 points), 129 pending reviews and 90 active
batches. All 22,074 requests succeeded. Validation and cleanup passed.

| Client operation | Median | p95 | Provisional p95 target |
| --- | ---: | ---: | ---: |
| Judge login | 200 ms | 1,400 ms | — |
| Practice status | 190 ms | 1,700 ms | — |
| Judge status | 190 ms | 940 ms | <250 ms |
| Acquire batch | 530 ms | 5,100 ms | <1,000 ms |
| Save visit | 180 ms | 970 ms | <300 ms |
| Submit ranking | 390 ms | 1,300 ms | <500 ms |
| Dashboard | 340 ms | 1,600 ms | <500 ms |

72 judges requested a batch in the first live minute. Across all 247 assignment
requests, 180 returned work and 67 returned a waiting state. The 50 completed
waiting periods had a median of 173 seconds and p95 of 472 seconds. These
measure time until work became available, separately from HTTP latency.
No judge was waiting at the end.

Dashboard responses accounted for 433 of 529 MB of client response bodies
(82%). Check Render billing separately. The supplied API excerpt covers only
the last 29 seconds including cleanup, with 181 successful timing records.
It cannot explain the opening delays or establish sustained CPU usage.
This rehearsal verified correctness for one fresh event. The measured p95s
exceeded the targets above, and mid-event and late-event capacity remain open.

## Render Free expected load

**The fresh run missed every latency target and did not pass validation.**
On December 31, 2026, run `20261231-181805-d91f9533` exercised the Render
Free frontend, API and PostgreSQL for 30 minutes. It used 331 projects,
90 judges, 15 mixed organizer clients sharing an owner session, seed 42,
realistic visits and a fixed five-second judge polling delay. The deployed
revision was not recorded. The local comparison used the API directly.

| Fresh event | Local | Render Free |
| --- | ---: | ---: |
| Requests | 40,472 | 18,470 |
| HTTP failures | 0 | 1 |
| Acknowledged rankings | 90 | 88 |
| Judge status p95 | 43 ms | 8,800 ms |
| Acquire batch p95 | 52 ms | 19,000 ms |
| Autosave notes p95 | 32 ms | 9,500 ms |
| Save visit p95 | 32 ms | 9,800 ms |
| Submit ranking p95 | 41 ms | 13,000 ms |
| Dashboard p95 | 78 ms | 15,000 ms |

One judge login timed out after 30 seconds, leaving 89 judges. All 556
visit saves and 88 submission requests succeeded. The runner stopped before
final dashboard reconciliation. A later staging check found neither benchmark
event remaining. The results directory contains no validation marker.

Judge status (14,940) and dashboard (1,486) accounted for 88.9% of HTTP
requests. This measures traffic share, not CPU share. The mean response time
was 7.07 s in the first five minutes and 6.32 s in the last five. Slow
responses also delay subsequent polls, reducing the total request count.

### API timing sample

The supplied 2,000 completed requests from 18:44:26 to 18:47:52 UTC were
all HTTP 200. This late sample excludes the opening and login failure.
The single worker consumed 30.92 CPU seconds over 206.30 seconds, about
0.15 cores, consistent with the observed API utilization ceiling. Its
lifetime peak RSS was 245 MiB throughout. Neither establishes a CPU quota
or current memory use.

| Endpoint | Count | Median API | Median pool checkout | Median SQL cursor time |
| --- | ---: | ---: | ---: | ---: |
| Judge status | 1,623 | 5,703 ms | 2,204 ms | 590 ms |
| Dashboard | 159 | 11,803 ms | 4,393 ms | 2,700 ms |
| Save | 131 | 6,102 ms | 2,295 ms | 902 ms |
| Acquire batch | 36 | 7,405 ms | 2,304 ms | 1,560 ms |
| Submit ranking | 8 | 7,249 ms | 2,858 ms | 1,598 ms |

Summed checkout time was 41% of summed API duration. Checkout includes
connection checks and scheduling delays, so this does not isolate pool
contention. Native selection took a median 1.7 ms when invoked. Timings
overlap. Compare adaptive judge polling first with organizer traffic held
constant. Use the [workload guide](../performance/GUIDE.md) to repeat
the fixed-delay control and adaptive run.

### Adaptive polling on Render Free

Run `20261231-192102-9684b388` repeated the 30-minute fresh workload with
adaptive judge polling on December 31. Judge reads fell from 14,940 to
4,635. Dashboard reads rose from 1,486 to 2,658 with unchanged organizer
delays. Clients wait after a response, so faster responses allow more polls.
Total requests fell from 18,470 to 9,707. Overall p95 fell from 11 to 7.5 s.

| Request | Fixed p95 | Adaptive p95 |
| --- | ---: | ---: |
| Judge status | 8,800 ms | 3,900 ms |
| Acquire batch | 19,000 ms | 17,000 ms |
| Autosave notes | 9,500 ms | 5,800 ms |
| Save visit | 9,800 ms | 8,800 ms |
| Submit ranking | 13,000 ms | 10,000 ms |
| Dashboard | 15,000 ms | 7,900 ms |

Two judge logins timed out. All 88 ranking requests were acknowledged,
but final reconciliation was skipped again. The 977 API timing records
from 19:47:23 to 19:50:27 UTC show 0.15 CPU cores consumed and 17% of
summed request time in checkout. The 209 dashboards took a median 6.30 s
in the API. This sample also contains roster traffic outside the workload.

Compare the next combined run against this adaptive baseline. Count
dashboard rebuilds per dashboard request and SQL statements per active
judge read separately. A single combined run measures their joint effect
on client latency. It cannot isolate each change's contribution.

### Combined read optimizations on Render Free

Run `20261231-201900-2f867dda` recorded 10,123 requests with a 290 ms
median and 1,700 ms p95. Four judge logins timed out during the opening.
Batch request p95 was 18 s. From 90 to 950 seconds, before the interruption,
mean response time fell from 2,246 ms in the adaptive baseline to 406 ms.

The load generator slept during the run. Locust history has a 268-second
gap from 12:35:49 to 12:40:17 Pacific. Three dashboard timeouts coincided
with wake. All 73 ranking requests were acknowledged. The interrupted
workload cannot establish uninterrupted throughput or final reconciliation.
A separate staging check confirmed the benchmark event was gone.

Of 780 late API timing records, 172 of 245 dashboards reused a snapshot
and all 300 active judge reads used two SQL statements. Test the
[opening](../performance/GUIDE.md#two-minute-opening-check) separately
before repeating the full workload with idle sleep inhibited.

## Adaptive polling opening check

Two 90-second local API runs used 90 judges, 15 mixed organizers, 331
projects, seed 42 and realistic visit times. Both validated 66 active batches,
24 waiting judges and zero HTTP failures. Adaptive ran first on December 31
with local changes to `9e005778afec`. Browser tests ran concurrently.

| Opening metric | Fixed 5 s | Adaptive |
| --- | ---: | ---: |
| Run | `20261231-190524-b62e0b17` | `20261231-190339-3efc1995` |
| Judge status requests | 1,569 | 410 |
| Dashboard requests | 246 | 246 |
| Total requests | 2,061 | 901 |
| Judge status p95 | 30 ms | 29 ms |
| All requests p95 | 59 ms | 76 ms |

Judge status traffic fell 74% and total requests fell 56%. The request mix
changed and overall p95 increased. These short runs ended before the first
visit confirmation and cannot establish sustained latency or Render capacity.
Repeat with `python3 performance/run.py expected --duration 90 --polling adaptive`
and `--polling fixed` for the control.

### Combined dashboard and judge read check

Run `20261231-195718-31f0605b` repeated the local adaptive opening check
with both read optimizations. All 903 requests succeeded. The final dashboard
confirmed 66 active batches and 24 waiting judges. Counts use the validated
90-second windows, excluding the final dashboard check.

| Metric | Adaptive only | Both read optimizations |
| --- | ---: | ---: |
| Dashboard builds / reads | 246 / 246 | 50 / 247 |
| Dashboard SQL statements including authorization | 1,722 | 744 |
| SQL statements per active judge read (132 per run) | 4 | 2 |
| Judge status p95 | 29 ms | 31 ms |
| Dashboard p95 | 66 ms | 62 ms |
| Overall p95 | 76 ms | 73 ms |

The new run reused 197 snapshots. Local latency changed little. Frequent
writes later in judging can invalidate snapshots more often. The hosted
30-minute run still needs to cover those writes and the login burst.

## Simultaneous sign-in and assignment

The [two-minute opening check](../performance/GUIDE.md#two-minute-opening-check)
starts 90 judges and 15 organizers in one wave. On Render Free, run
`20261231-205537-8ca18fb9` dispatched the judge logins within 12 ms.
All 939 HTTP requests succeeded and cleanup passed. Of 90 judges, 66
received batches, 23 received a waiting response to a batch request and
one waited after checking status. Batch request p95 was 12 seconds, above
the five-second target. Judge login p95 was 16 seconds.

The revised API commits the IP attempt counter before taking a shared event
lock and locking just the matching judge for code redemption. The shared
lock still excludes event closure. Assignments retain the exclusive event
lock. When all visits remain held and a judge has no history, unvisited
teams are the entire eligible set. A status read needs only five. Assignment
uses all eligible teams and skips redundant history and active-batch queries.
The full calculation handles released visits and insufficient candidates.

### Local comparison

The following direct API runs used one worker, seed 42, a fresh database
per trial and the native selector. Times are milliseconds. The assignment
lock column is the median time held for the 66 successful assignments.
Batch request percentiles include waits.

| Run | Login p50 | Login p95 | Batch p50 | Batch p95 | Assignment lock |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before `20261231-205313-5f9af490` | 230 | 370 | 700 | 960 | 11.98 |
| After `20261231-210200-79961502` | 240 | 340 | 480 | 750 | 8.30 |
| After `20261231-210408-0c0bcf0e` | 260 | 330 | 520 | 720 | 8.39 |
| After `20261231-210616-f3f926b2` | 250 | 330 | 480 | 730 | 8.23 |

All three new trials validated 66 active batches and 24 waiting judges
with no HTTP failures across 270 logins. Median SQL count per successful
assignment fell from nine to seven.
The median of the three new batch p95s was 730 ms, 24% below the single
baseline. Login p95 improved but median login time increased. Repeat on the
deployed API before drawing conclusions about Render Free.

## Render staging smoke test

Run `20261230-073349-032bde7d` reached the staging frontend on December 30,
2026 from 07:34:08 to 07:36:08 UTC. Four judges and one organizer completed
144 requests with zero failures. The runner verified four saved rankings,
20 reviews and 24 points, then removed the synthetic event and signed out.

| Request | Count | Median | p95 | Expected-load p95 target |
| --- | ---: | ---: | ---: | ---: |
| Dashboard | 20 | 730 ms | 1,200 ms | <500 ms |
| Judge status | 91 | 140 ms | 800 ms | <250 ms |
| Acquire batch | 4 | 370 ms | 550 ms | <1,000 ms |
| Save visit | 20 | 140 ms | 230 ms | <300 ms |
| Submit ranking | 4 | 210 ms | 270 ms | <500 ms |

One judge login and the organizer session check each took about 7.5 seconds.
Repeat run `20261230-074005-39531cd6` used the same configuration and
validated all four rankings and cleanup with zero failures in 142 requests.
The longest login took 414 ms, but other operations slowed down.

| Repeat request | Count | Median | p95 |
| --- | ---: | ---: | ---: |
| Dashboard | 21 | 690 ms | 1,400 ms |
| Judge status | 88 | 190 ms | 1,000 ms |
| Acquire batch | 4 | 1,800 ms | 2,000 ms |
| Save visit | 20 | 400 ms | 1,200 ms |
| Submit ranking | 4 | 1,300 ms | 1,400 ms |

All 41 dashboard responses across the two runs took at least 551 ms.
Every assignment and submission in the repeat took over one second.
With four observations each, p95 is effectively the slowest request.
The targets apply to realistic 105-user runs.

In a separate idle check, ten unauthenticated session requests per path
after one warm-up each returned the expected 401. Median round trips were
98 ms direct to the API and 107 ms through the frontend. These requests
skip database access. They cannot isolate proxy cost during load or
explain the dashboard latency.

### Instrumented staging run

Run `20261230-082836-591c8b61` completed 143 HTTP requests with zero
failures. The validated window contained 161 API records, including 18
additional roster and setup reads. Means below compare matching endpoint
groups. Timings overlap.

| Operation | Count | Mean HTTP | Mean API |
| --- | ---: | ---: | ---: |
| Dashboard | 21 | 848 ms | 714 ms |
| Judge status | 89 | 385 ms | 244 ms |
| Acquire batch | 4 | 1,692 ms | 1,505 ms |
| Save visit | 20 | 237 ms | 113 ms |
| Submit ranking | 4 | 366 ms | 248 ms |

Dashboard candidate filtering averaged 345 ms, compared with 41 ms for
rebuilding event data and 29 ms for SQL. Median API time for judge status
was 601 ms across 34 requests overlapping a dashboard request and 19 ms
across 55 others. Longer requests are more likely to overlap, so this
comparison alone cannot establish causation.

Opening assignment lock queries took 3, 713, 1,316 and 1,705 ms in
completion order, including database and network time. Selector calls took
100 ms on the first assignment and under 1 ms on each subsequent one.
The API worker averaged 3.4% of one core between the first and last logged
requests in the window. Its lifetime peak RSS was already 248 MiB at the
start. Neither metric establishes spare capacity.

### Dashboard eligibility early exit

Run `20261230-084250-cb9586c7` repeated the same two-minute workload after
the status check began stopping at five eligible teams. All 148 requests
succeeded. These are end-to-end HTTP measurements from one run per version.

| Request | Mean before | Mean after | p95 before | p95 after |
| --- | ---: | ---: | ---: | ---: |
| Dashboard | 848 ms | 328 ms | 1,200 ms | 580 ms |
| Judge status | 385 ms | 173 ms | 990 ms | 340 ms |
| Acquire batch | 1,692 ms | 1,103 ms | 2,252 ms | 1,381 ms |
| Save visit | 237 ms | 212 ms | 1,285 ms | 520 ms |
| Submit ranking | 366 ms | 182 ms | 397 ms | 220 ms |

Mean dashboard latency fell 61% across the two runs. Each run included
only four assignments and four submissions.

The full API export covers both runs. Counting requests that started and
finished inside each validated window excludes a dashboard poll that began
during setup. The endpoint counts below match the HTTP reports.

| Mean backend time | Before | After |
| --- | ---: | ---: |
| Dashboard eligibility | 344.97 ms | 4.20 ms |
| Dashboard request | 714 ms | 186 ms |
| Judge status | 244 ms | 57 ms |
| Acquire batch | 1,505 ms | 910 ms |
| Assignment lock query | 934 ms | 428 ms |
| Assignment lock held | 553 ms | 325 ms |

Median eligibility time fell from 333.39 to 0.55 ms. Of 23 repeat dashboard
requests, 21 spent under 1 ms on eligibility. The other two took 2.86 and
81.68 ms. The earlier run had 21 dashboard requests. Differences in
background traffic and hosting conditions may also affect request times.

In completion order, the four repeat assignment lock queries took 2, 402,
604 and 705 ms, including database execution and network time. The API
held the event lock for 615, 284, 202 and 196 ms respectively. All four
selector calls took under 0.6 ms.

### Opening assignment timings

Three [four-judge smoke runs](../performance/GUIDE.md#diagnose-opening-assignments)
on December 30, 2026 completed 444 HTTP requests with zero failures.
Each validated four rankings, 20 reviews and 24 points. All three events
were removed. The [detailed report](benchmarks/assignment-timings.md)
lists all 12 assignments and their run IDs.

| Median elapsed time | First per run (3) | Subsequent (9) | All (12) |
| --- | ---: | ---: | ---: |
| API request | 513 ms | 956 ms | 791 ms |
| Event lock query | 1.6 ms | 595 ms | 461 ms |
| Event lock held | 506 ms | 294 ms | 301 ms |
| Team summary | 212 ms | 184 ms | 188 ms |
| Writing reservations | 86 ms | 78 ms | 82 ms |
| Batch history query | 5.5 ms | 4.7 ms | 5.1 ms |
| Selection | 0.27 ms | 0.26 ms | 0.27 ms |

The team summary was the slowest measured step inside the lock in every
assignment. Its median was 62% of median lock duration. Writing reservations
also passed the 25% investigation threshold at 27%. Median lock duration
by run was 219, 303 and 403 ms. The fourth lock query took 801, 706 and
1,195 ms respectively. These timings include database and network time.

The same team summary code took a median 4.46 ms on 216 later judge status
requests. API thread CPU was similar (2.18 ms during assignment and 2.14 ms
during status checks), while SQL cursor time was 185.76 and 2.60 ms.
The comparison spans different event states and concurrent activity.
It identifies when the delay occurs without isolating PostgreSQL execution,
network latency or worker scheduling.

### Simultaneous and staggered starts

Both Render smoke runs waited for four logins. In `20261230-164701-72f565cb`
(`--opening together`) the API received all four requests within 126 ms.
In `20261230-165031-041003ed` (`--opening staggered`) the gaps were
5.02, 5.02 and 5.01 seconds. All 291 benchmark requests succeeded.

| Assignment metric | Together | Staggered |
| --- | ---: | ---: |
| Mean HTTP round trip | 909 ms | 362 ms |
| Slowest HTTP round trip | 1,335 ms | 477 ms |
| Median API duration | 740 ms | 155 ms |
| Median event lock query | 443 ms | 1.85 ms |
| Median event lock held | 300 ms | 148 ms |
| Median team summary | 183 ms | 66 ms |
| Median reservation write | 85 ms | 27 ms |
| Median assignment thread CPU | 21 ms | 18 ms |

In arrival order the lock queries took 22, 302, 585 and 786 ms together.
All four took under 2.1 ms when staggered. This is consistent with queuing
at the event lock. The first staggered summary still took 261 ms. API
timers cannot isolate database execution from network and scheduling delays.
Extra roster reads in the simultaneous run began after all four assignments.

The last API response finished 1.22 s after the first assignment request
arrived together, versus 15.17 s when staggered, including deliberate delays.
Use spacing as a diagnostic. Benchmark simultaneous starts on the intended
event-day compute and database before changing locking or the judge UI.

## Python versus C++ under load

**C++ reduced p95 batch request latency by 40% in synchronized opening
bursts with 90 judges.** The median of three run-level p95s fell from 1,400 ms to
840 ms. This includes HTTP, database access, assignment and serialization.
The [selector microbenchmark](#python-versus-c-batch-selection) measures
only one part of that request.

| Opening burst | Python | C++ |
| --- | ---: | ---: |
| Client p95 by run (ms) | 1,400 / 1,400 / 1,400 | 840 / 900 / 790 |
| Client p50 (ms) | 970 | 570 |
| Server p95 for requests that received a batch (ms) | 1,276 | 695 |
| Event lock held p95 (ms) | 21.68 | 13.30 |
| Selector p50 (ms) | 8.99 | 0.10 |

Summary rows use medians across runs. All 90 judges sent a single request
within 13 ms of each other after signing in. Each run validated 66 assigned
batches and 24 waiting responses with zero failures. Client percentiles
include both outcomes and use Locust's rounded buckets. The assigned-only
row uses server measurements with a selector call. The event lock serializes
assignments, so shorter selection reduces the time other requests queue.

### Accelerated full event

One four-minute run per selector simulated 90 judges and 15 organizers
with 331 projects. Both validated 264 submitted batches, 1,320 reviews and
1,584 points with zero HTTP failures. Assignment p95 fell 39.8%. Across
all requests, p95 fell 7.1%. Most requests never invoke the selector.

| Metric | Python | C++ |
| --- | ---: | ---: |
| Total requests | 8,553 | 8,566 |
| Batch requests including waits | 425 | 439 |
| Batch request p50 / p95 (ms) | 32 / 88 | 20 / 53 |
| Server p95 for requests that received a batch (ms) | 96.15 | 52.30 |
| Assignment lock held p95 (ms) | 44.48 | 22.24 |
| All requests p95 (ms) | 84 | 78 |
| Mean API CPU (% of one core) | 33.49 | 32.13 |

Both events ran for a fixed duration with 5–10 seconds per visit. The
single pair gives a workload-specific observation. Use the repeated burst
comparison for the stronger claim about concurrent assignment latency.

[Reproduction commands](../performance/GUIDE.md#compare-assignment-http-latency)
· [Individual measurements](benchmarks/selector-load.csv). Runs used revision
`8518c92577bc` with local benchmark changes, CPython 3.13.5, a Release
extension, seed 42 and a fresh database per run. Only the selector was
switched. Random tie breaks and request ordering can vary.

## Python versus C++ batch selection

The C++20 selector via pybind11 achieved a **112.93× speedup** over the
Python reference on a synthetic replay of 264 batch selections. Median
total selection time fell from 3,892.43 ms to 34.47 ms (99.11% reduction).
This measures the selector alone. Database queries, candidate construction,
reservations, HTTP and judge wait times are outside the timer.

| Round | Python total (ms) | C++ total (ms) | Speedup |
| --- | ---: | ---: | ---: |
| 1 | 3,845.09 | 33.49 | 114.80× |
| 2 | 3,794.00 | 34.20 | 110.94× |
| 3 | 3,892.43 | 34.47 | 112.93× |
| 4 | 3,970.84 | 35.24 | 112.68× |
| 5 | 3,910.03 | 36.17 | 108.09× |

[Reproduce the benchmark](../performance/GUIDE.md#python-versus-c-batch-selection)
with seed 42. This run used the selector at `be6adc8db791`, CPython 3.13.5
and a CMake Release build on macOS arm64. The benchmark warms both selectors,
alternates call order and divides the median Python total by the median C++
total. Across 1,320 timed calls per implementation, individual call medians
were 14.24 ms and 0.130 ms respectively.

The Python reference generated one sequence with 331 projects, 90 judges
in rotation and four reviews per project as the target. Each batch finishes
before the next assignment. Both implementations receive the same eligible
teams and prior batches at each step. In 261 of 264 calls per round the
shortlist contained 20 projects, giving 15,504 five-project combinations.
The measurement includes the native binding's argument and result conversion.

Both implementations returned five distinct eligible teams in table order
with minimum review load on every call. Random tie breaking at the shortlist
cutoff can change the search space. The benchmark checked equal scores on
the three fixed shortlists per round. It does not establish full output parity.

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

Both [dashboard scenarios](../performance/GUIDE.md#choose-a-workload)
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
