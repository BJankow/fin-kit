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

- [Docker Compose](deploy/compose/README.md) - start, check and stop

## Modules

- [Glance](deploy/compose/glance/README.md) - the panel: exchange rates, prices,
  news and new videos
- Tube - not written yet; picks, summary and a "worth watching" score for each new
  YouTube video
- Ask - not written yet; chat over saved transcripts and posts, with cited answers
- Brokers - not written yet; which brokers sell a given stock or ETF
- Forum - not written yet; ticker mentions and sentiment on Reddit and other forums
- Gem - not written yet; monthly Global Equity Momentum signal: stocks or bonds
