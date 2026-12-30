"""Shared authenticated HTTP helpers for single-process Locust runs."""
import json
import os
from pathlib import Path
from time import monotonic

from locust import HttpUser, constant, events
from locust.exception import StopUser

data = json.loads(Path(os.environ["PERF_MANIFEST"]).read_text())
live = f"/api/events/{data['event']}/live"
codes = iter(data["codes"])


class EventUser(HttpUser):
    abstract = True
    wait_time = constant(5)

    def organizer_login(self, index):
        if "organizer_session" in data:
            self.client.cookies.set("organizer_session", data["organizer_session"], path="/api", secure=True)
            self.request("GET", "/api/organizer-accounts/session", "Organizer session")
        else:
            self.request("POST", "/api/organizer-accounts/login", "Organizer login", data["organizers"][index])

    def request(self, method, path, name, payload=None):
        with self.client.request(method, path, name=name, json=payload, catch_response=True,
                                 timeout=30, allow_redirects=False) as response:
            if response.status_code == 200:
                return response.json()
            response.failure(response.error or f"{name} returned {response.status_code}")
        raise StopUser()


# Locust's last periodic CSV can precede completion of in-flight requests.
started = None


@events.test_start.add_listener
def start_timer(**kwargs):
    global started
    started = monotonic()


@events.test_stop.add_listener
def final_stats(environment, **kwargs):
    duration = monotonic() - started
    stats = environment.stats
    metrics = {}
    for entry in [*stats.entries.values(), stats.total]:
        if entry.num_requests:
            metrics[entry.name] = {
                "requests": entry.num_requests, "failures": entry.num_failures,
                "response_bytes": entry.total_content_length, "rps": entry.num_requests / duration,
                **{f"p{p}": entry.get_response_time_percentile(p / 100) for p in (50, 95, 99)},
            }
    Path(os.environ["PERF_REPORT"]).with_name("requests.json").write_text(json.dumps(metrics, indent=2))
