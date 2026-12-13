# Tube in Compose

Back to [README](../../../README.md).

Runs [Tube](../../../services/tube/README.md) next to the [database](../database/README.md).
First start: [Docker Compose](../README.md).

## Build

```bash
deploy/compose/tube/build.sh
```

Use the script, not `docker compose build`: it stamps the image with the commit it was
built from, and the build stops without it. Commit first. A build with uncommitted changes
works, but its results are marked, because nobody can look up later what produced them.

## Follow other channels

Write the whole list to `deploy/compose/tube/.env`:

```
TUBE_CHANNEL_IDS='["UCG4T6bLDq2TdAdRAp2GDOCw", "UC..."]'
```

To get a channel's ID, open its description on YouTube, then "Share channel" and "Copy
channel ID". Then restart Tube:

```bash
docker compose -f deploy/compose/compose.yml up -d tube
```

## See what it is doing

```bash
docker compose -f deploy/compose/compose.yml logs -f tube
```

## Good to know

- `tube-migration` creates and updates the tables before Tube starts, then ends.
- The model cannot be changed here. It is tracked in git, see
  [Tube](../../../services/tube/README.md#change-the-model-or-the-instructions).
- Tube has no login and is published only on this machine.
- `data/secrets/` holds the Anthropic API key. Git ignores it, and `git clean -x` deletes it.
