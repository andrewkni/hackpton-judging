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


SCENARIOS = {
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
