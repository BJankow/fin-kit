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

3. If `id -u` or `id -g` does not print 1000, write your numbers to
   `deploy/compose/.env`, because the password files are readable by their owner only:

   ```
   DATABASE_UID=1001
   DATABASE_GID=1001
   TUBE_UID=1001
   TUBE_GID=1001
   ```

## Start

Build Tube's image first, and again after every change of its code:

```bash
deploy/compose/tube/build.sh
docker compose -f deploy/compose/compose.yml up -d
```

Then open <http://localhost:8090>. To follow YouTube channels, add them on its
[Insights page](../../services/tube/README.md#follow-a-channel).

## Check

```bash
docker compose -f deploy/compose/compose.yml ps -a
```

Every service should show `(healthy)`, and `tube-migration` should show `Exited (0)`: it
prepares the tables and ends.

## Stop

```bash
docker compose -f deploy/compose/compose.yml down
```

The data stays in each module's `data/`.

## Change a port

Ports have defaults in each module's `.env.example`. To change one, write it to
`deploy/compose/.env`, for example `GLANCE_PORT=8095`, and start again.
