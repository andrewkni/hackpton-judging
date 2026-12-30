"""Sample the local workload without collecting SQL text or process arguments."""
import json
import re
import subprocess
import time


def memory_mib(value):
    size, unit = re.fullmatch(r"([0-9.]+)([A-Za-z]+)", value.strip()).groups()
    return float(size) * 1024 ** (["B", "KiB", "MiB", "GiB", "TiB"].index(unit) - 2)


def process_stats(pid):
    # POSIX ps reports cumulative CPU time and resident memory in KiB.
    output = subprocess.run(["ps", "-p", str(pid), "-o", "time=,rss="],
                            capture_output=True, text=True)
    if output.returncode == 1:
        return None
    output.check_returncode()
    clock, rss = output.stdout.split()
    days, _, clock = clock.rpartition("-")
    cpu = float(days or 0) * 86400 + sum(float(n) * 60 ** i
                                         for i, n in enumerate(reversed(clock.split(":"))))
    return cpu, int(rss) / 1024


def watch(load, processes, db, container, results):
    processes = {**processes, "locust": load.pid}
    previous = {}
    start = deadline = time.monotonic()
    with (results / "resources.jsonl").open("w") as output:
        while load.poll() is None:
            now = time.monotonic()
            row = {"at": time.time(), "seconds": now - start}
            for name, pid in processes.items():
                sample = process_stats(pid)
                if sample is None:
                    if name != "locust":
                        raise RuntimeError(f"{name} stopped during load")
                    continue
                cpu, row[name + "_mib"] = sample
                if name in previous:
                    last, old_cpu = previous[name]
                    row[name + "_cpu"] = 100 * (cpu - old_cpu) / (now - last)
                previous[name] = now, cpu
            row["connections"], row["active"], row["lock_waiters"], row["oldest_wait_ms"] = db.execute("""
                SELECT count(*), count(*) FILTER (WHERE state = 'active'),
                       count(*) FILTER (WHERE wait_event_type = 'Lock'),
                       coalesce(extract(epoch FROM clock_timestamp() - min(waitstart)) * 1000, 0)::float8
                FROM pg_stat_activity LEFT JOIN (
                    SELECT pid, min(waitstart) AS waitstart FROM pg_locks WHERE NOT granted GROUP BY pid
                ) waiting USING (pid)
                WHERE datname = current_database()
                AND backend_type = 'client backend' AND pid <> pg_backend_pid()
            """).fetchone()
            stats = subprocess.check_output(["docker", "stats", "--no-stream", "--format",
                                             "{{.CPUPerc}} {{.MemUsage}}", container],
                                            text=True, timeout=15).split()
            row["db_cpu"] = float(stats[0].rstrip("%"))
            row["db_mib"] = memory_mib(stats[1])
            output.write(json.dumps(row) + "\n")
            output.flush()
            deadline += 5
            try:
                load.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                pass
    # Retain statement IDs and counters only. Even normalized SQL can contain private text.
    rows = db.execute("""
        SELECT queryid, calls, total_exec_time, rows, shared_blks_read, shared_blks_hit
        FROM pg_stat_statements WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
        ORDER BY total_exec_time DESC LIMIT 25
    """)
    keys = [column.name for column in rows.description]
    records = [dict(zip(keys, row, strict=True)) for row in rows]
    (results / "postgres.json").write_text(json.dumps(records, indent=2))
