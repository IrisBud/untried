#!/usr/bin/env python3
"""Reproducible evaluation script running ``untried`` on 5 pinned open-source Python projects.

Usage:
    uv run python scripts/eval_oss.py
    uv run python scripts/eval_oss.py --project flask --project httpx
    uv run python scripts/eval_oss.py --discover-only
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORKDIR = REPO_ROOT / ".oss-eval"


@dataclass(frozen=True)
class ProjectSpec:
    name: str
    repo_url: str
    commit: str
    install_args: tuple[str, ...]
    source_paths: tuple[str, ...]
    pytest_args: tuple[str, ...]
    safe_to_try: tuple[str, ...]
    max_runs: int = 12


PROJECTS: tuple[ProjectSpec, ...] = (
    ProjectSpec(
        name="flask",
        repo_url="https://github.com/pallets/flask.git",
        commit="49943b5a94413a530761350f04e896f76e8d620e",
        install_args=("-e", ".", "pytest", "python-dotenv", "asgiref"),
        source_paths=("src",),
        pytest_args=(),
        safe_to_try=("FLASK_DEBUG", "FLASK_RUN_FROM_CLI", "FLASK_SKIP_DOTENV"),
        max_runs=10,
    ),
    ProjectSpec(
        name="click",
        repo_url="https://github.com/pallets/click.git",
        commit="600d7720ea0f32a8e51ae09a75836234e101158c",
        install_args=("-e", ".", "pytest"),
        source_paths=("src",),
        pytest_args=(),
        safe_to_try=("TERM",),
        max_runs=10,
    ),
    ProjectSpec(
        name="rich",
        repo_url="https://github.com/Textualize/rich.git",
        commit="7d1483398facc2a90e7dd247cf5a355980fb2d97",
        install_args=("-e", ".", "pytest", "attrs"),
        source_paths=("rich",),
        pytest_args=(),
        safe_to_try=("TTY_INTERACTIVE", "TTY_COMPATIBLE", "TERM", "FORCE_COLOR"),
        max_runs=10,
    ),
    ProjectSpec(
        name="structlog",
        repo_url="https://github.com/hynek/structlog.git",
        commit="3403c4e52671e1945ba2cd354f5b69589c17ef38",
        install_args=(
            "-e",
            ".",
            "pytest",
            "pytest-asyncio",
            "pretend",
            "freezegun",
            "simplejson",
            "rich",
            "better-exceptions",
            "time-machine",
        ),
        source_paths=("src",),
        pytest_args=("tests",),
        safe_to_try=("FORCE_COLOR", "NO_COLOR"),
        max_runs=10,
    ),
    ProjectSpec(
        name="typer",
        repo_url="https://github.com/fastapi/typer.git",
        commit="317e29c5faaa9e6d0607706f5a5c663f9262e473",
        install_args=("-e", ".", "pytest", "rich", "shellingham", "coverage"),
        source_paths=("typer",),
        pytest_args=(
            "tests/test_rich_utils.py",
            "tests/test_completion",
            "tests/test_tracebacks.py",
        ),
        safe_to_try=(),
        max_runs=10,
    ),
)


def _run(
    cmd: list[str], *, cwd: Path | None = None, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check)


def _ensure_checkout(spec: ProjectSpec, workdir: Path) -> Path:
    dest = workdir / spec.name
    if not (dest / ".git").exists():
        dest.mkdir(parents=True, exist_ok=True)
        _run(["git", "init", "-q"], cwd=dest)
        _run(["git", "remote", "add", "origin", spec.repo_url], cwd=dest)
    head = _run(["git", "rev-parse", "HEAD"], cwd=dest, check=False)
    if head.returncode != 0 or head.stdout.strip() != spec.commit:
        print(f"[{spec.name}] fetching {spec.commit[:10]}...", file=sys.stderr)
        _run(["git", "fetch", "--depth", "1", "origin", spec.commit], cwd=dest)
        _run(["git", "checkout", "-q", "--force", "FETCH_HEAD"], cwd=dest)
    return dest


def _ensure_venv(spec: ProjectSpec, project_dir: Path) -> Path:
    venv_dir = project_dir / ".venv"
    py_bin = venv_dir / "bin" / "python"
    marker = venv_dir / ".untried_installed"
    if not py_bin.is_file():
        print(f"[{spec.name}] creating venv...", file=sys.stderr)
        _run(["uv", "venv", "--python", "3.12", str(venv_dir)], cwd=project_dir)
    if not marker.is_file():
        print(f"[{spec.name}] installing dependencies...", file=sys.stderr)
        res = _run(
            ["uv", "pip", "install", "--python", str(py_bin), *spec.install_args],
            cwd=project_dir,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"pip install failed for {spec.name}:\n{res.stderr}")
        marker.write_text("ok\n", encoding="utf-8")
    return py_bin


def _evaluate_one(
    spec: ProjectSpec,
    workdir: Path,
    *,
    discover_only: bool,
) -> dict[str, Any]:
    project_dir = _ensure_checkout(spec, workdir)
    py_bin = _ensure_venv(spec, project_dir)

    report_path = workdir / f"{spec.name}_report.json"
    cfg_path = workdir / f"{spec.name}_untried.toml"
    safe_list = () if discover_only else spec.safe_to_try
    cfg_lines = [
        f"source_paths = {json.dumps(list(spec.source_paths))}",
        f"safe_to_try = {json.dumps(list(safe_list))}",
        f"max_runs = {spec.max_runs}",
        "timeout_seconds = 90",
    ]
    cfg_path.write_text("\n".join(cfg_lines) + "\n", encoding="utf-8")

    cmd = [
        sys.executable,
        "-m",
        "untried",
        "run",
        str(project_dir),
        "--config",
        str(cfg_path),
        "--python",
        str(py_bin),
        "--report-path",
        str(report_path),
        "--format",
        "json",
        "--fail-on",
        "none",
    ]
    if spec.pytest_args:
        cmd.append("--")
        cmd.extend(spec.pytest_args)

    print(f"[{spec.name}] running untried...", file=sys.stderr)
    res = subprocess.run(cmd, cwd=REPO_ROOT, text=True, capture_output=True, check=False)
    if res.stderr.strip():
        for line in res.stderr.strip().splitlines():
            print(f"[{spec.name}] {line}", file=sys.stderr)
    if not report_path.is_file():
        raise RuntimeError(
            f"untried did not write report for {spec.name} (exit={res.returncode}):\n"
            f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    data: dict[str, Any] = json.loads(report_path.read_text(encoding="utf-8"))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate untried on 5 pinned OSS projects.")
    parser.add_argument("--workdir", type=Path, default=DEFAULT_WORKDIR)
    parser.add_argument("--project", action="append", default=[])
    parser.add_argument("--discover-only", action="store_true")
    args = parser.parse_args()

    selected = [p for p in PROJECTS if not args.project or p.name in args.project]
    args.workdir.mkdir(parents=True, exist_ok=True)

    summary_out: dict[str, Any] = {}
    for spec in selected:
        data = _evaluate_one(spec, args.workdir, discover_only=args.discover_only)
        summary_out[spec.name] = {
            "commit": spec.commit,
            "watch_exit_code": data["watch_exit_code"],
            "watch_test_count": data["watch_test_count"],
            "watch_failed_count": data["watch_failed_count"],
            "summary": data["summary"],
            "settings": [
                {
                    "name": s["name"],
                    "sensitive": s["sensitive"],
                    "import_time": s["import_time"],
                    "observed_values": s["observed_values"],
                    "domain_known": s["domain_known"],
                    "candidate_values": s["candidate_values"],
                    "untried_values": s["untried_values"],
                    "reader_tests_count": len(s["reader_tests"]),
                    "trials": s["trials"],
                }
                for s in data["settings"]
            ],
        }

    print(json.dumps(summary_out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
