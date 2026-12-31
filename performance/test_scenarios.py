"""Workload checks that run without Docker or Locust."""
from collections import Counter
from contextlib import nullcontext
import sys
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from run import opening_summary, run_staging, stage_sessions, validate_event, workload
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

    def test_opening_series_reuses_session_and_spaces_trials(self):
        client = object()
        staging = Mock()
        staging.staging_session.return_value = nullcontext(client)
        with (patch.dict(sys.modules, staging=staging),
              patch("run.staging_trial", side_effect=[10, 320, 630]) as trial,
              patch("run.time.monotonic", side_effect=[135, 445]),
              patch("run.time.sleep") as sleep):
            run_staging("opening", "fresh", 42, repeat=3)
        staging.staging_session.assert_called_once()
        self.assertEqual([call.args[0] for call in trial.call_args_list], [client] * 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [180, 180])

    def test_opening_series_stops_after_failed_trial(self):
        staging = Mock()
        staging.staging_session.return_value = nullcontext(object())
        with (patch.dict(sys.modules, staging=staging),
              patch("run.staging_trial", side_effect=RuntimeError("cleanup failed")) as trial,
              self.assertRaisesRegex(RuntimeError, "cleanup failed")):
            run_staging("opening", "fresh", 42, repeat=3)
        trial.assert_called_once()

    def test_opening_requires_all_judges_but_waits_can_skip_acquisition(self):
        self.report["requests"].update({"Organizer session": 15, "Dashboard": 15, "Judge status": 90,
                                        "Acquire batch": 66})
        self.report["last_status"] = {"judging": 66, "waiting": 24}
        self.report["assignments"] = {"judging": 66}
        validate_event("opening", self.report, self.dashboard, organizer_action="Organizer session")
        for change in ({"failures": 1}, {"waiting_at_stop": 23}, {"last_status": {"judging": 66}}):
            with self.assertRaises(RuntimeError):
                validate_event("opening", self.report | change, self.dashboard, organizer_action="Organizer session")

    def test_opening_only_uses_single_wave(self):
        for name, rate in (("opening", "105"), ("expected", "10")):
            command, _ = workload(name, "realistic", SCENARIOS[name].seconds, 42, "users", Path("."), "local")
            self.assertEqual(command[command.index("-r") + 1], rate)
        self.assertEqual(SCENARIOS["opening"].seconds, 120)

    @patch("builtins.print")
    def test_failed_opening_still_has_diagnostics(self, _):
        with TemporaryDirectory() as tmp:
            results = Path(tmp)
            (results / "workflow.json").write_text(json.dumps(self.report | {"failures": 90, "assignments": {},
                                                                            "waiting_at_stop": 0}))
            (results / "requests.json").write_text(json.dumps({
                "Judge login": {"requests": 90, "failures": 90, "p50": 30000, "p95": 30000},
            }))
            opening_summary(results)
            summary = (results / "opening.md").read_text()
            self.assertIn("Judge login | 90 | 90", summary)
            self.assertIn("no samples", summary)
            self.assertFalse((results / "validated.json").exists())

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
