"""Exercise the Locust action clocks without a server or real-time sleeps."""
import importlib.util
import json
import os
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


@unittest.skipUnless(importlib.util.find_spec("locust"), "Run with performance/.venv for Locust tests")
class JudgeActions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "users.json"
            manifest.write_text(json.dumps({"event": "test", "codes": []}))
            with patch.dict(os.environ, PERF_MANIFEST=str(manifest), PERF_SCENARIO="expected",
                            PERF_PROFILE="realistic", PERF_POLLING="30s", PERF_SEED="42", LOCUST_SKIP_MONKEY_PATCH="1"):
                import locustfile
                cls.workload = locustfile

    def setUp(self):
        self.workload.waiting.clear()
        self.workload.wait_seconds.clear()
        self.workload.submitted.clear()
        self.judge = object.__new__(self.workload.JudgeUser)
        self.judge.request = Mock()
        self.judge.rng = random.Random(42)
        self.judge.index = 1
        self.judge.batch = None
        self.judge.cooldown = 0

    def test_day_spreads_arrivals_and_only_delays_first_request(self):
        w = self.workload
        day = w.EventDay({"event": "test", "building_id": "hall", "judge_ids": list(range(90))}, w.DAY, 42)
        self.assertEqual(day.arrivals, sorted(day.arrivals))
        self.assertTrue(580 < day.arrivals[-1] - day.arrivals[0] <= 600)
        self.assertTrue(all(0 <= delay <= 60 for delay in day.delays))
        self.assertEqual(w.SCENARIOS["event-day"].seconds, 42 * 60)
        day.live_at = 0
        self.judge.cooldown = 25
        ready = {"status": "ready", "attempt": None}
        waiting = {"status": "waiting", "attempt": None}
        self.judge.request.side_effect = [ready, waiting, ready, waiting]
        with patch.object(w, "day", day), patch.object(w, "monotonic", return_value=0) as now:
            self.judge.refresh()
            for t in (10, 20):
                now.return_value = t
                self.judge.step()
            self.assertEqual(self.judge.wait_time(), 5)
            self.assertEqual(day.first_requests, {})
            now.return_value = 25
            self.judge.step()
            self.assertEqual(self.judge.request.call_args.args[2], "Acquire batch")
            now.return_value = 55
            self.judge.step()
            self.assertEqual(day.first_requests, {1: 25})
            self.assertEqual(self.judge.request.call_count, 4)

    def test_full_event_stops_once_after_exhaustion(self):
        w = self.workload
        organizer = object.__new__(w.OrganizerUser)
        organizer.index, organizer.tick, organizer.role = 0, 0, "dashboard"
        organizer.environment = Mock()
        judges = [{"status": "insufficient_teams", "batch": None} for _ in range(90)]
        organizer.request = Mock(return_value={"event_status": "live", "judges": judges,
                                               "teams": [{"pending": 0}] * 331})
        with (patch.object(w, "name", "full-event"), patch.object(w, "final_status", w.Counter()),
              patch.object(w, "spawn") as spawn):
            judges[0]["status"] = "waiting"
            organizer.inspect()
            spawn.assert_not_called()
            judges[0]["status"] = "workload_limit"
            organizer.inspect()
            organizer.inspect()
            spawn.assert_called_once_with(organizer.environment.runner.quit)
            self.assertEqual(w.final_status, {"insufficient_teams": 89, "workload_limit": 1})

    def test_coordinator_requires_complete_practice(self):
        w = self.workload
        day = w.EventDay({"event": "test", "building_id": "hall", "judge_ids": ["one"]}, w.DAY, 42)
        request = Mock(side_effect=[{"checked_in": True, "building_id": "hall", "id": "one"},
                                    {"open": False, "judges": [{"id": "one", "progress": "in_progress"}]}])
        with patch("event_day.sleep"), self.assertRaisesRegex(RuntimeError, "finished practice"):
            day.coordinate(request)
        self.assertTrue(day.checked_in[0].is_set())
        self.assertFalse(day.live.is_set())
        self.assertEqual(request.call_count, 2)

    def test_opening_keeps_polling_without_visits(self):
        batch = {"id": "one", "projects": [{"table": i} for i in range(5)]}
        self.judge.request.return_value = {"status": "judging", "attempt": batch}
        with patch.object(self.workload, "name", "opening"), patch.object(
                self.workload, "monotonic", return_value=0) as now:
            self.judge.acquire()
            self.assertEqual(self.judge.wait_time(), 30)
            now.return_value = 115
            self.judge.step()
            self.assertEqual(self.judge.request.call_count, 2)
            self.assertEqual(self.judge.request.call_args.args[2], "Judge status")

    def test_poll_during_evaluation(self):
        with patch.object(self.workload, "monotonic", return_value=0):
            self.judge.batch = {"id": "one"}
            self.judge.schedule_poll({"status": "judging"})
            self.judge.plan_visit()
            self.assertTrue(180 <= self.judge.visit_at <= 300)
            self.assertAlmostEqual(self.judge.notes_at, self.judge.visit_at / 2 + 0.7)
            self.assertEqual(self.judge.wait_time(), 30)
            self.judge.notes_at = 3
            self.assertEqual(self.judge.wait_time(), 3)

    def test_poll_policy(self):
        with patch.object(self.workload, "monotonic", return_value=10):
            for status in ("ready", "paused", "waiting", "awaiting_submissions", "insufficient_teams",
                           "not_checked_in", "needs_building"):
                self.judge.schedule_poll({"status": status})
                self.assertEqual(self.judge.poll_at, 40)
            for status in ("closed", "building_complete", "workload_limit", "judging"):
                self.judge.schedule_poll({"status": status})
                self.assertEqual(self.judge.poll_at, 40)
            self.judge.schedule_poll({"status": "judging", "paused": True}, mutation=True)
            self.assertEqual(self.judge.poll_at, 40)

    def test_adaptive_control_polls_waiting_judges_after_ten_seconds(self):
        with patch.object(self.workload, "polling", "adaptive"), patch.object(self.workload, "monotonic", return_value=10):
            self.judge.schedule_poll({"status": "waiting"})
            self.assertEqual(self.judge.poll_at, 20)

    def test_fixed_control_keeps_poll_deadline_across_saves(self):
        with patch.object(self.workload, "fixed_polling", True), patch.object(
                self.workload, "monotonic", return_value=10) as now:
            self.judge.schedule_poll({"status": "judging"})
            now.return_value = 12
            self.judge.schedule_poll({"status": "judging"}, mutation=True)
            self.assertEqual(self.judge.poll_at, 15)

    def test_wait_for_ready_and_resume(self):
        self.judge.request.side_effect = [
            {"status": "waiting", "attempt": None},
            {"status": "ready", "attempt": None},
            {"status": "judging", "attempt": {"id": "two", "projects": [{"table": i} for i in range(5)]}},
        ]
        with patch.object(self.workload, "monotonic", return_value=20) as now:
            self.judge.refresh()
            self.assertEqual(self.judge.request.call_count, 1)
            self.assertEqual(self.judge.poll_at, 50)
            now.return_value = 50
            self.judge.refresh()
            self.assertEqual(self.workload.wait_seconds, [30])
            self.assertEqual(self.judge.poll_at, 80)
            self.assertEqual(self.judge.batch["id"], "two")

    def test_prefetch_keeps_cooldown_and_uses_saved_version(self):
        self.judge.batch = {"id": "one", "version": 9, "notes": "text",
                            "ranking": [], "outcomes": ["evaluated"] * 4 + [None]}
        self.judge.request.side_effect = [
            {"attempt": {"id": "one", "version": 10, "notes": "text", "outcomes": ["evaluated"] * 5}},
            {"last_batch_state": "submitted", "status": "ready"},
            {"status": "judging", "attempt": {"id": "two", "projects": [{"table": i} for i in range(5)]}},
        ]
        with patch.object(self.workload, "monotonic", return_value=100), patch.object(
                self.workload, "accelerated", True):
            self.judge.save(False)
        submit = self.judge.request.call_args_list[1].args[3]
        self.assertEqual(submit["version"], 10)
        self.assertEqual(len(set(submit["ranking"])), 3)
        self.assertEqual(self.judge.batch["id"], "two")
        self.assertEqual(self.judge.poll_at, 130)
        self.assertTrue(115 <= self.judge.visit_at <= 120)
