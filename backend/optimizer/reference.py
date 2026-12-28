"""Pure Python selector for environments without the native extension."""

from typing import NamedTuple
from itertools import combinations
from math import comb
from random import randrange, shuffle


class Candidate(NamedTuple):
    team_number: int
    table_number: int
    submitted: int
    pending: int


def select_batch(candidates: list[Candidate], size: int, history=()) -> list[int]:
    if not 0 < size <= min(len(candidates), 20):
        return []
    pool = list(candidates)
    shuffle(pool)
    pool.sort(key=lambda team: team.submitted + team.pending)
    shortlist = sorted(pool[:20], key=lambda team: team.table_number)
    numbers = {team.team_number for team in shortlist}
    previous = [set(batch) for batch in history if len(numbers.intersection(batch)) >= 2]
    best_score = None
    best = []
    ties = 0
    for batch in combinations(shortlist, size):
        selected = [team.team_number for team in batch]
        score = (
            sum(team.submitted + team.pending for team in batch),
            sum(comb(len(old.intersection(selected)), 2) for old in previous),
            batch[-1].table_number - batch[0].table_number,
        )
        if best_score is None or score < best_score:
            best_score, best, ties = score, selected, 1
        elif score == best_score:
            ties += 1
            if randrange(ties) == 0:
                best = selected
    return best
