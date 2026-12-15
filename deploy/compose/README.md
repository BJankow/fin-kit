# Docker Compose

Back to [README](../../README.md).

Runs fin-kit on one machine. Needs Docker with the Compose plugin, git and openssl. Every
command runs from the repo root.

## Once per machine

1. Create the database password. The command leaves an existing one alone:

   ```bash
   (umask 077; f=deploy/compose/database/data/secrets/db_password; test -f "$f" || openssl rand -hex 32 | tr -d '\n' > "$f")
   ```

2. Give Tube an LLM to read videos with. Which one is set in git, in
   [model.toml](../../services/tube/src/tube/clients/llm/extraction_config/model.toml):

   - **A local one:** start it as in [Tube in Compose](tube/README.md#use-a-local-model).
   - **OpenRouter, OpenAI, Gemini or Claude:** save its key. The command asks for it and does
     not show it. This is for OpenRouter; the other file names are in
     [Tube](../../services/tube/README.md#providers). Reading videos then costs money.

     ```bash
     (umask 077; printf 'API key: '; read -rs key; printf %s "$key" > deploy/compose/tube/data/secrets/openrouter_api_key)
     ```

3. Create Windmill's passwords: yours, the one for its own database and the one for the
   agents' answers. Existing ones are left alone:

   ```bash
   (umask 077; cd deploy/compose/windmill/data/secrets
    test -f admin_password || openssl rand -hex 16 | tr -d '\n' > admin_password
    test -f agents_password || openssl rand -hex 32 | tr -d '\n' > agents_password
    test -f database_url || printf 'postgres://windmill:%s@database/windmill?sslmode=disable' "$(openssl rand -hex 32)" > database_url)
   ```

4. If `id -u` or `id -g` does not print 1000, write your numbers to
   `deploy/compose/.env`, because the password files are readable by their owner only:

   ```
   DATABASE_UID=1001
   DATABASE_GID=1001
   TUBE_UID=1001
   TUBE_GID=1001
   WINDMILL_UID=1001
   WINDMILL_GID=1001
   ```

## Start

```bash
docker compose -f deploy/compose/compose.yml up -d --build
```

`--build` builds Tube's image again when its code has changed, and takes a moment when it has
not.

Tube and the agents in Windmill also need LM Studio, which runs outside Docker and is started
by hand after every reboot: see [Use a local model](tube/README.md#use-a-local-model). The tile
"Local model" on the Status page turns red when the containers cannot reach it.

Then open <http://fin-kit.localhost>. To follow YouTube channels, add them on its
[Insights page](../../services/tube/README.md#follow-a-channel). Agents and their schedules are in
[Windmill](windmill/README.md), on <http://windmill.fin-kit.localhost>.

## Check

```bash
docker compose -f deploy/compose/compose.yml ps -a
```

Every service should show `(healthy)`. `tube-migration`, `windmill-database` and
`windmill-setup` should show `Exited (0)`: they prepare things and end.

## Stop

```bash
docker compose -f deploy/compose/compose.yml down
```

The data stays in each module's `data/`.

## Change a port

Ports have defaults in each module's `.env.example`. To change one, write it to
`deploy/compose/.env`, for example `GLANCE_PORT=8095`, and start again.
