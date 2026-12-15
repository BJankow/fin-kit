# fin-kit

Self-hosted investing toolkit: tools to quickly track and summarize the current
state of the financial world.

It follows chosen YouTube channels and forums, in Polish and English, and pulls out
which stocks, ETFs and crypto they mention, whether they are bullish or bearish, and
why. Every claim links to its source, and every creator is scored by how their past
calls turned out.

This is a research helper, not financial advice.

What gets built, and in what order: [Development plan](docs/development-plan.md).

## Launch

- [Docker Compose](deploy/compose/README.md) - once per machine: secrets, build, start
- [Development](docs/development.md) - prerequisites, setup, checks

## Modules

- [Caddy](deploy/compose/caddy/README.md) - opens the apps by name, such as
  `fin-kit.localhost`, instead of by port
- [Glance](deploy/compose/glance/README.md) - the panel: exchange rates, prices, news
  and Tube's page
- [Tube](services/tube/README.md) - follows YouTube channels and keeps what was read from
  each video: companies, opinions, risks and a "worth watching" score;
  [run by Compose](deploy/compose/tube/README.md)
- [Windmill](deploy/compose/windmill/README.md) - the only caller of models: agents and readers
  (provider, model, prompt) and their scheduled jobs
- [Database](deploy/compose/database/README.md) - PostgreSQL for all modules
- Ask - not written yet; chat over saved transcripts and posts, with cited answers
- Brokers - not written yet; which brokers sell a given stock or ETF
- Forum - not written yet; ticker mentions and sentiment on Reddit and other forums
- Gem - not written yet; monthly Global Equity Momentum signal: stocks or bonds
