"""Compare optimal scores, since equally good batches are randomized."""
from importlib.util import find_spec
from itertools import combinations
from random import Random

import pytest

from optimizer import reference

implementations = [reference]
if find_spec("optimizer._native"):
    from optimizer import _native
    implementations.append(_native)


@pytest.fixture(params=implementations, ids=lambda module: module.__name__)
def selector(request):
    return request.param


@pytest.mark.parametrize("count,size", [(0, 5), (4, 5), (5, 0), (21, 21)])
def test_no_invalid_or_partial_batch(selector, count, size):
    assert selector.select_batch([selector.Candidate(i, i, 0, 0) for i in range(count)], size) == []


def test_shortlist_prioritizes_pending_and_submitted_load(selector):
    pool = [selector.Candidate(i, 100 - i, int(i >= 20), int(5 <= i < 20)) for i in range(60)]
    assert selector.select_batch(pool, 5) == [4, 3, 2, 1, 0]


def test_small_pools_match_exhaustive_pair_counts(selector):
    rng = Random(20261227)
    for count in range(5, 12):
        ids = list(range(100, 100 + count))
        for _ in range(10):
            # Moved teams keep their identities even if every table changes.
            tables = dict(zip(ids, rng.sample(range(1, 60), count), strict=True))
            loads = {i: rng.choice([(0, 0), (1, 0), (0, 1), (1, 1)]) for i in ids}
            history = [rng.sample(ids + [999], 5) for _ in range(6)]
            history.append(history[0])
            pool = [selector.Candidate(i, tables[i], *loads[i]) for i in ids]

            def score(batch, history=history, tables=tables, loads=loads):
                repeats = sum(a in old and b in old for a, b in combinations(batch, 2) for old in history)
                locations = [tables[i] for i in batch]
                return sum(sum(loads[i]) for i in batch), repeats, max(locations) - min(locations)

            chosen = selector.select_batch(pool, 5, history)
            assert len(set(chosen)) == len(chosen) == 5
            assert chosen == sorted(chosen, key=tables.get)
            assert score(chosen) == min(map(score, combinations(ids, 5)))
