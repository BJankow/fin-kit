# Development

Back to [README](../README.md).

## Prerequisites

- git
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs Python

## Setup

```bash
uv sync
uv run pre-commit install
```

## Checks

On every commit, or all at once:

```bash
uv run pre-commit run --all-files
```

- any file: whitespace, end of file, YAML and TOML syntax, large files, private keys and
  other secrets
- Python: ruff (lint with fixes, format), ty (types), import-linter (layers), pytest
  (`services/*/tests/unit`)

## End-to-end tests

Need the database running as in [Docker Compose](../deploy/compose/README.md); not run on
commit. They work in a database of their own and delete it afterwards. The database has no
port on this machine, so they connect to its container's address, which works on Linux only.

```bash
DB_HOST="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' fin-kit-database-1)" \
  DB_PORT=5432 DB_NAME=fin_kit DB_USER=fin_kit \
  DB_PASSWORD="$(cat deploy/compose/database/data/secrets/db_password)" \
  uv run pytest services/*/tests/e2e
```
