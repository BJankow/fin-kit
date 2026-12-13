# Docker Compose

Back to [README](../../README.md).

Runs fin-kit on one machine. Needs Docker with the Compose plugin. Every command runs
from the repo root.

## Start

```bash
docker compose -f deploy/compose/compose.yml up -d
```

Then open <http://localhost:8090>.

## Check

```bash
docker compose -f deploy/compose/compose.yml ps -a
```

Every service should show `(healthy)`.

## Stop

```bash
docker compose -f deploy/compose/compose.yml down
```

## Change a port

Ports have defaults in each module's `.env.example`. To change one, write it to
`deploy/compose/.env`, for example `GLANCE_PORT=8091`, and start again.
