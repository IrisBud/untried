"""Pytest plugin tracking active test phases, outcomes, and failure origins."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest

from untried._runtime import RuntimeState, classify_source_file


def _canonical_nodeid(item: pytest.Item, project_root: Path) -> str:
    """Return a project-root-relative pytest node ID regardless of pytest rootdir."""
    try:
        rel_file = Path(str(item.path)).resolve().relative_to(project_root).as_posix()
    except ValueError:
        return str(item.nodeid)
    _, sep, rest = str(item.nodeid).partition("::")
    return f"{rel_file}::{rest}" if sep else rel_file


def _classify_exception(
    excinfo: pytest.ExceptionInfo[BaseException],
    root_str: str,
) -> dict[str, Any]:
    """Classify a pytest failure into network_blocked, test_assertion, or project_crash."""
    exc_type = excinfo.type.__name__
    exc_msg = str(excinfo.value)

    if exc_type == "UntriedNetworkBlockedError":
        file_loc, line_loc = _nearest_project_frame_from_tb(excinfo, root_str)
        return {
            "origin": "network_blocked",
            "exception_type": exc_type,
            "message": exc_msg,
            "file": file_loc,
            "line": line_loc,
        }

    is_assertion = excinfo.errisinstance(AssertionError) or exc_type in {
        "Failed",
        "XFailed",
        "AssertionError",
    }

    # Walk traceback from innermost frame outward to determine whether the
    # failure originated inside project source code or inside a test file.
    entries = list(excinfo.traceback)
    innermost_project: tuple[str, int] | None = None
    innermost_test: tuple[str, int] | None = None
    innermost_kind: str | None = None

    for entry in reversed(entries):
        raw_path = str(entry.path)
        in_project, is_test, rel_path = classify_source_file(raw_path, root_str)
        if not in_project:
            continue
        lineno = int(entry.lineno) + 1
        if innermost_kind is None:
            innermost_kind = "test" if is_test else "project"
        if is_test and innermost_test is None:
            innermost_test = (rel_path, lineno)
        elif not is_test and innermost_project is None:
            innermost_project = (rel_path, lineno)

    if is_assertion and innermost_kind == "test":
        file_loc, line_loc = innermost_test if innermost_test is not None else (None, None)
        return {
            "origin": "test_assertion",
            "exception_type": exc_type,
            "message": _first_line(exc_msg),
            "file": file_loc,
            "line": line_loc,
        }

    if innermost_project is not None:
        return {
            "origin": "project_crash",
            "exception_type": exc_type,
            "message": _first_line(exc_msg),
            "file": innermost_project[0],
            "line": innermost_project[1],
        }

    if is_assertion:
        file_loc, line_loc = innermost_test if innermost_test is not None else (None, None)
        return {
            "origin": "test_assertion",
            "exception_type": exc_type,
            "message": _first_line(exc_msg),
            "file": file_loc,
            "line": line_loc,
        }

    file_loc, line_loc = innermost_test if innermost_test is not None else (None, None)
    return {
        "origin": "project_crash",
        "exception_type": exc_type,
        "message": _first_line(exc_msg),
        "file": file_loc,
        "line": line_loc,
    }


def _nearest_project_frame_from_tb(
    excinfo: pytest.ExceptionInfo[BaseException],
    root_str: str,
) -> tuple[str | None, int | None]:
    for entry in reversed(list(excinfo.traceback)):
        in_project, is_test, rel_path = classify_source_file(str(entry.path), root_str)
        if in_project and not is_test:
            return rel_path, int(entry.lineno) + 1
    for entry in reversed(list(excinfo.traceback)):
        in_project, _is_test, rel_path = classify_source_file(str(entry.path), root_str)
        if in_project:
            return rel_path, int(entry.lineno) + 1
    return None, None


def _first_line(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return ""
    return stripped.splitlines()[0][:300]


class UntriedPytestPlugin:
    """In-process pytest plugin registered by ``untried._pytest_exec``."""

    def __init__(self, state: RuntimeState) -> None:
        self._state = state

    def pytest_collection_modifyitems(
        self,
        session: pytest.Session,
        config: pytest.Config,
        items: list[pytest.Item],
    ) -> None:
        root = self._state.project_root
        self._state.collected_tests = [_canonical_nodeid(item, root) for item in items]

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        if not report.failed:
            return
        file_loc: str | None = None
        line_loc: int | None = None
        exc_type: str | None = None
        message = ""

        longrepr = report.longrepr
        reprcrash = getattr(longrepr, "reprcrash", None)
        if reprcrash is not None:
            raw_path = str(getattr(reprcrash, "path", ""))
            in_proj, _is_test, rel_path = classify_source_file(
                raw_path, str(self._state.project_root)
            )
            file_loc = rel_path if in_proj else raw_path
            line_loc = int(getattr(reprcrash, "lineno", 0)) or None
            raw_msg = str(getattr(reprcrash, "message", ""))
            if ":" in raw_msg:
                maybe_type, _, rest = raw_msg.partition(":")
                if maybe_type.strip().isidentifier():
                    exc_type = maybe_type.strip()
                    message = rest.strip()[:300]
                else:
                    message = _first_line(raw_msg)
            else:
                message = _first_line(raw_msg)
        else:
            message = _first_line(str(report.longreprtext))

        self._state.collection_errors.append(
            {
                "nodeid": report.nodeid,
                "file": file_loc,
                "line": line_loc,
                "exception_type": exc_type,
                "message": message,
            }
        )

    def pytest_runtest_setup(self, item: pytest.Item) -> None:
        self._state.current_nodeid = _canonical_nodeid(item, self._state.project_root)
        self._state.current_phase = "setup"

    def pytest_runtest_call(self, item: pytest.Item) -> None:
        self._state.current_nodeid = _canonical_nodeid(item, self._state.project_root)
        self._state.current_phase = "call"

    def pytest_runtest_teardown(self, item: pytest.Item) -> None:
        self._state.current_nodeid = _canonical_nodeid(item, self._state.project_root)
        self._state.current_phase = "teardown"

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(
        self,
        item: pytest.Item,
        call: pytest.CallInfo[Any],
    ) -> Generator[None, Any, None]:
        outcome = yield
        rep: pytest.TestReport = outcome.get_result()
        nodeid = _canonical_nodeid(item, self._state.project_root)

        if rep.when == "setup":
            if rep.failed:
                self._state.test_outcomes[nodeid] = "error"
            elif rep.skipped:
                self._state.test_outcomes[nodeid] = "skipped"
        elif rep.when == "call":
            self._state.test_outcomes[nodeid] = str(rep.outcome)
        elif (
            rep.when == "teardown"
            and rep.failed
            and self._state.test_outcomes.get(nodeid) == "passed"
        ):
            self._state.test_outcomes[nodeid] = "error"

        if rep.failed and call.excinfo is not None and nodeid not in self._state.failure_details:
            self._state.failure_details[nodeid] = _classify_exception(
                call.excinfo,
                str(self._state.project_root),
            )

    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        self._state.current_nodeid = None
        self._state.current_phase = "finished"
