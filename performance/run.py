"""Provision and tear down private local FastAPI workloads."""
import argparse
import csv
import json
import os
import platform
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from monitor import watch
from scenarios import (DAY_RUNS, FAST_DAY, FAST_FULL_LIMIT, MAX_BATCHES, SCENARIOS, STATES,
                       baseline_matrix, finished)
from servers import API, PROXY, ROOT, BACKEND, FRONTEND, LOCUST, PYTHON, build_frontend, process, servers
from report import publish


def polling_policy(name, polling):
    return {"smoke": "smoke", "burst": "none"}.get(name, polling)


def workload(name, profile, seconds, seed, manifest, results, origin, polling="adaptive"):
    script = "smoke.py" if name == "smoke" else "locustfile.py"
    report = results / "workflow.json"
    load_env = dict(os.environ, PERF_MANIFEST=str(manifest), PERF_PROFILE=profile,
                    PERF_SCENARIO=name, PERF_POLLING=polling, PERF_SEED=str(seed), PERF_REPORT=str(report))
    rate = SCENARIOS[name].users if name in ("opening", *DAY_RUNS) else 10
    command = [LOCUST, "-m", "locust", "-f", script, "--headless",
               "--host", origin, "-u", str(SCENARIOS[name].users), "-r", str(rate),
               "-t", f"{seconds}s", "--stop-timeout", "35", "--only-summary",
               "--csv", str(results / name)]
    return command, load_env


def run(tmp, name, profile, seconds, seed, state="fresh", frontend=None, suite=None, selector="native",
        polling="adaptive"):
    import psycopg
    from cryptography.fernet import Fernet

    scenario = SCENARIOS.get(name)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(4)
    results = ROOT / "results" / run_id
    if scenario:
        results.mkdir()

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()

        config = dict(scenario=name, polling=polling_policy(name, polling), profile=profile, seconds=seconds, seed=seed,
                      judges=scenario.judges, organizers=scenario.organizers, state=state,
                      initial_batches=STATES[state], target="frontend" if frontend else "backend",
                      commit=git("rev-parse", "HEAD"), dirty=bool(git("status", "--porcelain")),
                      platform=platform.platform(), cpu=platform.processor(), cores=os.cpu_count(),
                      ram_mib=os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 2**20,
                      workers=1, selector=selector, python=platform.python_version(), suite=suite)
        (results / "config.json").write_text(json.dumps(config, indent=2))
    password = secrets.token_hex(24)
    url = f"postgresql://judging_perf:{password}@127.0.0.1:5433/judging_perf"
    manifest = tmp / "users.json"
    compose = ["docker", "compose", "-f", str(ROOT / "compose.yaml"), "-p", "judging-perf-" + run_id]
    docker_env = dict(os.environ, PERF_PASSWORD=password)
    env = dict(docker_env, PERF_ENABLED="0", DATABASE_URL=url, APP_ORIGIN=PROXY if frontend else API,
               PERF_STATE=state, PYTHONPATH=str(BACKEND), PERF_SCENARIO=name, PERF_MANIFEST=str(manifest),
               JUDGE_CODE_ENCRYPTION_KEY=Fernet.generate_key().decode())

    def backend(*args):
        subprocess.run([PYTHON, *args], cwd=BACKEND, env=env, check=True)

    if selector == "native":
        backend("-c", "import optimizer._native")
    try:
        subprocess.run([*compose, "up", "-d", "--wait", "db"], env=docker_env, check=True)
        with psycopg.connect(url) as db:
            db.execute("CREATE EXTENSION pg_stat_statements")
            db.execute("SELECT count(*) FROM pg_stat_statements")
        backend("-m", "alembic", "upgrade", "head")
        if name == "check":
            env["RUN_EVENT_REHEARSAL"] = "1"
            backend("-m", "pytest", "-q")
            return
        backend(ROOT / "seed.py")
        users = json.loads(manifest.read_text())
        env.update(PERF_ENABLED="1", PERF_TIMINGS=str(results / "timings.jsonl"),
                   PERF_SELECTOR=selector)
        container = subprocess.check_output([*compose, "ps", "-q", "db"], env=docker_env, text=True).strip()
        with servers(env, frontend) as (client, processes):
            if scenario.judges > 180:
                stage_sessions(client, users, scenario.judges)
                manifest.write_text(json.dumps(users))
            print(f"Running {name} ({profile}, {selector}). Results in {results}", flush=True)
            report = results / "workflow.json"
            command, load_env = workload(name, profile, seconds, seed, manifest, results, env["APP_ORIGIN"], polling)
            with psycopg.connect(url, autocommit=True) as db:
                db.execute("SELECT pg_stat_statements_reset()")
                start = time.time()
                with process(command, cwd=ROOT, env=load_env) as load:
                    watch(load, processes, db, container, results)
                    if name == "opening":
                        opening_summary(results)
                    if load.returncode:
                        raise subprocess.CalledProcessError(load.returncode, command)
                end = time.time()
            client.post("/api/organizer-accounts/login", json=users["organizers"][0]).raise_for_status()
            dashboard = client.get(f"/api/events/{users['event']}/live/dashboard").raise_for_status().json()
            if name == "smoke":
                with (results / "smoke_stats.csv").open(newline="") as stats:
                    validate_requests(csv.DictReader(stats))
                validate(dashboard)
            else:
                validate_event(name, json.loads(report.read_text()), dashboard, STATES[state], judge_ids=users.get("judge_ids"))
            if not (results / "requests.json").exists():
                raise RuntimeError("Missing final request statistics")
            (results / "validated.json").write_text(json.dumps({"start": start, "end": end}))
            return results

    finally:
        subprocess.run([*compose, "down"], env=docker_env, check=True)


def stage_sessions(client, users, count):
    """Respect the shared-IP limit of 180 attempts per five minutes."""
    sessions = []
    for index, code in enumerate(users["codes"][:count]):
        payload = {"event_id": users["join"], "code": code}
        if index and index % 180 == 0:
            # Confirm the next valid account is rate limited outside the measured run.
            if client.post("/api/judge-access/redeem", json=payload).status_code != 429:
                raise RuntimeError("Expected shared-IP throttling after 180 logins")
            print(f"Authenticated {index} judges. Waiting for the next login window.", flush=True)
            time.sleep(301)
        response = client.post("/api/judge-access/redeem", json=payload)
        sessions.append(response.raise_for_status().cookies["judge_session"])
    users["sessions"] = sessions


def opening_summary(results):
    """Keep request diagnostics even when Locust exits on HTTP failures."""
    requests = json.loads((results / "requests.json").read_text())
    flow = json.loads((results / "workflow.json").read_text())
    lines = ["# Opening measurements", "",
             f"Judge login dispatch spread: {flow.get('login_dispatch_ms', 0):.0f} ms",
             f"Assigned: {flow['assignments'].get('judging', 0)} · Waiting: {flow['waiting_at_stop']}",
             f"HTTP failures: {flow['failures']}", "",
             "| Operation | Attempts | Failures | Median ms | p95 ms |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for label in ("Judge login", "Judge status", "Acquire batch", "Organizer login", "Organizer session", "Dashboard"):
        row = requests.get(label)
        if row:
            lines.append(f"| {label} | {row['requests']} | {row['failures']} | {row['p50']:.0f} | {row['p95']:.0f} |")
    p95 = requests.get("Acquire batch", {}).get("p95")
    outcome = "no samples" if p95 is None else ("met" if p95 < 5000 else "missed")
    lines += ["", f"Batch request p95 target under 5 s — {outcome}.",
              "These are client measurements. Only validated.json confirms successful reconciliation and cleanup."]
    summary = "\n".join(lines) + "\n"
    (results / "opening.md").write_text(summary)
    print(summary, flush=True)


def validate_finish(report, dashboard, judge_ids):
    from collections import Counter

    ballots = report["ballots"]
    if not report.get("finish_seen") or not finished(dashboard):
        raise RuntimeError(f"Event did not finish before cutoff ({len(ballots)}/{MAX_BATCHES} batches)")
    if len(ballots) != MAX_BATCHES or report["submissions"] != MAX_BATCHES:
        raise RuntimeError(f"Event exhausted early ({len(ballots)}/{MAX_BATCHES} batches)")
    reviews, points, counts = Counter(), Counter(), Counter()
    seen = set()
    for ballot in ballots:
        judge = judge_ids[ballot["judge"]]
        tables = ballot["tables"]
        counts[judge] += 1
        for table in tables:
            if (judge, table) in seen:
                raise RuntimeError("Judge evaluated the same table twice")
            seen.add((judge, table))
            reviews[table] += 1
        for score, position in enumerate(ballot["ranking"]):
            points[tables[position - 1]] += 3 - score
    if counts != {j["id"]: j["completed_batches"] for j in dashboard["judges"]}:
        raise RuntimeError("Per-judge batch counts disagree")
    short = {}
    for team in dashboard["teams"]:
        table = team["table"]
        if (team["submitted"], team["points"]) != (reviews[table], points[table]):
            raise RuntimeError(f"Review count or score disagrees at table {table}")
        if reviews[table] < 4:
            short[table] = reviews[table]
    print(f"Verified {len(seen)} reviews and {sum(points.values())} points. "
          f"Tables below four reviews (table: count) {short}")
    return short


def validate_event(name, report, dashboard, initial=0, organizer_action="Organizer login", judge_ids=None):
    scenario = SCENARIOS[name]
    counts = report["requests"]
    judges, teams = dashboard["judges"], dashboard["teams"]
    batches = report["submissions"]
    total = initial + batches
    active = [j["batch"] for j in judges if j["batch"]]
    pending = sum(t["pending"] for t in teams)
    if (report["failures"] or dashboard["event_status"] != "live" or len(teams) != 331
            or len(judges) != max(90, scenario.judges)
            or counts.get("Judge login", 0) != (0 if scenario.judges > 180 else scenario.judges)
            or counts.get(organizer_action, 0) != scenario.organizers):
        raise RuntimeError("Incomplete sign-in or incorrect event state")
    if name == "burst":
        if (counts.get("Acquire batch") != 90 or len(active) != 66
                or report["assignments"] != {"judging": 66, "waiting": 24}):
            raise RuntimeError("Expected 66 assignments and 24 waiting judges")
    elif (counts.get("Dashboard", 0) < scenario.organizers
          or counts.get("Judge status", 0) < scenario.judges or (not active and not batches)):
        raise RuntimeError("Missing user activity")
    if name in DAY_RUNS and (
        counts.get("Judge check-in") != scenario.judges or counts.get("Practice complete") != scenario.judges
        or counts.get("Practice close") != 1 or counts.get("Live start") != 1
        or report.get("live_judges") != scenario.judges or not batches
    ):
        raise RuntimeError("Incomplete check-in, practice or live judging")
    if name == "opening" and (
        len(active) != 66 or report["waiting_at_stop"] != 24
        or report["last_status"] != {"judging": 66, "waiting": 24}
        or counts.get("Autosave notes", 0) or pending or batches
    ):
        raise RuntimeError("Expected 66 active batches, 24 waiting judges and no evaluations")
    if (counts.get("Submit ranking", 0) != batches
            or counts.get("Save visit", 0) != 5 * batches + pending
            or counts.get("Autosave notes", 0) < counts.get("Save visit", 0)
            or report["assignments"].get("judging", 0) != batches + len(active)
            or any(j["completed_batches"] > 5 for j in judges)
            or sum(j["completed_batches"] for j in judges) != total
            or sum(t["submitted"] for t in teams) != 5 * total
            or sum(t["points"] for t in teams) != 6 * total
            or any(t["submitted"] + t["pending"] > 4 for t in teams)
            or pending != sum(b["resolved"] for b in active)):
        raise RuntimeError("Dashboard and acknowledged submissions disagree")
    if name == "full-event":
        validate_finish(report, dashboard, judge_ids)
    print(f"Verified {batches} submissions, {len(active)} active batches, "
          f"{report['waiting_at_stop']} waiting judges.")


def validate_requests(rows, organizer_action="Organizer login"):
    counts = {}
    for row in rows:
        if int(row["Failure Count"]):
            raise RuntimeError(f"Request failures in {row['Name']}")
        counts[row["Name"]] = int(row["Request Count"])
    expected = {"Judge login": 4, organizer_action: 1, "Acquire batch": 4,
                "Save visit": 20, "Submit ranking": 4}
    if any(counts.get(name) != count for name, count in expected.items()):
        raise RuntimeError(f"Incomplete smoke workflow: {counts}")
    if counts.get("Dashboard", 0) < 2 or counts.get("Judge status", 0) < 20:
        raise RuntimeError("Missing dashboard or status polls")


def validate(dashboard):
    teams = dashboard["teams"]
    judges = dashboard["judges"]
    if (dashboard["event_status"] != "live" or len(teams) != 331 or len(judges) != 90
            or any(j["batch"] for j in judges)
            or sorted(j["completed_batches"] for j in judges) != [0] * 86 + [1] * 4
            or sum(t["submitted"] for t in teams) != 20 or any(t["pending"] for t in teams)
            or sum(t["points"] for t in teams) != 24):
        raise RuntimeError("Smoke test dashboard totals failed validation")


def baseline(tmp, seed):
    suite = "baseline-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    destination = ROOT / "results" / (suite + ".md")
    run(tmp, "check", None, 0, seed)
    subprocess.run([LOCUST, "-m", "unittest", "discover", "-s", str(ROOT)], check=True)
    subprocess.run(["node", "--test", *sorted((FRONTEND / "tests").glob("*.test.mjs"))],
                   cwd=FRONTEND, check=True)
    subprocess.run(["npm", "run", "typecheck"], cwd=FRONTEND, check=True)
    frontend = tmp / "frontend"
    build_frontend(frontend)
    completed = []
    for name, target, state in baseline_matrix():
        profile = "accelerated" if name == "smoke" else "realistic"
        path = run(tmp, name, profile, SCENARIOS[name].seconds, seed, state,
                   frontend if target == "frontend" else None, suite)
        completed.append(path)
        publish(completed, destination)


def run_staging(name, state, seed, opening=None, polling="adaptive", repeat=1):
    from staging import staging_session

    with staging_session() as client:
        next_start = None
        for index in range(repeat):
            if next_start is not None:
                # Avoid measuring the shared-IP limit instead of login throughput.
                delay = max(0, next_start - time.monotonic())
                print(f"Waiting {delay:.0f}s for the five-minute login window.", flush=True)
                time.sleep(delay)
            if repeat > 1:
                print(f"Opening trial {index + 1} of {repeat}", flush=True)
            started = staging_trial(client, name, state, seed, opening, polling)
            next_start = started + 305


def staging_trial(client, name, state, seed, opening, polling):
    from staging import ORIGIN, rehearsal, verify_rankings

    scenario = SCENARIOS[name]
    profile = "accelerated" if name == "smoke" else "realistic"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(4)
    results = ROOT / "results" / run_id
    config = dict(target="render", origin=ORIGIN, scenario=name, state=state, seed=seed,
                  judges=scenario.judges, organizers=scenario.organizers, seconds=scenario.seconds,
                  profile=profile, initial_batches=STATES[state], polling=polling_policy(name, polling))
    with rehearsal(client, "Benchmark " + run_id, STATES[state], day=name in DAY_RUNS) as data:
        if opening:
            config["opening"] = data["opening"] = opening
        results.mkdir(parents=True)
        (results / "config.json").write_text(json.dumps(config, indent=2))
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "users.json"
            manifest.write_text(json.dumps(data))
            command, env = workload(name, profile, scenario.seconds, seed, manifest, results, ORIGIN, polling)
            print(f"Running {name} on staging. Results in {results}", flush=True)
            started = time.monotonic()
            start = time.time()
            with process(command, cwd=ROOT, env=env) as load:
                load.wait()
                if name == "opening":
                    opening_summary(results)
                if load.returncode:
                    raise subprocess.CalledProcessError(load.returncode, command)
            end = time.time()
        base = f"/api/events/{data['event']}"
        dashboard = client.get(base + "/live/dashboard").raise_for_status().json()
        requests = json.loads((results / "requests.json").read_text())
        if name == "smoke":
            rows = ({"Name": key, "Request Count": value["requests"], "Failure Count": value["failures"]}
                    for key, value in requests.items())
            validate_requests(rows, "Organizer session")
            validate(dashboard)
            verify_rankings(client, base)
        else:
            flow = json.loads((results / "workflow.json").read_text())
            validate_event(name, flow, dashboard, STATES[state], "Organizer session", data.get("judge_ids"))
    (results / "validated.json").write_text(json.dumps({"start": start, "end": end}))
    publish([results], results / "report.md")
    print("Staging validation and cleanup passed.")
    return started


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=[*SCENARIOS, "check", "baseline"])
    parser.add_argument("--repeat", type=int, choices=[1, 2, 3], default=1,
                        help="Render opening trials with one sign-in and separate benchmark events")
    parser.add_argument("--polling", choices=["adaptive", "fixed"], help="Judge status timing (fixed uses 5s)")
    parser.add_argument("--profile", choices=["accelerated", "realistic"])
    parser.add_argument("--duration", type=int, help="override workload duration in seconds")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--state", choices=STATES, default="fresh")
    parser.add_argument("--target", choices=["backend", "frontend", "render"], default="backend")
    parser.add_argument("--selector", choices=["native", "python"], default="native")
    parser.add_argument("--opening", choices=["together", "staggered"],
                        help="After four Render smoke logins, request batches together or five seconds apart")
    args = parser.parse_args()
    if args.repeat != 1 and (args.scenario != "opening" or args.target != "render"):
        parser.error("--repeat requires opening --target render")
    if args.polling and args.scenario in ("smoke", "burst", "opening", "check", "baseline"):
        parser.error("--polling requires an individual workload with judge polling")
    polling = args.polling or "adaptive"
    if args.scenario in DAY_RUNS and (
        args.duration is not None or args.state != "fresh" or polling != "adaptive"
    ):
        parser.error("This rehearsal requires fresh state, adaptive polling and default timing")
    if args.opening and (args.target != "render" or args.scenario != "smoke"):
        parser.error("--opening requires smoke --target render")
    if args.target == "render" and (
        args.scenario not in ("smoke", "opening", "expected", *DAY_RUNS) or args.selector != "native"
        or args.profile or args.duration is not None
    ):
        parser.error("Render supports smoke, opening, event-day, full-event and realistic expected runs with default timing")
    if args.scenario in ("baseline", "check") and args.selector != "native":
        parser.error("This command requires the native selector")
    if args.scenario in ("smoke", "burst", "opening", "baseline", "check"):
        if args.profile or args.duration is not None or args.state != "fresh":
            parser.error("This scenario has fixed timing and starting states")
    if args.scenario in ("baseline", "check") and args.target != "backend":
        parser.error("This command manages its own targets")
    if args.duration is not None and args.duration < 60:
        parser.error("Allow at least 60 seconds for ramp-up and polling")
    if not PYTHON.exists():
        parser.error("Set up backend/.venv first (see docs/setup.md)")
    if Path(sys.prefix) != BACKEND / ".venv":
        os.execv(PYTHON, [str(PYTHON), __file__, *sys.argv[1:]])
    if not LOCUST.exists():
        subprocess.run([PYTHON, "-m", "venv", ROOT / ".venv"], check=True)
    subprocess.run([LOCUST, "-m", "pip", "install", "-q", "-r", ROOT / "requirements.txt"], check=True)
    if args.target == "render":
        run_staging(args.scenario, args.state, args.seed, args.opening, polling, args.repeat)
        return
    with tempfile.TemporaryDirectory(dir=ROOT / "results") as directory:
        tmp = Path(directory)
        if args.scenario == "check":
            run(tmp, "check", None, 0, args.seed)
        elif args.scenario == "baseline":
            baseline(tmp, args.seed)
        else:
            frontend = tmp / "frontend" if args.target == "frontend" else None
            if frontend:
                build_frontend(frontend)
            profile = args.profile or ("accelerated" if args.scenario == "smoke" else "realistic")
            seconds = args.duration or SCENARIOS[args.scenario].seconds
            if args.scenario in DAY_RUNS and profile == "accelerated":
                seconds = FAST_FULL_LIMIT if args.scenario == "full-event" else FAST_DAY.seconds
            path = run(tmp, args.scenario, profile, seconds, args.seed, args.state, frontend,
                       selector=args.selector, polling=polling)
            publish([path], path / "report.md")
    print("Benchmark validation passed.")


if __name__ == "__main__":
    main()
