"""Select a batch from eligible teams while the caller holds the event lock."""

import os
from importlib.util import find_spec

__all__ = ["Candidate", "select_batch"]

_require_native = os.getenv("REQUIRE_NATIVE_SELECTOR") == "1"
_benchmark = os.getenv("PERF_SELECTOR") if os.getenv("PERF_ENABLED") == "1" else None
if _benchmark == "python" and _require_native:
    raise RuntimeError("Python benchmark conflicts with REQUIRE_NATIVE_SELECTOR")
if _require_native or _benchmark == "native" or (
    _benchmark != "python" and find_spec(__name__ + "._native") is not None
):
    from ._native import Candidate, select_batch
else:
    from .reference import Candidate, select_batch

if _require_native or _benchmark:
    print(f"Batch selector loaded: {select_batch.__module__}", flush=True)
