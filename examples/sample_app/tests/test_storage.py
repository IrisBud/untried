from __future__ import annotations

from sample_app.storage import describe_backend


def test_storage_backend() -> None:
    assert describe_backend() == "in-memory"
