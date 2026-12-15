# <REPO_NAME>

[![CI](https://github.com/brianbaquiran/<REPO_NAME>/actions/workflows/ci.yml/badge.svg)](https://github.com/brianbaquiran/<REPO_NAME>/actions/workflows/ci.yml)
[![Coverage](https://raw.githubusercontent.com/brianbaquiran/<REPO_NAME>/badges/coverage.svg)](https://github.com/brianbaquiran/<REPO_NAME>/actions/workflows/ci.yml)

Short description of `<REPO_NAME>`.

## Development Setup

```powershell
uv sync
uv run pre-commit install
```

Or scaffold a new repository directly from this template with `scripts/new-python-repo.ps1`:

```powershell
.\scripts\new-python-repo.ps1 -Name my-new-project
```

## Checks & Tests

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run python -m unittest discover -s tests -v
```

## License

Copyright (c) 2026 Brian Baquiran. All rights reserved.
