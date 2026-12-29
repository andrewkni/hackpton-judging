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
    "expected": Scenario(90, 15, 1800),
    "double": Scenario(180, 30, 900),
    "stress": Scenario(429, 71, 600),
    "burst": Scenario(90, 0, 60),
    "endurance": Scenario(90, 15, 10800),
}


def organizer_role(index):
    return ("dashboard", "log", "roster", "dashboard", "portal",
            "dashboard", "dashboard", "log", "dashboard", "roster",
            "dashboard", "portal", "dashboard", "log", "dashboard")[index % 15]
