"""Select a batch from eligible teams while the caller holds the event lock."""

from importlib.util import find_spec

if find_spec(__name__ + "._native") is not None:
    from ._native import Candidate, select_batch
else:
    from .reference import Candidate, select_batch
