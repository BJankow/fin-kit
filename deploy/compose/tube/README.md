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

## See what it is doing

```bash
docker compose -f deploy/compose/compose.yml logs -f tube
```

## Good to know

- `tube-migration` creates and updates the tables before Tube starts, then ends.
- Tube calls no model, so it needs no key and no model server. The model is chosen in
  [Windmill](../windmill/README.md#the-model-server).
- Tube starts after `windmill-setup`, which writes `data/secrets/windmill_token`: the token the
  Channels tab's Process buttons start `f/jobs/process_videos` with. It may only start that flow
  and read its runs and schedule. Setup checks it at every start and writes a new one when
  Windmill no longer accepts it; delete the file to force that.
- Tube has no login and is published only on this machine.
