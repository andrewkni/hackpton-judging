"""Share short-lived dashboard snapshots within one API worker."""
from functools import lru_cache
from threading import Lock
from time import monotonic
from uuid import UUID

from fastapi import Request


class DashboardCache:
    def __init__(self, parent=None):
        self.parent = parent
        self.build_lock = Lock()
        self.invalidated = 0
        self.snapshot = None

    def read(self, build):
        # Only readers wait. A writer can invalidate an in-flight
        # build without blocking on its SQL or holding up its own commit.
        with self.build_lock:
            if self.snapshot is not None:
                started, expires, data = self.snapshot
                if (self.parent or self).invalidated < started and monotonic() < expires:
                    return data
            started = monotonic()
            data = build()
            if (self.parent or self).invalidated < started:
                self.snapshot = started, monotonic() + 2, data
            return data


@lru_cache(maxsize=128)
def building_cache(event_cache: DashboardCache, building_id: UUID, target: int):
    # Separate locks and lifetimes, shared event-wide invalidation clock.
    return DashboardCache(parent=event_cache)


@lru_cache(maxsize=32)
def dashboard_cache(event_id: UUID):
    return DashboardCache()


async def invalidate_dashboard(request: Request):
    yield
    # Runs after the endpoint's transaction commits and before the response.
    event_id = request.path_params.get("event_id")
    if event_id and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        dashboard_cache(UUID(str(event_id))).invalidated = monotonic()
