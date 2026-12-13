# Glance

Back to [README](../../../README.md).

The panel of fin-kit, with two pages: **World** shows exchange rates, prices and news,
**Insights** shows new videos from followed YouTube channels. It is the ready-made
[Glance](https://github.com/glanceapp/glance) image, so there is no code here, only
settings. Start it as in [Docker Compose](../README.md).

## Change what it shows

Everything on the page is in [config/glance.yml](config/glance.yml). Glance reloads
it on save; refresh the browser to see the change.

- **A stock, currency or index:** add its Yahoo Finance symbol to a `markets` list.
  Warsaw stocks end in `.WA`, German ones in `.DE`, London ones in `.L`.
- **News:** add an RSS address to a `feeds` list.
- **YouTube channels:** add the channel's ID to the `channels` list on the Insights
  page. On YouTube, open the channel's description, then "Share channel" and "Copy
  channel ID".

## Good to know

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
