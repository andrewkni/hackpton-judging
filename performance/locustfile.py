"""Single-process event simulation. Each user owns one session and one action clock."""
import json
import os
import random
from collections import Counter
from pathlib import Path
from time import monotonic

from gevent import spawn
from gevent.event import Event
from gevent.lock import Semaphore
from locust import events, task

from event_day import EventDay
from scenarios import DAY, DAY_RUNS, FAST_DAY, MAX_BATCHES, SCENARIOS, finished, organizer_role
from users import EventUser, data, live

name = os.environ["PERF_SCENARIO"]
scenario = SCENARIOS[name]
accelerated = os.environ["PERF_PROFILE"] == "accelerated"
polling = os.environ.get("PERF_POLLING", "30s")
fixed_polling = polling == "fixed"
seed = int(os.environ["PERF_SEED"])
day = EventDay(data, FAST_DAY if accelerated else DAY, seed) if name in DAY_RUNS else None
judge_ids = iter(range(scenario.judges))
organizer_ids = iter(range(scenario.organizers))
gate = Event()
authenticated = set()
password_checks = Semaphore(2)
assignments = Counter()
last_status = {}
burst_starts = []
login_starts = []
waiting = {}
wait_seconds = []
submitted = set()
ballots = []
final_status = Counter()


@events.test_stop.add_listener
def report(environment, **kwargs):
    # Final counts include requests completed after Locust's last periodic CSV write.
    counts = {entry.name: entry.num_requests for entry in environment.stats.entries.values()}
    results = {
        "requests": counts, "assignments": assignments, "submissions": len(submitted),
        "last_status": Counter(last_status.values()),
        "waiting_at_stop": len(waiting), "completed_wait_seconds": wait_seconds,
        "failures": environment.stats.total.num_failures,
    }
    if day:
        results["live_judges"] = len(last_status)
        results["first_batch_seconds"] = sorted(day.first_requests.values())
    if name == "full-event":
        results.update(ballots=ballots, finish_seen=bool(final_status), final_status=final_status)
        if final_status:
            # A judge's last individual poll may predate the final dashboard.
            results["waiting_at_stop"] = final_status["waiting"] + final_status["awaiting_submissions"]
    if login_starts:
        results["login_dispatch_ms"] = (max(login_starts) - min(login_starts)) * 1000
    if burst_starts:
        results["burst_dispatch_ms"] = (max(burst_starts) - min(burst_starts)) * 1000
    Path(os.environ["PERF_REPORT"]).write_text(json.dumps(results, indent=2))


class JudgeUser(EventUser):
    fixed_count = scenario.judges
    path = live + "/judge"

    def on_start(self):
        self.index = next(judge_ids)
        self.rng = random.Random(seed + self.index)
        if "sessions" in data:
            self.client.cookies.set("judge_session", data["sessions"][self.index], path="/api")
        else:
            if day:
                day.checked_in[self.index].wait()
            if day or name == "opening":
                login_starts.append(monotonic())
            self.request("POST", "/api/judge-access/redeem", "Judge login",
                         {"event_id": data["join"], "code": data["codes"][self.index]})
        self.batch = None
        self.cooldown = 0
        if day:
            day.practice(self.request, self.rng)
            self.cooldown = day.live_at + day.delays[self.index]
        if name == "burst":
            authenticated.add(self.index)
            if len(authenticated) == scenario.judges:
                gate.set()
            if not gate.wait(timeout=25):
                raise RuntimeError("Burst sign-in barrier timed out")
            burst_starts.append(monotonic())
            self.acquire()
        else:
            self.refresh()

    def schedule_poll(self, view, *, mutation=False):
        # The historical control only reset the deadline after a status GET.
        if fixed_polling and mutation:
            return
        slow = view.get("status") in ("judging", "closed", "building_complete", "workload_limit")
        delay = 30 if polling == "30s" or (slow and not view.get("paused")) else 10
        self.poll_at = monotonic() + (5 if fixed_polling else delay)

    def acquire(self):
        if day:
            day.first_requests.setdefault(self.index, monotonic() - day.live_at)
        view = self.request("POST", self.path + "/batch", "Acquire batch", {})
        last_status[self.index] = view["status"]
        self.schedule_poll(view, mutation=True)
        assignments[view["status"]] += 1
        self.batch = view["attempt"]
        if self.batch:
            if len({p["table"] for p in self.batch["projects"]}) != 5:
                raise RuntimeError("Invalid assignment")
            if self.index in waiting:
                wait_seconds.append(monotonic() - waiting.pop(self.index))
            if name != "opening":
                self.plan_visit()
        elif view["status"] in ("waiting", "awaiting_submissions", "insufficient_teams"):
            waiting.setdefault(self.index, monotonic())

    def refresh(self):
        view = self.request("GET", self.path, "Judge status")
        last_status[self.index] = view["status"]
        current = view["attempt"]
        previous = self.batch
        self.batch = current
        if current:
            if name != "opening" and (not previous or previous["id"] != current["id"]):
                self.plan_visit()
        elif view["status"] == "ready" and monotonic() >= self.cooldown:
            self.acquire()
            if not fixed_polling:
                return  # Use the new assignment’s deadline.
        elif view["status"] in ("waiting", "awaiting_submissions", "insufficient_teams"):
            waiting.setdefault(self.index, monotonic())
        elif view["status"] in ("workload_limit", "building_complete", "closed"):
            waiting.pop(self.index, None)
        self.schedule_poll(view)

    def plan_visit(self):
        start = max(monotonic(), self.cooldown)
        delay = self.rng.uniform(5, 10) if accelerated else self.rng.uniform(180, 300)
        self.visit_at = start + delay
        # One typing burst halfway through a visit, followed by the UI debounce.
        self.notes_at = start + delay / 2 + 0.7

    def save(self, notes_only):
        batch = self.batch
        path = self.path + "/batches/" + batch["id"]
        progress = {key: batch[key] for key in ("notes", "outcomes", "version", "ranking")}
        position = progress["outcomes"].index(None)
        if notes_only:
            progress["notes"] += f"\nProject {position + 1}: demo notes."
            self.notes_at = float("inf")
        else:
            progress["outcomes"][position] = "evaluated"
        label = "Autosave notes" if notes_only else "Save visit"
        view = self.request("PATCH", path, label, progress)
        self.schedule_poll(view, mutation=True)
        updated = view["attempt"]
        if (updated["version"] != batch["version"] + 1 or updated["notes"] != progress["notes"]
                or updated["outcomes"] != progress["outcomes"]):
            raise RuntimeError("Saved progress differs from request")
        self.batch = updated
        if notes_only:
            return
        if None in updated["outcomes"]:
            self.plan_visit()
            return
        progress.update(version=updated["version"], ranking=self.rng.sample(range(1, 6), 3))
        view = self.request("POST", path + "/submit", "Submit ranking", progress)
        if view["last_batch_state"] != "submitted" or batch["id"] in submitted:
            raise RuntimeError("Unexpected submission result")
        self.schedule_poll(view, mutation=True)
        submitted.add(batch["id"])
        if name == "full-event":
            ballots.append({"judge": self.index, "tables": [p["table"] for p in batch["projects"]],
                            "ranking": progress["ranking"]})
            if len(ballots) % 30 == 0 or len(ballots) == MAX_BATCHES:
                print(f"Submitted {len(ballots)}/{MAX_BATCHES} batches", flush=True)
        last_status[self.index] = view["status"]
        self.batch = None
        self.cooldown = monotonic() + 10
        if view["status"] in ("ready", "waiting", "awaiting_submissions", "insufficient_teams"):
            self.acquire()

    def wait_time(self):
        if name == "burst":
            return 60
        deadline = self.poll_at
        if day and last_status[self.index] == "ready" and self.index not in day.first_requests:
            deadline = min(deadline, self.cooldown)
        if self.batch and name != "opening":
            deadline = min(deadline, self.notes_at, self.visit_at)
        return max(0, deadline - monotonic())

    @task
    def step(self):
        if name == "burst":
            return
        if monotonic() >= self.poll_at:
            self.refresh()
        if name == "opening":
            return
        # Keep polling while the judge waits to press the first request button.
        if (day and last_status[self.index] == "ready" and self.index not in day.first_requests
                and monotonic() >= self.cooldown):
            self.acquire()
        if self.batch and monotonic() >= self.notes_at:
            self.save(True)
        elif self.batch and monotonic() >= self.visit_at:
            self.save(False)


class OrganizerUser(EventUser):
    fixed_count = scenario.organizers
    weight = 0  # No organizer slots in the synchronized burst.

    def on_start(self):
        self.index = next(organizer_ids)
        self.role = "dashboard" if name in ("dashboard-1", "dashboard-15") else organizer_role(self.index)
        self.tick = 0
        # Bound concurrent memory-intensive password checks on the local machine.
        try:
            with password_checks:
                self.organizer_login(self.index)
            if day and self.index == 0:
                day.coordinate(self.request)
        except Exception:
            if day and self.index == 0:
                # No other user can open the gates after a coordinator failure.
                spawn(self.environment.runner.quit)
            raise

    def wait_time(self):
        return 4 if self.role == "portal" and self.tick % 16 >= 8 else 5

    @task
    def inspect(self):
        if day and not day.live.is_set():
            self.request("GET", day.base + "/practice/organizer", "Practice roster")
            return
        self.tick += 1
        if self.role == "portal" and self.tick % 16 >= 8:
            self.request("GET", f"{live}/judges/{self.judge}/portal", "Judge portal")
            return
        path = "/dashboard" if self.tick == 1 else "/dashboard?poll=true"
        dashboard = self.request("GET", live + path, "Dashboard")
        if dashboard["event_status"] != "live" or len(dashboard["teams"]) != 331:
            raise RuntimeError("Unexpected dashboard")
        if name == "full-event" and self.index == 0 and not final_status and finished(dashboard):
            final_status.update(j["status"] for j in dashboard["judges"])
            print("No active or eligible batches left. Checking final scores.", flush=True)
            spawn(self.environment.runner.quit)
            return
        if self.role == "portal":
            judges = dashboard["judges"]
            self.judge = judges[(self.index + self.tick) % len(judges)]["id"]
        elif self.role == "log":
            self.request("GET", live + "/batch-log", "Batch log")
        elif self.role == "roster" and self.tick % 6 == 1:
            page = ("teams", "judges")[(self.tick // 6 + self.index) % 2]
            self.request("GET", f"/api/events/{data['event']}/{page}", page.title())
