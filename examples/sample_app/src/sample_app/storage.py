"""Storage module containing a planted import-time environment read."""

from __future__ import annotations

import os

STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "memory")


def describe_backend() -> str:
    match STORAGE_BACKEND:
        case "memory":
            return "in-memory"
        case "s3":
            raise RuntimeError("s3 bucket configuration missing")
        case _:
            raise ValueError(f"unknown storage backend: {STORAGE_BACKEND}")
