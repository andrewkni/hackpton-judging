from itertools import count

from gevent import sleep
from gevent.event import Event
from locust import task

from users import EventUser, codes, data, live

login_order = count()
ready = Event()


class JudgeUser(EventUser):
    fixed_count = 4

    def on_start(self):
        self.request("POST", "/api/judge-access/redeem", "Judge login",
                     {"event_id": data["join"], "code": next(codes)})
        self.path = live + "/judge"
        if data.get("opening"):
            position = next(login_order)
            if position + 1 == self.fixed_count:
                ready.set()
            if not ready.wait(timeout=35):
                raise RuntimeError("Timed out waiting for all four judge logins")
            if data["opening"] == "staggered":
                sleep(5 * position)
        self.batch = self.request("POST", self.path + "/batch", "Acquire batch", {})["attempt"]
        if not self.batch or len(self.batch["projects"]) != 5:
            raise RuntimeError("Expected a five-project batch")

    @task
    def evaluate(self):
        view = self.request("GET", self.path, "Judge status")
        if self.batch is None:
            if view["last_batch_state"] != "submitted":
                raise RuntimeError("Submission missing")
            return
        batch = self.batch
        path = self.path + "/batches/" + batch["id"]
        outcomes = batch["outcomes"]
        position = outcomes.index(None)
        outcomes[position] = "evaluated"
        progress = {"version": batch["version"], "outcomes": outcomes,
                    "ranking": [], "notes": f"Visited {position + 1}"}
        updated = self.request("PATCH", path, "Save visit", progress)["attempt"]
        if updated["notes"] != progress["notes"] or updated["outcomes"] != outcomes:
            raise RuntimeError("Progress was not saved")
        self.batch = updated
        if position == 4:
            progress.update(version=updated["version"], ranking=[1, 2, 3])
            result = self.request("POST", path + "/submit", "Submit ranking", progress)
            if result["last_batch_state"] != "submitted":
                raise RuntimeError("Submission not acknowledged")
            self.batch = None


class OrganizerUser(EventUser):
    fixed_count = 1

    def on_start(self):
        self.organizer_login(1)

    @task
    def dashboard(self):
        result = self.request("GET", live + "/dashboard", "Dashboard")
        if (result["event_status"], len(result["teams"]), len(result["judges"])) != ("live", 331, 90):
            raise RuntimeError("Unexpected dashboard state")
