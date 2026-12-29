"""Select a batch from eligible teams while the caller holds the event lock."""

import os
from importlib.util import find_spec

_require_native = os.getenv("REQUIRE_NATIVE_SELECTOR") == "1"
if _require_native or find_spec(__name__ + "._native") is not None:
    from ._native import Candidate, select_batch
else:
    from .reference import Candidate, select_batch

if _require_native:
    print(f"Batch selector loaded: {select_batch.__module__}", flush=True)
