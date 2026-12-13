# Database

Back to [README](../../../README.md).

One PostgreSQL for all modules, from the official image. Each module creates its own
tables; Tube's are described in [its README](../../../services/tube/README.md). Start it as
in [Docker Compose](../README.md).

## Look inside

```bash
docker compose -f deploy/compose/compose.yml exec database psql -U fin_kit fin_kit
```

A client on this machine connects to `localhost:5432`, database and user `fin_kit`, with
the password from `data/secrets/db_password`.

## Back up

```bash
(umask 077; docker compose -f deploy/compose/compose.yml exec -T database pg_dump -U fin_kit fin_kit > fin_kit.sql)
```

## Good to know

- The data is in `data/postgres/`, which git ignores. `git clean -x` deletes it.
- The password is set only when the database is first created. Changing the file later does
  not change the password, it only locks the modules out.
- Moving to the next major version of PostgreSQL needs a backup and a restore, because the
  data format changes.
