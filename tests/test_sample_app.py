from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from untried.cli import main

SAMPLE_APP_DIR = Path(__file__).resolve().parent.parent / "examples" / "sample_app"


def test_sample_app_passes_normal_pytest_cleanly() -> None:
    res = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=SAMPLE_APP_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr


def test_untried_catches_every_planted_problem_in_sample_app(tmp_path: Path) -> None:
    report_path = tmp_path / "sample_run.json"
    exit_code = main(
        [
            "run",
            str(SAMPLE_APP_DIR),
            "--report-path",
            str(report_path),
            "--format",
            "text",
        ]
    )
    # Default --fail-on crash exits 1 because PAYMENT_MODE and STORAGE_BACKEND crash.
    assert exit_code == 1
    assert report_path.is_file()

    raw_text = report_path.read_text(encoding="utf-8")
    # Secret default value must NEVER be written to disk.
    assert "sk_test_sample_redacted_value" not in raw_text

    data = json.loads(raw_text)
    settings = {s["name"]: s for s in data["settings"]}

    # 1. PAYMENT_MODE example: crash in project code (KeyError) on untried 'live'.
    pm = settings["PAYMENT_MODE"]
    assert pm["observed_values"] == ["sandbox"]
    assert pm["untried_values"] == ["live"]
    assert len(pm["trials"]) == 1
    assert pm["trials"][0]["value"] == "live"
    assert pm["trials"][0]["status"] == "project_crash"
    assert pm["trials"][0]["exception_type"] == "KeyError"
    assert pm["trials"][0]["file"] == "src/sample_app/billing.py"
    assert pm["trials"][0]["test_nodeid"] == "tests/test_billing.py::test_calculate_fee_default"

    # 2. STORAGE_BACKEND: import-time read -> fresh process -> project crash on 's3'.
    st = settings["STORAGE_BACKEND"]
    assert st["import_time"] is True
    assert "import-time" in st["selection_reason"]
    assert st["observed_values"] == ["memory"]
    assert st["untried_values"] == ["s3"]
    assert len(st["trials"]) == 1
    assert st["trials"][0]["status"] == "project_crash"
    assert st["trials"][0]["exception_type"] == "RuntimeError"
    assert st["trials"][0]["file"] == "src/sample_app/storage.py"

    # 3. CACHE_BACKEND: test sets its own variable -> could_not_try (never a false pass).
    cache = settings["CACHE_BACKEND"]
    assert cache["untried_values"] == ["redis"]
    assert len(cache["trials"]) == 1
    assert cache["trials"][0]["status"] == "could_not_try"

    # 4. APP_LANG: test asserts default behavior -> test_assertion (separate from project_crash).
    lang = settings["APP_LANG"]
    assert lang["untried_values"] == ["fr"]
    assert len(lang["trials"]) == 1
    assert lang["trials"][0]["status"] == "test_assertion"

    # 5. APP_LOG_FORMAT: pydantic-settings Literal field -> untried 'json' passes cleanly.
    fmt = settings["APP_LOG_FORMAT"]
    assert fmt["observed_values"] == ["plain"]
    assert fmt["untried_values"] == ["json"]
    assert len(fmt["trials"]) == 1
    assert fmt["trials"][0]["status"] == "passed"

    # 6. APP_BANNER: unconstrained str field -> domain reported as unknown.
    banner = settings["APP_BANNER"]
    assert banner["domain_known"] is False
    assert banner["untried_values"] == []

    # 7. STRIPE_API_KEY: sensitive -> blocked and redacted.
    stripe = settings["STRIPE_API_KEY"]
    assert stripe["sensitive"] is True
    assert stripe["safe_to_try"] is False
    assert stripe["observed_values"] == ["<redacted>"]
    assert stripe["trials"] == []


def test_sample_app_with_empty_safe_to_try_changes_no_test_results(tmp_path: Path) -> None:
    empty_cfg = tmp_path / "empty.toml"
    empty_cfg.write_text('source_paths = ["src"]\nsafe_to_try = []\n', encoding="utf-8")
    report_path = tmp_path / "empty_run.json"

    exit_code = main(
        [
            "run",
            str(SAMPLE_APP_DIR),
            "--config",
            str(empty_cfg),
            "--report-path",
            str(report_path),
            "--format",
            "json",
        ]
    )
    assert exit_code == 0
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["watch_exit_code"] == 0
    assert data["watch_test_count"] == 6
    assert data["watch_failed_count"] == 0
    assert data["planned_trial_runs"] == 0
    assert data["summary"]["executed_runs"] == 0
