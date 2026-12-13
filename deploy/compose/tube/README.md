# Tube in Compose

Back to [README](../../../README.md).

Runs [Tube](../../../services/tube/README.md) next to the [database](../database/README.md).
First start: [Docker Compose](../README.md).

## Build

```bash
docker compose -f deploy/compose/compose.yml up -d --build tube
```

The build reads from git which commit last changed Tube and writes it into the image, so
every result can say what produced it. Commit first. A build with uncommitted changes works,
but its results are marked, because nobody can look up later what produced them.

## Use a local model

With `provider = "local"`, Tube asks a server on this machine, outside Docker. With LM Studio:

```bash
lms server start --bind 172.17.0.1 --port 1234
lms load qwen/qwen3.8-27b --context-length 32768 --gpu max
```

- `172.17.0.1` is this machine as containers see it (`ip addr show docker0`). On the default
  `127.0.0.1` Tube cannot reach the server, and `0.0.0.0` would open it to the whole network.
  The server has no password, so every container on this machine can use it.
- The context must hold the instructions, the transcript and the answer. With `max_tokens` at
  16000, 32768 fits transcripts about twice as long as the longest one so far.
- This model fills a 24 GB graphics card while it is loaded. `lms unload --all` frees it.
- Repeat both commands after a restart of the machine. Until then Tube waits, and tries
  again at each check.
- Another address goes to `LOCAL_LLM_URL` in `deploy/compose/tube/.env`.

## See what it is doing

```bash
docker compose -f deploy/compose/compose.yml logs -f tube
```

## Good to know

- `tube-migration` creates and updates the tables before Tube starts, then ends.
- The provider and the model cannot be changed here. They are tracked in git, see
  [Tube](../../../services/tube/README.md#change-the-model-or-the-instructions).
- Tube has no login and is published only on this machine.
- `data/secrets/` holds the API keys. Git ignores it, and `git clean -x` deletes it.
