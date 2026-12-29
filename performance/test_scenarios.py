"""Workload checks that run without Docker or Locust."""
from collections import Counter
import unittest
from unittest.mock import Mock, patch

from run import stage_sessions, validate_event
from scenarios import SCENARIOS, organizer_role


class ScenarioChecks(unittest.TestCase):
    def test_roster(self):
        self.assertEqual(SCENARIOS["expected"].users, 105)
        self.assertEqual(SCENARIOS["double"].users, 210)
        self.assertEqual(SCENARIOS["stress"].users, 500)
        self.assertEqual(Counter(map(organizer_role, range(15))),
                         {"dashboard": 8, "log": 3, "roster": 2, "portal": 2})

    @patch("run.time.sleep")
    def test_staged_logins(self, sleep):
        client = Mock()
        def redeem(path, json):
            if client.post.call_count in (181, 362):
                return Mock(status_code=429)
            return Mock(**{"raise_for_status.return_value.cookies": {"judge_session": json["code"]}})

        client.post.side_effect = redeem
        users = {"join": "local", "codes": list(range(429))}
        stage_sessions(client, users, 429)
        self.assertEqual(users["sessions"], list(range(429)))
        self.assertEqual(client.post.call_count, 431)
        self.assertEqual([call.args for call in sleep.call_args_list], [(301,), (301,)])

    def setUp(self):
        self.dashboard = {
            "event_status": "live",
            "judges": [{"batch": {"resolved": 0} if i < 66 else None,
                        "completed_batches": 0} for i in range(90)],
            "teams": [{"pending": 0, "submitted": 0, "points": 0} for _ in range(331)],
        }
        self.report = {
            "failures": 0, "requests": {"Judge login": 90, "Acquire batch": 90},
            "submissions": 0, "waiting_at_stop": 24,
            "assignments": {"judging": 66, "waiting": 24},
        }

    def test_waiting_is_success_in_burst(self):
        validate_event("burst", self.report, self.dashboard)

    def test_missing_burst_request(self):
        self.report["requests"]["Acquire batch"] -= 1
        with self.assertRaises(RuntimeError):
            validate_event("burst", self.report, self.dashboard)

    def test_in_progress_at_cutoff(self):
        self.report["requests"].update({"Organizer login": 15, "Dashboard": 45, "Judge status": 250,
                                        "Save visit": 1, "Autosave notes": 2})
        self.dashboard["judges"][0]["batch"]["resolved"] = 1
        self.dashboard["teams"][0]["pending"] = 1
        validate_event("expected", self.report, self.dashboard)
        self.dashboard["teams"][0]["pending"] = 0
        with self.assertRaises(RuntimeError):
            validate_event("expected", self.report, self.dashboard)

    def test_lost_submission(self):
        self.report["requests"].update({"Organizer login": 15, "Dashboard": 45, "Judge status": 250,
                                        "Submit ranking": 1})
        self.report["submissions"] = 1
        with self.assertRaises(RuntimeError):
            validate_event("expected", self.report, self.dashboard)
