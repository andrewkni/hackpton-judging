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
                            PERF_PROFILE="realistic", PERF_POLLING="adaptive", PERF_SEED="42", LOCUST_SKIP_MONKEY_PATCH="1"):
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
                self.assertEqual(self.judge.poll_at, 20)
            for status in ("closed", "building_complete", "workload_limit", "judging"):
                self.judge.schedule_poll({"status": status})
                self.assertEqual(self.judge.poll_at, 40)
            self.judge.schedule_poll({"status": "judging", "paused": True}, mutation=True)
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
            self.assertEqual(self.judge.poll_at, 30)
            now.return_value = 30
            self.judge.refresh()
            self.assertEqual(self.workload.wait_seconds, [10])
            self.assertEqual(self.judge.poll_at, 60)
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
