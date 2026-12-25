# `untried` v0.1 Design

## 1. Prior Art Verification (checked 2026-12-26)

Before designing `untried`, we verified the closest existing tools to confirm whether the gap has closed:

- **ConfigReach (`sauravsingla/ConfigReach`, PyPI `configreach` 0.9.5):** Still at v0.9.5. Its `trace` command (`src/configreach/_trace_exec.py`) wraps `os.getenv`, `os._Environ.__getitem__`, and `os._Environ.get` and stores only a global set of `(key, sha256_fingerprint)` pairs. It does not attribute reads to individual pytest node IDs, source lines, or import-time reads, does not hook `pydantic-settings` iteration over `os.environ.items()`, and does not detect test-level env overrides. Its `plan` command (`src/configreach/planner.py`) explicitly never executes target code and only prints or exports static test scaffolds.
- **FlagCov (PyPI `flagcov` 0.2.0):** Measures coverage of feature flag variants specifically for Flagsmith (and OpenFeature hooks), weighted by live production traffic. It does not analyze Python source for environment variable domains or re-run pytest against untried values.
- **Ctest / Ctest4J (Sun et al., OSDI 2020; Wang et al., FSE 2024):** Validates configuration changes by running existing tests against new configuration values in Java (Hadoop, HBase, ZooKeeper, Cassandra, JUnit/TestNG via AspectJ). No Python pytest equivalent exists. The paper's key operational findings directly shape this design: tests that explicitly reset/override config parameters must be excluded from attribution, implicit assumptions about default values produce assertion failures that are not software bugs, and selective test re-execution is required to stay fast.

**Conclusion:** The gap has not closed. Automated, safe, per-setting re-execution of affected pytest tests against statically discovered untried environment variable values does not exist in Python.

## 2. Target User

A developer or small engineering team maintaining a Python 3.11+ service or library that already has a `pytest` suite and reads configuration from environment variables (`os.environ`, `os.getenv`, or `pydantic-settings`).

## 3. Main Commands and Output

### `untried run [OPTIONS] [-- PYTEST_ARGS...]`

Runs the three-stage pipeline:

1. **Watch:** Runs `pytest` once under a lightweight observation plugin (`-p untried.plugin` plus a bootstrap `sitecustomize.py` on `PYTHONPATH` to catch import-time reads before pytest plugins load). Records every environment variable read (`name`, `value` or `<redacted>`, `file`, `line`, `test_nodeid` or `import_time=True`, `source_api`) and every test-phase environment write (`os.environ[k] = ...`, `del os.environ[k]`, `monkeypatch.setenv`/`delenv`).
2. **Compare:** Parses Python source files in the project with `ast` (zero AI, deterministic) to discover candidate values from:
   - Comparisons (`==`, `!=`, `in`, `not in`, `.lower()`/`.strip()` normalized forms)
   - `match` / `case` statements (`MatchValue`, `MatchOr`, `MatchSingleton`)
   - Dictionary lookups (`DICT[var]`, `DICT.get(var)`) against statically resolvable dicts
   - `Enum` / `StrEnum` conversions (`Mode(var)`, `Mode[var]`, annotations, member comparisons)
   - `Literal[...]` type annotations
   - `pydantic-settings` `BaseSettings` classes (`env_prefix`, `Field(alias=...)`, `validation_alias`, `Literal`/`Enum`/`bool` fields, defaults, and attribute accesses like `settings.mode == "live"`)
   When finite candidate values cannot be determined statically, the setting's domain is marked **unknown** (never guessed).
3. **Try:** Prints the exact number of planned test runs before starting, honors `--max-runs`, and for each setting explicitly listed in `safe_to_try` (and not blocked by the sensitive/URL/hostname denylist):
   - Selects affected tests: direct reader tests for runtime reads; tests importing the reading module (transitively) for import-time reads, or all collected tests if the module is imported globally (e.g., `conftest.py`), stating the selection method explicitly in the report.
   - Runs a baseline check in a fresh pytest process with the original environment first; tests that fail baseline are marked `flaky_baseline` and never blamed on the new value.
   - Runs each untried value in a **fresh pytest subprocess** with the target variable injected and outbound/TCP/UDP network access blocked by default.
   - Detects when a test overwrites/deletes the variable itself during `setup`/`call` (or prevents project code from seeing the injected value) and reports `could_not_try` rather than a pass.
   - Classifies failures cleanly without calling anything a "bug":
     - `project_crash` / `collection_error`: unhandled exception originating inside project code (or at module import time)
     - `test_assertion`: `AssertionError` / `pytest.fail` raised inside test code
     - `network_blocked`: blocked by `untried`'s socket guard
     - `could_not_try`: test set or masked the variable itself
     - `flaky_baseline`: baseline run with original value failed
     - `timeout`: subprocess exceeded per-run timeout
     - `passed`: test ran with injected value and passed

Persists the redacted JSON report to `.untried/last_run.json` (never writing sensitive values to disk).

### `untried report [OPTIONS]`

Reads `.untried/last_run.json` and renders it in `--format text` (default) or `--format json` without re-running tests.

### Exit Codes

- `0`: Run completed and no outcome matched `--fail-on` (default `--fail-on crash`).
- `1`: One or more findings matched `--fail-on` (`crash` = `project_crash`/`collection_error`, `any-failure` = crash or `test_assertion`, `untried` = any untried value exists, `none` = never fail on findings).
- `2`: Usage error, missing saved report, or baseline Watch execution failure.

### Example Terminal Output

```text
untried v0.1.0 — 3 settings observed, 2 with untried values

Planning 3 trial runs (plus 1 baseline run) across 2 safe settings...

PAYMENT_MODE  [safe to try]
  Read at:     src/billing.py:12 (tests/test_billing.py::test_charge_fee)
  Tried:       sandbox
  Untried:     live
  Trial results:
    live -> CRASH IN PROJECT CODE (KeyError: 'live')
            at src/billing.py:13 in tests/test_billing.py::test_charge_fee

STORAGE_BACKEND  [safe to try, import-time]
  Read at:     src/storage.py:6 (import time; selected 2 tests importing storage)
  Tried:       memory
  Untried:     s3
  Trial results:
    s3 -> CRASH IN PROJECT CODE (ValueError: unsupported backend 's3')
          at src/storage.py:11 in tests/test_storage.py::test_store

CACHE_BACKEND  [safe to try]
  Read at:     src/cache.py:8 (tests/test_cache.py::test_cache_get)
  Tried:       memory
  Untried:     redis
  Trial results:
    redis -> COULD NOT TRY (test set CACHE_BACKEND itself)
             in tests/test_cache.py::test_cache_get

STRIPE_API_KEY  [blocked: sensitive]
  Read at:     src/billing.py:20 (tests/test_billing.py::test_charge_fee)
  Tried:       <redacted>
  Untried:     not analyzed (sensitive)

LOG_FORMAT  [not in safe_to_try]
  Read at:     src/logging_cfg.py:5 (tests/test_logging.py::test_fmt)
  Tried:       plain
  Untried:     unknown
```

## 4. Architecture and Data Flow

```text
pyproject.toml / .untried.toml / CLI flags
                 │
                 ▼
          config.py + safety.py (UntriedConfig, SensitivityPolicy)
                 │
    ┌────────────┴─────────────────────────┐
    ▼                                      ▼
1. watch.py + plugin.py + _bootstrap/   2. compare.py
   Runs pytest once, captures              AST scan over project files
   WatchResult (EnvReadEvent[],            -> dict[str, StaticDomain]
   EnvWriteEvent[], ImportEdge[],          (values, domain_known,
   test_outcomes)                          evidence locations)
    │                                      │
    └──────────────────┬───────────────────┘
                       ▼
                 compare_results()
                 -> list[SettingAnalysis]
                 (observed, candidate, untried,
                  domain_known, sensitive, safe_to_try)
                       │
                       ▼
3. runner.py + network.py + plugin.py
   Builds TrialPlan -> prints run count -> runs baseline +
   isolated subprocess per (setting, untried_value) with network block
   -> RunReport (saved redacted to .untried/last_run.json)
                       │
                       ▼
4. report.py + cli.py
   Renders terminal text or JSON, computes CI exit code
```

### Key Modules (`src/untried/`)

- `models.py`: Immutable dataclasses for `EnvReadEvent`, `EnvWriteEvent`, `WatchResult`, `StaticDomain`, `TrialOutcome`, `TrialResult`, `SettingReport`, `RunReport`, with JSON serialization/deserialization.
- `config.py`: Loads `[tool.untried]` from `pyproject.toml` and/or `.untried.toml`, merged with CLI options (`safe_to_try`, `max_runs`, `timeout_seconds`, `block_network`, `source_paths`, `pytest_args`, `fail_on`).
- `safety.py`: Deterministic denylist for secrets, credentials, tokens, URLs, URIs, and hostnames (checked against both variable names and runtime values before any disk write). Provides `is_sensitive_name`, `is_sensitive_value`, `redact_value`.
- `_bootstrap/sitecustomize.py`: Minimal hook injected via `PYTHONPATH` into watched/trial pytest subprocesses so `os.environ`, `os.getenv`, `pydantic-settings`, and (in trial mode) socket blocking activate *before* pytest imports project modules or `conftest.py`.
- `plugin.py`: Pytest plugin (`-p untried.plugin`) that tracks current test node ID and phase (`setup`/`call`/`teardown`), links env reads and writes to tests, records collected tests and module imports, classifies failure tracebacks into `project_crash` vs `test_assertion` vs `network_blocked`, and flushes redacted JSON events on exit.
- `watch.py`: Orchestrates Step 1 (Watch), merges bootstrap + plugin events, and builds the module-to-test dependency map for import-time reads.
- `compare.py`: Orchestrates Step 2 (Compare) via Python `ast`, extracting finite candidate values and merging them with `WatchResult`.
- `network.py`: Python-level socket guard blocking `AF_INET` / `AF_INET6` `connect`, `connect_ex`, and `sendto` by default during Try runs, raising `UntriedNetworkBlockedError`.
- `runner.py`: Orchestrates Step 3 (Try): builds the `TrialPlan`, prints run counts, checks baselines for flakiness, executes isolated pytest subprocesses with `--max-runs` and per-run timeouts, and produces `RunReport`.
- `report.py`: Formats `RunReport` as clean terminal text or structured JSON and persists/loads `.untried/last_run.json`.
- `cli.py`: `argparse`-based CLI providing `untried run` and `untried report`.

## 5. Safety Boundaries and Known Limitations

- **Opt-in execution only:** Nothing is tried unless listed in `safe_to_try` (in config or `--allow`). With an empty `safe_to_try`, `untried` runs Watch + Compare only and never alters any test result.
- **Hard denylist:** Settings whose names or values match secrets, tokens, URLs, or hostnames are never tried even if listed in `safe_to_try`, and their values are never written to disk (always redacted in memory before writing trace files or `.untried/last_run.json`).
- **What network blocking does NOT stop:** `untried` blocks Python's `socket` module (`connect`, `connect_ex`, `sendto` for IPv4/IPv6). It does **not** stop:
  - External subprocesses spawned by tests or application code (e.g., `curl`, `ssh`, database CLI tools)
  - Native C/Rust extensions that invoke OS `connect(2)` syscalls directly without going through Python's `socket` module
  - Local filesystem writes, deletions, or SQLite/file-backed database mutations
  - Local Unix domain sockets (`AF_UNIX`), IPC, or OS-level side effects

## 6. Explicitly Out of Scope for v0.1

- Feature flag platforms (LaunchDarkly, Flagsmith, Unleash, etc.)
- Application configuration files (`.env`, YAML, JSON, TOML, INI)
- Multi-setting combinatorial / pairwise testing
- Languages other than Python
- Web UI or dashboard
- Any AI / LLM calls
