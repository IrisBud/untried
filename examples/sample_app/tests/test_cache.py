from __future__ import annotations

import pytest
from sample_app.cache import get_cache_backend


def test_cache_sets_own_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CACHE_BACKEND", "memory")
    assert get_cache_backend() == "memory"
