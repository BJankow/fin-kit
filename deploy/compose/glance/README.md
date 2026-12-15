# Glance

Back to [README](../../../README.md).

The panel of fin-kit, with three pages: **World** shows exchange rates, prices and news,
**Insights** shows what followed YouTube channels say about companies, and **Status** shows
whether what they need is running. It is the
ready-made [Glance](https://github.com/glanceapp/glance) image, so there is no code here,
only settings. Start it as in [Docker Compose](../README.md).

## Change what it shows

Everything on the page is in [config/glance.yml](config/glance.yml). Glance reloads
it on save; refresh the browser to see the change.

- **A stock, currency or index:** add its Yahoo Finance symbol to a `markets` list.
  Warsaw stocks end in `.WA`, German ones in `.DE`, London ones in `.L`.
- **News:** add an RSS address to a `feeds` list.
- **YouTube channels:** open the Channels tab on Insights. They belong to
  [Tube](../tube/README.md), whose page is shown inside Insights.

## Good to know

- Insights says "Tube is not running" when Tube does not answer. The rest of the panel
  works without it. The text is in [config/glance.yml](config/glance.yml).
- The tile "Local model" on Status shows whether the containers reach LM Studio, with the
  command that starts it below. Green means only that the server answers: the model may still be
  unloaded. Red also when LM Studio runs on `127.0.0.1`, which containers cannot reach.
- Insights opens Tube by its name, `tube.fin-kit.localhost`, so it needs
  [Caddy](../caddy/README.md) running.
- A dot next to a widget's title means its last update failed. The reason is in the
  log:

  ```bash
  docker compose -f deploy/compose/compose.yml logs glance
  ```

- Reddit refuses anonymous requests with a 403, so its widget needs a
  [registered Reddit app](https://github.com/glanceapp/glance/blob/main/docs/configuration.md#reddit).
- The page has no login and is published only on this machine. Turn on
  [authentication](https://github.com/glanceapp/glance/blob/main/docs/configuration.md#authentication)
  before opening it to other devices.
