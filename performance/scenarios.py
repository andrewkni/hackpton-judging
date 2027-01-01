"""Local, single-process workloads. Durations include the spawn ramp."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    judges: int
    organizers: int
    seconds: int

    @property
    def users(self):
        return self.judges + self.organizers


@dataclass(frozen=True)
class DayTiming:
    arrivals: int
    start_live: int
    first_wave: int
    practice_seconds: tuple[int, int]
    judging: int

    @property
    def seconds(self):
        return self.start_live + self.judging


DAY = DayTiming(600, 720, 60, (30, 60), 1800)
FAST_DAY = DayTiming(20, 35, 6, (1, 3), 90)


DAY_RUNS = ("event-day", "full-event")
FULL_LIMIT = DAY.start_live + 120 * 60
FAST_FULL_LIMIT = FAST_DAY.start_live + 300
MAX_BATCHES = 331 * 4 // 5


def finished(dashboard):
    judges = dashboard["judges"]
    return len(judges) == 90 and all(
        not j["batch"] and j["status"] in ("insufficient_teams", "building_complete", "workload_limit")
        for j in judges
    ) and not any(t["pending"] for t in dashboard["teams"])


SCENARIOS = {
    "full-event": Scenario(90, 15, FULL_LIMIT),
    "event-day": Scenario(90, 15, DAY.seconds),
    "smoke": Scenario(4, 1, 120),
    "light": Scenario(21, 4, 600),
    "moderate": Scenario(43, 7, 600),
    "opening": Scenario(90, 15, 120),
    "expected": Scenario(90, 15, 1800),
    "dashboard-1": Scenario(90, 1, 1800),
    "dashboard-15": Scenario(90, 15, 1800),
    "double": Scenario(180, 30, 900),
    "stress": Scenario(429, 71, 600),
    "burst": Scenario(90, 0, 60),
    "endurance": Scenario(90, 15, 10800),
}


def organizer_role(index):
    return ("dashboard", "log", "roster", "dashboard", "portal",
            "dashboard", "dashboard", "log", "dashboard", "roster",
            "dashboard", "portal", "dashboard", "log", "dashboard")[index % 15]


STATES = {"fresh": 0, "mid": 132, "late": 237}


def history_batches(count, judge_count):
    """Round-robin five-project fixtures with no repeated judge/project pair."""
    for batch in range(count):
        yield batch % judge_count, [1 + (batch * 5 + i) % 331 for i in range(5)]


def baseline_matrix():
    for name in ("smoke", "light", "moderate"):
        yield name, "backend", "fresh"
    for _ in range(3):
        for target in ("backend", "frontend"):
            yield "burst", target, "fresh"
            for state in STATES:
                yield "expected", target, state
