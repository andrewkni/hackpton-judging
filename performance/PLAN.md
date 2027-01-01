# Performance testing plan

**Complete for the expected 105-user workload on Render Free.** The
[full-event rehearsal](../docs/performance.md#full-event-with-30-second-polling)
verified all 264 batches, 1,320 reviews and 1,584 points. Scoring and cleanup
passed. All seven operations met the event-day p95 targets adopted after the rehearsal.

Keep 30-second live judge polling and the five-second availability cache.
Focus remaining work on recovery and verifying the planned event-day configuration.

## Event-day acceptance targets

For 90 judges and 15 organizers with staggered arrivals, compare each
operation’s 95th percentile HTTP response time with its event-day target.
The original engineering goals remain useful for tracking improvements.
They are aspirational. See the [measured results](README.md#full-event-p95-latency).

| Operation | Event-day p95 | Original engineering goal |
| --- | ---: | ---: |
| Judge login | <3 s | — |
| Judge status | <2 s | <250 ms |
| Autosave notes | <2 s | <300 ms |
| Save visit | <2 s | <300 ms |
| Submit ranking | <3 s | <500 ms |
| Dashboard | <3 s | <500 ms |
| Acquire batch | <5 s | <1 s |

These times exclude the polling interval, the post-submit cooldown and time
spent waiting for eligible projects. The separate simultaneous opening test
retains its <5 s batch assignment target. Earlier opening trials missed it.

### Reliability and capacity

| Measure | Target | Latest Render Free result |
| --- | --- | --- |
| Unexpected failures | <0.1% of requests | 0.082%, all reads |
| Scoring integrity | Zero lost submissions, duplicate reviews, invalid assignments or incorrect scores | All 264 ballots matched, no duplicate judge–project pairs |
| Recovery | Resume automatically after temporary interruptions | Incomplete. The monitoring organizer disconnected and the runner missed completion. |
| Sustained utilization | CPU <70%, memory <80% of allocation | Unverified |

## Before event day

- [ ] Confirm the runner can detect completion and reconcile scores if the monitoring organizer disconnects. Check that a judge can resume after an interrupted save or submission without losing or duplicating work.
- [ ] Check [staging settings](../docs/setup.md#verify-staging-performance-settings) and available bandwidth, then run one [full rehearsal](GUIDE.md#full-event-rehearsal) on the planned 1 CPU configuration. Record the revision, p95 latency, failures, CPU and memory. Confirm automatic verification and cleanup.

## Completed work

- [x] Build isolated fixtures, smoke tests and [API timing logs](GUIDE.md#api-timing-logs-on-staging).
- [x] Establish [local baselines](../docs/performance.md#expected-load-across-three-starting-states) for fresh, mid-event and late-event judging. The three 30-minute runs recorded 119,939 requests with zero failures.
- [x] Measure [dashboard polling](../docs/performance.md#dashboard-polling-comparison), [draft saves](../docs/benchmarks/README.md#polling-and-drafts), [assignment and submission](../docs/benchmarks/README.md#assignment-and-submission) and [selector performance](../docs/performance.md#python-versus-c-under-load).
- [x] Verify [Render smoke tests](../docs/performance.md#render-staging-smoke-test), measure [opening contention](../docs/performance.md#simultaneous-and-staggered-starts) and rehearse [staggered arrivals](../docs/performance.md#event-day-rehearsal-on-render-free).
- [x] Compare [shared availability](../docs/performance.md#shared-judge-availability-on-the-local-backend) and [queueing](../docs/performance.md#building-queues-on-the-local-backend). Retain the simpler cache.
- [x] Reconcile every simulated ballot against the final export, inspect the four projects with three reviews and confirm deletion of the temporary event.

## Optional capacity studies

Revisit these if attendance, infrastructure or the performance budget changes.
They are outside the completed expected-load campaign.

- Repeat individual 30-minute fresh, mid-event and late-event workloads to isolate a regression.
- Run the [repeated local baseline](GUIDE.md#full-baseline) against both request paths and compare with `8360925`.
- Test 210 users for 15 minutes, 500 users for 10 minutes or 105 users for three hours using the [local workloads](GUIDE.md#choose-a-workload).
