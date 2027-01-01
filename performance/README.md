# Judging performance

**Expected-load testing on Render Free is complete.** In the December 31
rehearsal, 90 judges submitted all 264 batches without manual scoring.
The exported rankings matched every simulated ballot. A final rehearsal
on the planned 1 CPU deployment is still pending.

## Latest results

| Check | Result |
| --- | --- |
| Workload | 90 judges, 15 organizers, 331 projects, 98 minutes |
| Scoring | 1,320 reviews, 1,584 points, zero duplicate judge–project pairs |
| Coverage | 327 projects received four reviews and four received three |
| Reliability | 33 failed reads in 40,164 requests (0.082%). All scoring writes succeeded. |
| Verification | Independent ballot comparison and cleanup passed. The runner missed automatic completion. |

### Full-event p95 latency

**All seven operations met the [event-day targets](PLAN.md#event-day-acceptance-targets)**
when we applied them to the latest rehearsal. Judge login was slower than
in the previous run. The other six operations improved.

| Operation | Previous rehearsal | Latest rehearsal | Event-day target |
| --- | ---: | ---: | ---: |
| Judge login | 1.1 s | 1.4 s | <3 s |
| Judge status | 3.1 s | 1.1 s | <2 s |
| Autosave notes | 1.8 s | 1.2 s | <2 s |
| Save visit | 2.2 s | 1.4 s | <2 s |
| Submit ranking | 3.2 s | 2.0 s | <3 s |
| Dashboard | 6.9 s | 2.3 s | <3 s |
| Acquire batch | 5.5 s | 3.6 s | <5 s |

The latest run used 30-second judge polling and a five-second availability
cache. Both changed between rehearsals, so the comparison cannot isolate
either change.

[Full results and incident timeline](../docs/performance.md#full-event-with-30-second-polling) · [Plan and remaining checks](PLAN.md) · [Run guide](GUIDE.md)

## Where to find things

| Task | Start here |
| --- | --- |
| Run a rehearsal | [Staging setup](GUIDE.md#render-free-staging) and [full-event instructions](GUIDE.md#full-event-rehearsal) |
| Run locally | [Local setup](GUIDE.md#local-setup) and [workload options](GUIDE.md#choose-a-workload) |
| Inspect an existing run | [Result files](GUIDE.md#reading-results) in `results/<run-id>/`. Raw runs stay local. |
| Compare past runs | [Earlier results](../docs/performance.md#earlier-runs) and [benchmark history](../docs/benchmarks/README.md) |

## Folder layout

| Files | Purpose |
| --- | --- |
| `run.py`, `scenarios.py` | Command line, workload definitions and validation |
| `locustfile.py`, `users.py`, `event_day.py`, `smoke.py` | Simulated judge and organizer actions |
| `staging.py`, `servers.py`, `seed.py`, `compose.yaml` | Staging access, local services and test data |
| `monitor.py`, `report.py`, `assignment_report.py`, `benchmark_selector.py` | Metrics, reports and selector comparisons |
| [tests/](tests/) | Offline regression tests |

After [local setup](GUIDE.md#local-setup), run the offline checks from the repository root.

```sh
performance/.venv/bin/python -m unittest discover -s performance
```
