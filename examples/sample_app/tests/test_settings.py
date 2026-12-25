from __future__ import annotations

from sample_app.settings import format_log


def test_format_log_contains_message() -> None:
    out = format_log("started")
    assert "started" in out
