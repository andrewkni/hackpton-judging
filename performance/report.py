"""Group comparable validated runs and show median [min–max] across repetitions."""
import argparse
import json
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
from statistics import median


def percentile(values, fraction=0.95):
    return sorted(values)[ceil(len(values) * fraction) - 1]


def spread(values):
    if not values:
        return "—"
    if len(values) == 1:
        return f"{values[0]:,.2f}"
    return f"{median(values):,.2f} [{min(values):,.2f}–{max(values):,.2f}]"


def load_run(path):
    def read(filename):
        return json.loads((path / filename).read_text())

    window = read("validated.json")
    config = read("config.json")
    requests = read("requests.json")
    remote = config["target"] == "render"
    rows = [] if remote else [json.loads(line) for line in (path / "resources.jsonl").read_text().splitlines()]
    resources = {}
    for key in sorted(set().union(*rows) - {"at", "seconds"}):
        samples = [row[key] for row in rows if key in row]
        resources[key] = {"mean": sum(samples) / len(samples), "peak": max(samples)}
    if (path / "workflow.json").exists():
        flow = read("workflow.json")
        waits = flow["completed_wait_seconds"]
        resources["waiting at stop"] = {"count": flow["waiting_at_stop"]}
        resources["new submissions"] = {"count": flow["submissions"]}
        for status, count in flow["assignments"].items():
            resources["batch response / " + status] = {"count": count}
        if "live_judges" in flow:
            resources["judges reaching live"] = {"count": flow["live_judges"]}
            resources["login spread (s)"] = {"peak": flow["login_dispatch_ms"] / 1000}
            presses = flow["first_batch_seconds"]
            resources["first request after live start (s)"] = {
                "count": len(presses), "p50": median(presses), "p95": percentile(presses),
            }
            resources["judges requesting in first minute"] = {"count": sum(t <= 60 for t in presses)}
        if "ballots" in flow:
            ballots = flow["ballots"]
            reviews = Counter(t for b in ballots for t in b["tables"])
            resources["judges submitting"] = {"count": len({b["judge"] for b in ballots})}
            resources["verified reviews"] = {"count": sum(reviews.values())}
            resources["verified points"] = {"count": 6 * len(ballots)}
            resources["elapsed minutes"] = {"mean": (window["end"] - window["start"]) / 60}
            for table in range(1, 332):
                if reviews[table] < 4:
                    resources[f"below target / table {table} reviews"] = {"count": reviews[table]}
        if waits:
            resources["completed waits (s)"] = {"p50": median(waits), "p95": percentile(waits)}
    if remote:
        if "Aggregated" not in requests:
            raise ValueError(f"Incomplete run: {path}")
        return config, {"HTTP": requests, "Resources": resources, "Server": {}}
    timings = defaultdict(list)
    with (path / "timings.jsonl").open() as lines:
        for line in lines:
            record = json.loads(line)
            if window["start"] <= record["at"] <= window["end"]:
                for key, value in record.items():
                    if key.endswith("_ms") or key in ("sql_count", "availability_cache_reads",
                                                        "availability_cache_rebuilds"):
                        timings[record["endpoint"] + " / " + key].append(value)
    if not timings or not rows or "Aggregated" not in requests:
        raise ValueError(f"Incomplete run: {path}")
    stages = {key: {"count": len(v), "p50": median(v), "p95": percentile(v), "sum": sum(v)}
              for key, v in timings.items()}
    return config, {"HTTP": requests, "Resources": resources, "Server": stages}


def publish(paths, destination):
    grouped = defaultdict(list)
    for path in paths:
        config, tables = load_run(path)
        grouped[json.dumps(config, sort_keys=True)].append((path, tables))
    lines = ["# Judging measurements", "",
             "Each row shows one run or the median [min–max] of repeated runs. "
             "Latency is in milliseconds unless labeled otherwise. Missing values have no samples.", "",
             "CPU uses 100% per core. Memory is in MiB. HTTP bytes count response bodies. "
             "Server stages overlap. Sums include concurrent work. SQL counts are unitless. "
             "Lock query time includes SQL execution and network time.", ""]
    for group, runs in grouped.items():
        cfg = json.loads(group)
        lines += ["## {scenario} · {target} · {state} · {profile} · {seconds}s".format(**cfg), "",
                  f"Runs {', '.join(path.name for path, _ in runs)}", ""]
        if cfg["scenario"] == "full-event":
            lines += ["The duration in the heading is the time limit. See elapsed minutes for actual runtime.", ""]
        if cfg.get("polling") in ("30s", "adaptive", "fixed"):
            lines += [f"Judge polling — {cfg['polling']}", ""]
        if cfg["target"] == "render":
            lines += [f"{cfg['origin']} · seed {cfg['seed']} · shared organizer session",
                      "Check billed bandwidth in Render. CPU and memory charts may require paid compute.", ""]
        else:
            lines += [f"Commit {cfg['commit'][:12]}{' (dirty)' if cfg['dirty'] else ''} · seed {cfg['seed']} · "
                  f"{cfg['workers']} worker · {cfg['selector']} · {cfg['cores']} logical CPUs · "
                  f"{cfg['ram_mib']} MiB RAM", ""]
        for table, fields in [
            ("HTTP", ["requests", "failures", "rps", "response_bytes", "p50", "p95", "p99"]),
            ("Resources", ["mean", "peak", "count", "p50", "p95"]),
            ("Server", ["count", "p50", "p95", "sum"]),
        ]:
            if not any(tables[table] for _, tables in runs):
                continue
            lines += ["| " + " | ".join([table, *fields]) + " |", "| --- |" + " ---: |" * len(fields)]
            keys = sorted(set().union(*(tables[table] for _, tables in runs)))
            if table == "Server":
                keys.sort(key=lambda k: (k.endswith("sql_count"),
                                         -median(t[table][k]["sum"] for _, t in runs if k in t[table])))
            for key in keys:
                values = [t[table][key] for _, t in runs if key in t[table]]
                cells = [spread([v[f] for v in values if f in v]) for f in fields]
                lines.append("| " + " | ".join([key, *cells]) + " |")
            lines.append("")
    destination.write_text("\n".join(lines))
    print(f"Report written to {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("-o", type=Path, required=True)
    args = parser.parse_args()
    publish(args.runs, args.o)
