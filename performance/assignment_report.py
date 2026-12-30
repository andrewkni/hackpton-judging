"""Compare opening assignments from validated four-judge staging runs."""
import argparse
import json
from pathlib import Path
from statistics import median

from report import spread

# Disjoint blocks only. Existing parent timers include several of these.
STAGES = (
    "judge_lookup", "active_batch_lookup", "batch_states", "team_summary",
    "availability_build", "readiness", "candidate_build", "history_query",
    "history_build", "selection", "reservation_build", "reservation_flush", "payload",
)


def assignments(log):
    with log.open() as lines:
        for line in lines:
            if "judging_perf" not in line or "{" not in line:
                continue
            row = json.loads(line[line.index("{"):])
            if row.get("kind") == "judging_perf" and row.get("endpoint") == "assign":
                yield row


def opening(path, records):
    config = json.loads((path / "config.json").read_text())
    if (config["target"], config["scenario"], config["judges"]) != ("render", "smoke", 4):
        raise ValueError(f"{path.name}: expected a four-judge Render smoke run")
    window = json.loads((path / "validated.json").read_text())
    rows = sorted((r for r in records if window["start"] <= r["at"] <= window["end"]),
                  key=lambda r: r["at"])
    if len(rows) != 4 or len({r["at"] for r in rows}) != 4:
        raise ValueError(f"{path.name}: expected four distinct assignments, check log coverage")
    required = {s + suffix for s in (*STAGES, "assignment") for suffix in ("_ms", "_cpu_ms", "_sql_ms")}
    required.update(("request_ms", "lock_query_ms", "lock_held_ms", "commit_ms"))
    if any(r["status"] != 200 or required.difference(r) for r in rows):
        raise ValueError(f"{path.name}: failed or incomplete assignments, check deployed timing fields")
    return rows


def summary(label, rows):
    print(f"\n### {label} ({len(rows)} requests)\n")
    print("| Stage | Wall ms [min–max] | CPU ms [min–max] | SQL ms [min–max] | Share |")
    print("| --- | ---: | ---: | ---: | ---: |")
    held = median(r["lock_held_ms"] for r in rows)
    for stage in STAGES:
        wall, cpu, sql = [[r[stage + suffix] for r in rows] for suffix in ("_ms", "_cpu_ms", "_sql_ms")]
        share = median(wall) / held
        flag = " *" if share >= 0.25 else ""
        print(f"| {stage} | {spread(wall)} | {spread(cpu)} | {spread(sql)} | {share:.1%}{flag} |")
    commit = [r["commit_ms"] for r in rows]
    share = median(commit) / held
    flag = " *" if share >= 0.25 else ""
    print(f"| commit | {spread(commit)} | — | — | {share:.1%}{flag} |")
    for key in ("lock_held_ms", "lock_query_ms", "request_ms"):
        print(f"| {key} | {spread([r[key] for r in rows])} | — | — | — |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("runs", type=Path, nargs=3)
    args = parser.parse_args()
    records = list(assignments(args.log))
    groups = [opening(path, records) for path in args.runs]
    rows = [row for group in groups for row in group]
    if len({r["at"] for r in rows}) != 12:
        parser.error("Use three distinct runs with separate assignment records")
    print("Order within each run is by completion. All durations are in ms.\n")
    print("| Run | # | API | Lock query | Held | Handler CPU | Largest measured stage |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for path, group in zip(args.runs, groups, strict=True):
        for i, row in enumerate(group, 1):
            key = max([s + "_ms" for s in STAGES] + ["commit_ms"], key=row.get)
            print(f"| {path.name} | {i} | {row['request_ms']:.2f} | {row['lock_query_ms']:.2f} | "
                  f"{row['lock_held_ms']:.2f} | {row['assignment_cpu_ms']:.2f} | {key} {row[key]:.2f} |")
    print("\n* marks a stage median at least 25% of median lock duration. CPU and SQL overlap wall time.")
    summary("All assignments", rows)
    summary("First per run", [group[0] for group in groups])
    summary("Subsequent", [r for group in groups for r in group[1:]])


if __name__ == "__main__":
    main()
