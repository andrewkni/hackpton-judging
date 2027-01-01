"""Workload checks that run without Docker or Locust."""
from collections import Counter
from contextlib import nullcontext
import sys
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from run import opening_summary, run_staging, stage_sessions, validate_event, validate_finish, workload
from scenarios import SCENARIOS, finished, history_batches, organizer_role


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

    def test_finish_requires_no_pending_work_or_eligible_judges(self):
        for judge in self.dashboard["judges"]:
            judge.update(batch=None, status="insufficient_teams")
        self.assertTrue(finished(self.dashboard))
        first = self.dashboard["judges"][0]
        for status in ("ready", "waiting", "awaiting_submissions", "paused"):
            first["status"] = status
            self.assertFalse(finished(self.dashboard))
        first.update(status="workload_limit", batch={"resolved": 5})
        self.assertFalse(finished(self.dashboard))
        first["batch"] = None
        self.dashboard["teams"][0]["pending"] = 1
        self.assertFalse(finished(self.dashboard))

    def test_full_event_rejects_incomplete_runs_and_incorrect_scores(self):
        self.assertEqual(SCENARIOS["full-event"].seconds, 132 * 60)
        ids = list(range(90))
        judges, teams = self.dashboard["judges"], self.dashboard["teams"]
        for i, j in enumerate(judges):
            j.update(id=i, batch=None, status="insufficient_teams")
        for i, team in enumerate(teams, 1):
            team["table"] = i
        ballots = []
        for i, tables in history_batches(264, 90):
            ballots.append({"judge": i, "tables": tables, "ranking": [1, 2, 3]})
            judges[i]["completed_batches"] += 1
            for pos, table in enumerate(tables):
                teams[table - 1]["submitted"] += 1
                teams[table - 1]["points"] += max(0, 3 - pos)
        flow = dict(ballots=ballots, finish_seen=True, submissions=264)
        self.assertEqual(validate_finish(flow, self.dashboard, ids), {328: 3, 329: 3, 330: 3, 331: 3})
        with self.assertRaisesRegex(RuntimeError, "cutoff"):
            validate_finish(dict(flow, finish_seen=False), self.dashboard, ids)
        with self.assertRaisesRegex(RuntimeError, "exhausted early"):
            validate_finish(dict(flow, ballots=ballots[:-1]), self.dashboard, ids)
        teams[0]["points"] -= 1
        teams[1]["points"] += 1
        with self.assertRaisesRegex(RuntimeError, "score disagrees"):
            validate_finish(flow, self.dashboard, ids)
        ballots[1]["judge"] = 0
        ballots[1]["tables"][0] = 1
        with self.assertRaisesRegex(RuntimeError, "same table"):
            validate_finish(flow, self.dashboard, ids)

    def test_event_day_staging_keeps_judges_unchecked_and_codes_aligned(self):
        with patch.dict(sys.modules, httpx=Mock()):
            from staging import populate

        client = Mock()
        codes = [{"judge_id": str(i), "code": f"code-{i}"} for i in reversed(range(90))]
        responses = {
            "/event/buildings": {"id": "hall"},
            "/event/buildings/hall/rooms": {"id": "room"},
            "/event/judges/access-codes/generate": {"codes": codes},
            "/event/practice/organizer": {"open": True, "judges": [{"checked_in": False}] * 90},
        }

        def post(path, **kwargs):
            return Mock(**{"raise_for_status.return_value.json.return_value": responses.get(path, {})})

        client.post.side_effect = post
        fixture = populate(client, "/event", 0, day=True)
        self.assertEqual(fixture["building_id"], "hall")
        self.assertEqual(fixture["codes"], [f"code-{i}" for i in fixture["judge_ids"]])
        paths = {call.args[0] for call in client.post.call_args_list}
        self.assertNotIn("/event/live/start", paths)
        self.assertNotIn("/event/judges/check-in-all", paths)

    def test_event_day_checks_distinct_live_judges_and_scores(self):
        self.report.update(submissions=1, live_judges=90, assignments={"judging": 67})
        self.report["requests"].update({
            "Organizer login": 15, "Dashboard": 15, "Judge status": 200, "Practice complete": 90,
            "Judge check-in": 90, "Practice close": 1, "Live start": 1, "Submit ranking": 1,
            "Autosave notes": 5, "Save visit": 5,
        })
        self.dashboard["judges"][0]["completed_batches"] = 1
        for team, points in zip(self.dashboard["teams"][:5], [3, 2, 1, 0, 0], strict=True):
            team.update(submitted=1, points=points)
        validate_event("event-day", self.report, self.dashboard)
        with self.assertRaisesRegex(RuntimeError, "Incomplete check-in"):
            validate_event("event-day", dict(self.report, live_judges=89), self.dashboard)
        self.dashboard["teams"][5]["points"] = 1
        with self.assertRaisesRegex(RuntimeError, "disagree"):
            validate_event("event-day", self.report, self.dashboard)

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
