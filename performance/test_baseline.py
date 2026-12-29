"""Offline checks for fixture composition, validation, monitoring and reporting."""
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

from monitor import memory_mib
from report import percentile, spread
from run import baseline, validate_event
from scenarios import STATES, baseline_matrix, history_batches


class BaselineTests(unittest.TestCase):
    def test_baseline_command(self):
        with (patch("run.subprocess.run") as checks, patch("run.build_frontend") as build,
              patch("run.run") as run, patch("run.publish") as publish):
            baseline(Path("scratch"), 42)
        self.assertEqual(checks.call_count, 3)
        build.assert_called_once_with(Path("scratch/frontend"))
        self.assertEqual(run.call_args_list[0].args[1], "check")
        self.assertEqual(publish.call_count, 27)
        configurations = [call.args for call in run.call_args_list[1:]]
        expected = [args for args in configurations if args[1] == "expected"]
        self.assertEqual(len(expected), 18)
        self.assertTrue(all(args[2:5] == ("realistic", 1800, 42) for args in expected))
        self.assertEqual(sum(args[6] is not None for args in expected), 9)

    def test_matrix(self):
        runs = Counter(baseline_matrix())
        self.assertEqual(sum(runs.values()), 27)
        for target in ("backend", "frontend"):
            self.assertEqual(runs["burst", target, "fresh"], 3)
            for state in STATES:
                self.assertEqual(runs["expected", target, state], 3)

    def test_history(self):
        for size in (90, 180, 429):
            seen = defaultdict(set)
            visits = Counter()
            for judge, projects in history_batches(237, size):
                self.assertEqual(len(set(projects)), 5)
                self.assertFalse(seen[judge].intersection(projects))
                seen[judge].update(projects)
                visits.update(projects)
            self.assertEqual(set(visits), set(range(1, 332)))
            self.assertLessEqual(max(visits.values()), 4)
            self.assertEqual(sum(visits.values()), 237 * 5)

    def test_prior_history_excluded_from_locust_totals(self):
        report = {"requests": {"Judge login": 90, "Organizer login": 15, "Judge status": 90,
                               "Dashboard": 15, "Submit ranking": 1, "Save visit": 5, "Autosave notes": 5},
                  "submissions": 1, "assignments": {"judging": 1}, "waiting_at_stop": 0, "failures": 0}
        dashboard = {
            "event_status": "live",
            "judges": [{"completed_batches": 1 + (i < 43), "batch": None} for i in range(90)],
            "teams": [{"submitted": 2 + (i < 3), "pending": 0, "points": 2 + (i < 136)}
                      for i in range(331)],
        }
        validate_event("expected", report, dashboard, 132)
        with self.assertRaises(RuntimeError):
            validate_event("expected", report, dashboard, 237)

    def test_units_and_median_range(self):
        self.assertEqual(memory_mib("1.5GiB"), 1536)
        self.assertEqual(memory_mib("512KiB"), 0.5)
        self.assertEqual(percentile(range(1, 101)), 95)
        self.assertEqual(spread([3, 1, 9]), "3.00 [1.00–9.00]")
