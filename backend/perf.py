"""Opt-in per-request measurements. Never record arguments, URLs, SQL or bodies."""
import json
import os
import sys
from collections import Counter
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from functools import wraps
from time import perf_counter, process_time, thread_time, time

from sqlalchemy import event
from sqlalchemy.pool import QueuePool

if sys.platform == "linux":
    import resource

ENABLED = os.getenv("PERF_ENABLED") == "1"
_current = ContextVar("request_metrics", default=None)


def elapsed(start):
    return (perf_counter() - start) * 1000


def count(name):
    metrics = _current.get()
    if metrics is not None:
        metrics[name] += 1


def stage(name):
    """Measure a synchronous block on one worker thread, including its SQL."""
    metrics = _current.get() if ENABLED else None
    return _measure_stage(metrics, name) if metrics is not None else nullcontext()


@contextmanager
def _measure_stage(metrics, name):
    sql = metrics["sql_ms"]
    cpu = thread_time()
    start = perf_counter()
    try:
        yield
    finally:
        metrics[name + "_ms"] += elapsed(start)
        metrics[name + "_cpu_ms"] += (thread_time() - cpu) * 1000
        metrics[name + "_sql_ms"] += metrics["sql_ms"] - sql


def timed(key):
    def decorate(fn):
        if not ENABLED:
            return fn

        @wraps(fn)
        def measure(*args, **kwargs):
            metrics = _current.get()
            if metrics is None:
                return fn(*args, **kwargs)
            start = perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                metrics[key] += elapsed(start)

        return measure
    return decorate


class MeasuredPool(QueuePool):
    @timed("checkout_ms")
    def connect(self):
        return super().connect()


def log_request(record):
    # Use counter differences across a window. Requests can overlap.
    record.update(kind="judging_perf", pid=os.getpid(), cpu_seconds=round(process_time(), 6))
    if sys.platform == "linux":
        record["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    for key in record:
        if key.endswith("_ms"):
            record[key] = round(record[key], 3)
    print(json.dumps(record, separators=(",", ":")), flush=True)


class RequestMetrics:
    def __init__(self, app, path):
        self.app = app
        self.path = path

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in ("/", "/health"):
            return await self.app(scope, receive, send)
        metrics = Counter()
        token = _current.set(metrics)
        start = perf_counter()
        status = 500

        async def track_response(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                metrics["response_start_ms"] = elapsed(start)
            await send(message)

        try:
            await self.app(scope, receive, track_response)
        finally:
            _current.reset(token)
            route = scope.get("route")
            if route is not None:
                record = dict(at=time(), endpoint=route.name, status=status,
                              request_ms=elapsed(start), **metrics)
                if self.path:
                    with open(self.path, "a", encoding="utf-8") as output:
                        output.write(json.dumps(record) + "\n")
                else:
                    log_request(record)


def install(app, engine, sessions):
    path = os.getenv("PERF_TIMINGS")
    app.add_middleware(RequestMetrics, path=path)
    if not path:
        print("Performance logging enabled: judging_perf (stdout)", flush=True)

    @event.listens_for(engine, "before_cursor_execute")
    def start_sql(conn, cursor, statement, parameters, context, many):
        context.perf_start = perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def finish_sql(conn, cursor, statement, parameters, context, many):
        metrics = _current.get()
        if metrics is not None:
            duration = elapsed(context.perf_start)
            metrics["sql_ms"] += duration
            metrics["sql_count"] += 1
            if context.execution_options.get("perf_event_lock"):
                metrics["lock_query_ms"] += duration
                conn.info["perf_locked"] = perf_counter()

    @event.listens_for(engine, "commit")
    def start_commit(conn):
        if _current.get() is not None:
            conn.info["perf_commit"] = perf_counter()

    @event.listens_for(engine, "checkin")
    def finish_commit(connection, record):
        metrics = _current.get()
        start = record.info.pop("perf_commit", None)
        locked = record.info.pop("perf_locked", None)
        if metrics is not None and start is not None:
            metrics["commit_ms"] += elapsed(start)
            if locked is not None:
                metrics["lock_held_ms"] += elapsed(locked)

    @event.listens_for(sessions, "after_transaction_create")
    def begin(session, transaction):
        if transaction.parent is None:
            session.info["perf_transaction"] = perf_counter()

    @event.listens_for(sessions, "after_transaction_end")
    def end(session, transaction):
        metrics = _current.get()
        if transaction.parent is None and metrics is not None:
            metrics["transaction_ms"] += elapsed(session.info.pop("perf_transaction"))

    @event.listens_for(sessions, "before_flush")
    def start_flush(session, context, instances):
        context.perf_start = perf_counter()

    @event.listens_for(sessions, "after_flush")
    def finish_flush(session, context):
        metrics = _current.get()
        if metrics is not None:
            metrics["flush_ms"] += elapsed(context.perf_start)
