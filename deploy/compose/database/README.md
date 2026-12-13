# Database

Back to [README](../../../README.md).

One PostgreSQL for all modules, from the official image. Each module creates its own
tables; Tube's are described in [its README](../../../services/tube/README.md).
[Windmill](../windmill/README.md) has two databases of its own, `windmill` and `agents`. Start it as
in [Docker Compose](../README.md).

## Look inside

```bash
docker compose -f deploy/compose/compose.yml exec database psql -U fin_kit fin_kit
```

It has no port on this machine: only the other modules can connect, over Compose's network.

## Back up

```bash
(umask 077; docker compose -f deploy/compose/compose.yml exec -T database pg_dumpall -U fin_kit > fin_kit.sql)
```

## Good to know

- The data is in `data/postgres/`, which git ignores. `git clean -x` deletes it.
- The password is set only when the database is first created. Changing the file later does
  not change the password, it only locks the modules out.
- Moving to the next major version of PostgreSQL needs a backup and a restore, because the
  data format changes.
