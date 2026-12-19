# Glance

Back to [README](../../../README.md).

The panel of fin-kit, with three pages: **Insights**, the first, shows what followed YouTube
channels say about companies, on Tube's Signals and Newest tabs; **Sources** shows where that
comes from and how it is processed, on Tube's Channels and Jobs tabs; and **World** shows
exchange rates, prices and news. It is the
ready-made [Glance](https://github.com/glanceapp/glance) image, so there is no code here,
only settings. Start it as in [Docker Compose](../README.md).

## Change what it shows

Everything on the page is in [config/glance.yml](config/glance.yml). Glance reloads
it on save; refresh the browser to see the change.

- **A stock, currency or index:** add its Yahoo Finance symbol to a `markets` list.
  Warsaw stocks end in `.WA`, German ones in `.DE`, London ones in `.L`.
- **News:** add an RSS address to a `feeds` list.
- **YouTube channels:** use "Add a channel" and the Remove buttons on the Channels tab of
  Sources. They belong to [Tube](../tube/README.md), whose pages are shown inside Insights and
  Sources.

## Good to know

- Insights and Sources say "Tube is not running" when Tube does not answer. World works
  without it. The text is in [config/glance.yml](config/glance.yml).
- Sources opens on Tube's Channels tab: the channels, what waits to be processed, each reader's
  last day, and whether LM Studio answers, with the command that starts it when it does not.
- Each page shows only its own Tube tabs: Insights Signals and Newest, Sources Channels and Jobs.
- Insights and Sources open Tube by its name, `tube.fin-kit.localhost`, so they need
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
