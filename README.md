# untried

`untried` finds the environment-variable configuration values your `pytest` suite has never tried, then safely tries them.

Ordinary code coverage tells you which lines executed. It does not tell you which settings they executed under. Consider:

```python
FEES = {"sandbox": 0}

def calculate_fee() -> tuple[int, str]:
    mode = os.getenv("PAYMENT_MODE", "sandbox")
    fee = FEES[mode]
    label = "LIVE" if mode == "live" else "TEST"
    return fee, label
```

Every line is covered when tests only run with the default `"sandbox"`. Yet `"live"` is handled on the next line and missing from `FEES` — a `KeyError` waiting for production.

## How it works

1. **Watch.** Runs your existing `pytest` suite once and records every environment variable read from project code (`os.environ`, `os.getenv`, and `pydantic-settings`), along with file, line, observed value, and owning test (or import-time module).
2. **Compare.** Statically analyzes your Python source via `ast` (deterministic, offline, no AI) to extract finite candidate values from comparisons (`==`, `!=`, `in`, `not in`), `match` statements, dictionary lookups, `Enum`/`StrEnum`, `Literal` types, and `pydantic-settings` `BaseSettings` classes. When values cannot be determined statically, `untried` reports `unknown` instead of guessing.
3. **Try.** Re-runs only the affected tests in fresh isolated `pytest` subprocesses—one per untried value—for settings you explicitly allow in `safe_to_try`, with network access blocked by default.

## Real example

This repository includes a small sample project at [`examples/sample_app`](examples/sample_app/) whose normal `pytest` suite passes 6/6 tests. Running:

```bash
uv run untried run examples/sample_app
```

produces:

```text
Planning 5 trial run(s) (plus 1 baseline run) across 5 safe setting(s)...
untried v0.1.0 — 7 setting(s) observed, 5 with untried value(s)
Watch: 6 test(s) collected, 0 failed (pytest exit code 0)

APP_BANNER  [not in safe_to_try]
  Read at:     src/sample_app/settings.py:10 (tests/test_settings.py::test_format_log_contains_message)
  Tried:       welcome
  Untried:     unknown
  Note:        unknown domain

APP_LANG  [safe to try]
  Read at:     src/sample_app/billing.py:18 (tests/test_billing.py::test_default_greeting)
  Tried:       en
  Untried:     fr
  Trial results:
    fr -> TEST ASSERTION FAILED (AssertionError: assert 'bonjour' == 'hello')
      at tests/test_billing.py:11 in tests/test_billing.py::test_default_greeting

APP_LOG_FORMAT  [safe to try]
  Read at:     src/sample_app/settings.py:10 (tests/test_settings.py::test_format_log_contains_message)
  Tried:       plain
  Untried:     json
  Trial results:
    json -> PASSED
      in tests/test_settings.py::test_format_log_contains_message

CACHE_BACKEND  [safe to try]
  Read at:     src/sample_app/cache.py:9 (tests/test_cache.py::test_cache_sets_own_env)
  Tried:       memory
  Untried:     redis
  Trial results:
    redis -> COULD NOT TRY (test set CACHE_BACKEND itself at tests/test_cache.py:8)
      at tests/test_cache.py:8 in tests/test_cache.py::test_cache_sets_own_env

PAYMENT_MODE  [safe to try]
  Read at:     src/sample_app/billing.py:11 (tests/test_billing.py::test_calculate_fee_default)
  Tried:       sandbox
  Untried:     live
  Trial results:
    live -> CRASH IN PROJECT CODE (KeyError: 'live')
      at src/sample_app/billing.py:12 in tests/test_billing.py::test_calculate_fee_default

STORAGE_BACKEND  [safe to try, import-time]
  Read at:     src/sample_app/storage.py:7 (import-time read in src/sample_app/storage.py; selected 1 test(s) importing it)
  Tried:       memory
  Untried:     s3
  Trial results:
    s3 -> CRASH IN PROJECT CODE (RuntimeError: s3 bucket configuration missing)
      at src/sample_app/storage.py:15 in tests/test_storage.py::test_storage_backend

STRIPE_API_KEY  [blocked: sensitive]
  Read at:     src/sample_app/billing.py:25 (tests/test_billing.py::test_stripe_key_present)
  Tried:       <redacted>
  Untried:     not analyzed (name looks like a secret or credential)

Summary: 5/5 trial run(s) executed | crashes in project code: 2 | test assertions failed: 1 | could not try: 1 | flaky baseline: 0 | network blocked: 0 | passed: 1
```

To inspect the last run again without running tests:

```bash
uv run untried report examples/sample_app
uv run untried report examples/sample_app --format json
```

## Installation

Requires Python 3.11 or later. Runtime dependencies: only `pytest` (everything else uses the Python standard library).

From source with `uv`:

```bash
git clone https://github.com/Ojasvi-Poonia/untried.git
cd untried
uv sync
uv run untried --version
```

Or install directly into an existing project environment:

```bash
pip install -e /path/to/untried
```

## Configuration

Nothing is tried unless you explicitly opt a setting into `safe_to_try`. Running `untried run` with an empty `safe_to_try` executes Watch and Compare only and never changes test results.

Configure `[tool.untried]` in `pyproject.toml` (or top-level keys in `.untried.toml`):

```toml
[tool.untried]
source_paths = ["src"]
safe_to_try = ["PAYMENT_MODE", "STORAGE_BACKEND"]
max_runs = 20
timeout_seconds = 60
block_network = true
fail_on = "crash"  # crash | any-failure | untried | none
```

Common CLI options:

```bash
# Discover settings and preview planned run count without running trials
untried run --dry-run

# Allow specific settings on the command line and cap trial count
untried run --allow PAYMENT_MODE --max-runs 5

# Pass extra arguments to pytest during Watch
untried run -- -k billing

# JSON output for CI pipelines (exit code 1 on project crashes by default)
untried run --format json --fail-on crash
```

## Safety and limits

`untried` is designed to be conservative, but trying alternative configuration values executes real project code. Know what it protects and what it does **not** protect:

- **Opt-in allowlist:** Only settings listed in `safe_to_try` (or `--allow`) are ever tried.
- **Hard sensitive denylist:** Settings whose names or values look like secrets, credentials, tokens, URLs, IP addresses, or hostnames are never tried—even if listed in `safe_to_try`—and their values are redacted in memory before writing trace files or `.untried/last_run.json`.
- **Default network blocking — and what it does NOT stop:** During trials, `untried` patches Python's `socket` module (`connect`, `connect_ex`, `sendto`, `create_connection`) to block IPv4/IPv6 network connections while leaving `AF_UNIX` sockets working for Python/pytest internals. This guard does **not** stop:
  - External subprocesses spawned by your code or tests (such as `curl`, `git`, `psql`, or other binaries)
  - Native C/Rust extensions that call OS `connect(2)` syscalls directly without going through Python's `socket` module
  - Local filesystem writes, deletions, or local file-backed database changes (e.g. SQLite)
  - Local Unix domain sockets (`AF_UNIX`) or other OS IPC side effects
- **Failure classification is not a bug verdict:** `untried` reports unhandled exceptions inside project code (`CRASH IN PROJECT CODE` / `CRASH AT IMPORT/COLLECTION`) separately from failed assertions in test code (`TEST ASSERTION FAILED`). A test assertion failure often just means the test rightly asserts default behavior. Neither is called a bug.
- **Flaky tests:** Selected tests are re-run with the original environment first; tests that fail baseline are marked `FLAKY BASELINE (not blamed)`.
- **Self-setting tests:** Tests that set or clear the variable themselves (e.g. via `monkeypatch.setenv` or an autouse `conftest.py` fixture) mask the injected value and are reported as `COULD NOT TRY` instead of a pass.
- **v0.1 scope limits:** Environment variables only (`os.environ`, `os.getenv`, `pydantic-settings`). Feature flag services, config files (`.env`, YAML, JSON, TOML), multi-setting combinations, non-Python languages, web dashboards, and AI models are out of scope.

## Real-world evaluation

See [docs/findings.md](docs/findings.md) for the reproducible results of running `untried` on five pinned open-source Python projects (`flask`, `rich`, `click`, `structlog`, `typer`) via `uv run python scripts/eval_oss.py`, including false alarms and projects where it found nothing. See [docs/design.md](docs/design.md) for architecture details.

## Development

```bash
uv sync
uv run ruff check src tests examples scripts
uv run ruff format --check src tests examples scripts
uv run mypy --strict src tests
uv run pytest
```

## License

Apache-2.0. See [LICENSE](LICENSE).
