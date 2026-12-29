"""Offline regression tests for the smoke report checks."""
import unittest

from run import validate, validate_requests


class SmokeChecks(unittest.TestCase):
    def setUp(self):
        self.dashboard = {
            "event_status": "live",
            "judges": [{"batch": None, "completed_batches": int(i < 4)} for i in range(90)],
            "teams": [{"submitted": int(i < 20), "pending": 0,
                       "points": [3, 2, 1, 0, 0][i % 5] if i < 20 else 0} for i in range(331)],
        }
        counts = {"Judge login": 4, "Organizer login": 1, "Acquire batch": 4,
                  "Save visit": 20, "Submit ranking": 4, "Judge status": 96, "Dashboard": 24}
        self.rows = [{"Name": name, "Request Count": str(count), "Failure Count": "0"}
                     for name, count in counts.items()]

    def test_success(self):
        validate_requests(self.rows)
        validate(self.dashboard)

    def test_incomplete_workflow(self):
        with self.assertRaises(RuntimeError):
            validate_requests(self.rows[:-1])

    def test_failed_request(self):
        self.rows[0]["Failure Count"] = "1"
        with self.assertRaises(RuntimeError):
            validate_requests(self.rows)

    def test_pending_visit(self):
        self.dashboard["teams"][0]["pending"] = 1
        with self.assertRaises(RuntimeError):
            validate(self.dashboard)

    def test_missing_points(self):
        self.dashboard["teams"][0]["points"] = 0
        with self.assertRaises(RuntimeError):
            validate(self.dashboard)

    def test_one_judge_submitted_twice(self):
        self.dashboard["judges"][0]["completed_batches"] = 2
        self.dashboard["judges"][1]["completed_batches"] = 0
        with self.assertRaises(RuntimeError):
            validate(self.dashboard)
