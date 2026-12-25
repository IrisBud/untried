"""Cache module paired with a test that overrides CACHE_BACKEND itself."""

from __future__ import annotations

import os


def get_cache_backend() -> str:
    backend = os.getenv("CACHE_BACKEND", "memory")
    if backend == "redis":
        raise RuntimeError("redis client unavailable")
    return backend
