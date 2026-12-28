"""Select a batch from eligible teams while the caller holds the event lock."""

from importlib.util import find_spec
from typing import NamedTuple

if find_spec(__name__ + "._native") is not None:
    from ._native import Candidate, select_batch
else:
    class Candidate(NamedTuple):
        team_number: int
        table_number: int
        submitted: int
        pending: int

    def select_batch(candidates: list[Candidate], size: int) -> list[int]:
        if len(candidates) < size:
            return []
        return [team.team_number for team in candidates[:size]]
