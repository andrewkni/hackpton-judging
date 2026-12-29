"""Shared authenticated HTTP helpers for single-process Locust runs."""
import json
import os
from pathlib import Path

from locust import HttpUser, constant
from locust.exception import StopUser

data = json.loads(Path(os.environ["PERF_MANIFEST"]).read_text())
live = f"/api/events/{data['event']}/live"
codes = iter(data["codes"])


class EventUser(HttpUser):
    abstract = True
    wait_time = constant(5)

    def request(self, method, path, name, payload=None):
        with self.client.request(method, path, name=name, json=payload, catch_response=True,
                                 timeout=30, allow_redirects=False) as response:
            if response.status_code == 200:
                return response.json()
            response.failure(response.error or f"{name} returned {response.status_code}")
        raise StopUser()
