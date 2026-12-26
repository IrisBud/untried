# Contributing to `untried`

Thanks for your interest in contributing to `untried`.

## Development setup

Requires Python 3.11+ and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Ojasvi-Poonia/untried.git
cd untried
uv sync
```

Run the full check suite locally before opening a pull request:

```bash
uv run ruff check src tests examples scripts
uv run ruff format --check src tests examples scripts
uv run mypy --strict src tests
uv run pytest
```

## Project layout

```text
src/untried/
  models.py        Immutable dataclasses and JSON schema serialization
  config.py        .untried.toml and [tool.untried] loader
  safety.py        Sensitive name/value classifier and redaction
  _runtime.py      In-process os.environ, os.getenv, and pydantic-settings hooks
  plugin.py        Pytest plugin for phase tracking, node ID normalization, and failure classification
  _pytest_exec.py  Subprocess wrapper installing hooks before pytest collects modules
  watch.py         Step 1 (Watch) runner and static module-to-test importer graph
  compare.py       Step 2 (Compare) AST domain analyzer
  network.py       Python-level IPv4/IPv6 socket guard
  runner.py        Step 3 (Try) planner, baseline flakiness check, and isolated subprocess runner
  report.py        Terminal text / JSON formatters and CI exit codes
  cli.py           Command-line interface (untried run, untried report)
examples/sample_app/  Planted sample project verified by tests/test_sample_app.py
scripts/eval_oss.py   Reproducible evaluation against 5 pinned open-source Python projects
```

## Guidelines

- Write a failing test first for any behavior change or bug fix.
- Keep runtime dependencies minimal (`pytest` only unless there is a strong reason discussed in an issue first).
- Keep all code strictly typed (`mypy --strict src tests`) and formatted with `ruff`.
- Never log or write raw sensitive environment variable values to disk; pass values through `untried.safety.sanitize_value` in memory first.
- Keep pull requests small and focused on one change.

## Finding something to work on

Check the [issue tracker](https://github.com/Ojasvi-Poonia/untried/issues) for issues labeled `good first issue` or `help wanted`, or read [docs/findings.md](docs/findings.md) for concrete gaps uncovered during real-world testing.
