# Changelog

All notable changes to `untried` are documented here.

## [0.1.0] - 2026-12-26

### Added

- Step 1 (`Watch`): pytest observer capturing `os.environ`, `os.getenv`, and `pydantic-settings` reads per test and at import time, plus test-phase environment mutations and transitive module-to-test import mapping.
- Step 2 (`Compare`): deterministic Python AST analyzer extracting finite candidate values from comparisons, `match` statements, dictionary lookups, `Enum`/`StrEnum`, `Literal` types, `pydantic-settings` `BaseSettings` classes, cross-module bindings, and `os.environ` aliases; reports `unknown` when domains cannot be inferred.
- Step 3 (`Try`): isolated fresh pytest process per `(setting, value)` with opt-in `safe_to_try`, sensitive name/value redaction, default Python IPv4/IPv6 socket guard, baseline flakiness check, `could_not_try` detection for self-setting tests, and neutral separation of `project_crash` / `collection_error` vs `test_assertion`.
- CLI commands `untried run` and `untried report` with terminal text and JSON output, run-count preview, `--max-runs`, `--dry-run`, `--python`, and CI exit codes (`--fail-on`).
- Planted sample project (`examples/sample_app/`) with automated end-to-end tests and reproducible evaluation script (`scripts/eval_oss.py`) covering five pinned open-source Python projects (`docs/findings.md`).
