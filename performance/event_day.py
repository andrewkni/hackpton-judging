"""One organizer checks judges in. Each judge observes the live transition via the API."""
from random import Random
from time import monotonic

from gevent import sleep
from gevent.event import Event


class EventDay:
    def __init__(self, data, timing, seed):
        self.base = f"/api/events/{data['event']}"
        self.building = data["building_id"]
        self.ids = data["judge_ids"]
        self.timing = timing
        self.checked_in = [Event() for _ in self.ids]
        self.live = Event()
        rng = Random(seed)
        self.arrivals = [(i + rng.random()) * timing.arrivals / len(self.ids) for i in range(len(self.ids))]
        self.delays = [rng.uniform(0, timing.first_wave) for _ in self.ids]
        self.first_requests = {}

    def coordinate(self, request):
        start = monotonic()
        print("Starting gradual judge check-in", flush=True)
        for i, arrival in enumerate(self.arrivals):
            sleep(max(0, start + arrival - monotonic()))
            judge = request("PATCH", f"{self.base}/judges/{self.ids[i]}", "Judge check-in",
                            {"checked_in": True, "building_id": self.building})
            if not judge["checked_in"] or judge["building_id"] != self.building or judge["id"] != self.ids[i]:
                raise RuntimeError("Incorrect check-in")
            self.checked_in[i].set()
        print("Roster checked in. Waiting for practice to finish", flush=True)
        sleep(max(0, start + self.timing.start_live - monotonic()))
        roster = request("POST", self.base + "/practice/organizer", "Practice close", {"open": False})
        completed = {j["id"] for j in roster["judges"] if j["progress"] == "submitted"}
        if roster["open"] or completed != set(self.ids):
            raise RuntimeError(f"Only {len(completed)} judges finished practice")
        result = request("POST", self.base + "/live/start", "Live start", {})
        if result["event_status"] != "live":
            raise RuntimeError("Judging did not start")
        self.live_at = monotonic()
        self.live.set()
        print("Practice verified. Live judging started", flush=True)

    def practice(self, request, rng):
        path = self.base + "/practice"
        finish = None
        completed = False
        while True:
            view = request("POST", path + "/attempt", "Practice status", {})
            if view["event_status"] == "live":
                if not completed or not self.live.wait(timeout=30):
                    raise RuntimeError("Unexpected live transition")
                return
            if finish is None:
                if not view["open"] or not view["attempt"]:
                    raise RuntimeError("Practice unavailable")
                finish = monotonic() + rng.uniform(*self.timing.practice_seconds)
            if not completed and monotonic() >= finish:
                result = request("POST", path + "/complete", "Practice complete", {})
                if not result["attempt"]["submitted_at"]:
                    raise RuntimeError("Missing practice completion")
                completed = True
            sleep(5)
