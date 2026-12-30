"""Replay synthetic assignments through the Python and native batch selectors."""
import argparse
from collections import Counter
import json
from math import comb
from pathlib import Path
import platform
import random
from statistics import median
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from optimizer import _native, reference

TEAMS, JUDGES, TARGET, SIZE = 331, 90, 4, 5


def event():
    """Complete each batch before assigning the next judge, rotating through judges."""
    reviews = Counter()
    seen = [set() for _ in range(JUDGES)]
    history = []
    for i in range(TEAMS * TARGET // SIZE):
        visited = seen[i % JUDGES]
        eligible = [n for n in range(1, TEAMS + 1) if reviews[n] < TARGET and n not in visited]
        if len(eligible) < SIZE:
            break
        pool = set(eligible)
        previous = [[n for n in batch if n in pool] for batch in history]
        previous = [batch for batch in previous if len(batch) >= 2]
        rows = [(n, n, reviews[n], 0) for n in eligible]
        py = [reference.Candidate(*row) for row in rows]
        cpp = [_native.Candidate(*row) for row in rows]
        yield py, cpp, previous
        batch = reference.select_batch(py, SIZE, previous)
        visited.update(batch)
        reviews.update(batch)
        history.append(batch)


def measure(fn, candidates, history):
    start = perf_counter_ns()
    batch = fn(candidates, SIZE, history)
    return perf_counter_ns() - start, batch


def validate(candidates, history, batches):
    teams = {c.team_number: c for c in candidates}
    loads = sorted(c.submitted + c.pending for c in candidates)
    scores = []
    for batch in batches:
        if len(batch) != SIZE or len(set(batch)) != SIZE or not set(batch) <= teams.keys():
            raise ValueError("Invalid batch")
        tables = [teams[n].table_number for n in batch]
        load = sum(teams[n].submitted + teams[n].pending for n in batch)
        if tables != sorted(tables) or load != sum(loads[:SIZE]):
            raise ValueError("Incorrect visit order or review load")
        penalty = sum(comb(len(set(old).intersection(batch)), 2) for old in history)
        scores.append((load, penalty, tables[-1] - tables[0]))
    # A tie across the cutoff can give each implementation a different shortlist.
    if len(loads) <= 20 or loads[19] < loads[20]:
        if scores[0] != scores[1]:
            raise ValueError("Different scores on the same shortlist")
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    random.seed(args.seed)
    cases = list(event())
    selectors = (reference.select_batch, _native.select_batch)
    for case in cases[::25]:
        for j, fn in enumerate(selectors):
            fn(case[j], SIZE, case[2])
    print(f"Replaying {len(cases)} assignments per round", flush=True)
    results = []
    for r in range(args.rounds):
        times = [[], []]
        matched = 0
        for i, case in enumerate(cases):
            batches = [None, None]
            for j in ((0, 1) if (i + r) % 2 == 0 else (1, 0)):
                elapsed, batches[j] = measure(selectors[j], case[j], case[2])
                times[j].append(elapsed)
            matched += validate(case[0], case[2], batches)
        py, cpp = [sum(t) / 1e6 for t in times]
        print(f"Round {r+1}: Python {py:.2f} ms, C++ {cpp:.2f} ms, {py/cpp:.2f}x", flush=True)
        results.append(dict(python_ns=times[0], cpp_ns=times[1], matched_scores=matched))
    py, cpp = [median(sum(row[key]) for row in results) / 1e6 for key in ("python_ns", "cpp_ns")]
    print(f"Median total: Python {py:.2f} ms, C++ {cpp:.2f} ms, {py/cpp:.2f}x speedup "
          f"({100*(1-cpp/py):.2f}% less selection time)")
    print(f"Equal scores on {matched} fixed shortlists per round")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(dict(seed=args.seed, python=sys.version,
            platform=platform.platform(), candidates=[len(c[0]) for c in cases],
            history_sizes=[len(c[2]) for c in cases], rounds=results), indent=2) + "\n")


if __name__ == "__main__":
    main()
