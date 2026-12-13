# Development plan

Back to [README](../README.md).

What gets built, in what order, and why. Step 1 is running, the rest is not written
yet. Sources marked "tested" were called on 2026-12-13.

## Principles

- **Every claim links to its source:** video, timestamp and a short verbatim quote.
  No source, no claim.
- **New content processes itself:** a new video or post shows up in the UI with no
  manual work.
- **Track record matters:** each creator is scored by how their past calls turned
  out.
- **Each tool is its own module:** adding a tool means adding a module.
- **Any LLM:** Claude, OpenAI or a local Ollama behind one interface.
- **Polish and English sources.**

## Order

1. **Glance:** exchange rates, prices, news and new videos
2. **Tube:** YouTube summaries, picks with reasoning and risk, and "this week in short"
3. **Brokers:** which broker sells a given stock
4. **Creator scores:** how past calls turned out
5. **Ask:** chat over saved transcripts
6. **Forum:** Reddit first
7. **Gem:** monthly momentum signal

Wealthfolio, a ready-made tracker of one's own investments, can be added at any point,
because it needs nothing from the other parts.

## Step 1: Glance

The panel is the ready-made [Glance](../deploy/compose/glance/README.md), not our own
page: it already shows prices, news and new videos. What it cannot do, we build as
small services and show inside it through an iframe (a page inside a page). Glance's
own extension feature would fit too, but is still marked as work in progress.

- **Prices and USD/PLN** come from Yahoo Finance, which is unofficial and does not
  publish its limits.
- **Two pages:** World shows what happens, Insights shows what people make of it. Tube's
  results go on Insights, next to the list of new videos.
- **Left to do:** Reddit, which needs a registered app.

## Step 2: Tube

Starts with one channel, [Zawód Inwestor](https://www.youtube.com/@zawodinwestor), in
Polish.

### Flow

1. The user pastes a channel link on Tube's settings page.
2. A worker checks the channel's RSS feed for new videos (tested).
3. It downloads the transcript with `youtube-transcript-api`. Tested from a home
   connection on two Polish videos with automatic captions: the text reads well,
   company names and amounts included, but was not compared with the audio.
   `faster-whisper` transcribes videos without captions.
4. The LLM reads the transcript and returns JSON: a summary per company, other topics in
   short, and a "worth watching" score from 1 to 10.
5. Code looks up every quote in the transcript and takes the timestamp from there. A
   quote it cannot find is rejected.
6. The JSON is saved to Postgres as an extraction, and its companies as mentions.

The worker runs at home, because
[YouTube often blocks cloud servers](https://github.com/jdepoix/youtube-transcript-api/issues/593).

### Mentions

For each mention the LLM fills in the quote and timestamp first, and only then its
judgement, so the judgement rests on the quote:

- **stance:** `bullish`, `bearish` or `neutral`
- **conviction:** `passing`, `positive`, `strong` or `buying` (the creator says they
  are buying it). These levels describe bullish mentions; bearish ones still need
  their own.
- **holding period:** `short` (weeks), `medium` (months), `long` (years) or
  `not_stated`. A trader's tip and a long-term investor's pick are not the same advice.
- **interest:** whether the creator owns the stock, and whether the company pays them.
  Zawód Inwestor buys XTB shares and names XTB as the channel's partner in the same
  video, so a pick has to show this.
- **risks:** what the creator warns about, each with its own quote.

### Which version produced a result

Everything that shapes a result is tracked in git, in `services/tube/`: the model's exact
name, its settings, the instructions and the JSON fields. None of it can be changed from
`.env`, so a commit always says which model was used. Only the API key and settings that
do not affect the result, such as how often to check for videos, stay outside.

Every time the LLM reads a video, the result is a new `extractions` row. Old rows stay,
so two versions can be compared. Each row records:

- **the model:** the name that was asked for and the name the provider returned
- **the commit** the service was built from, and whether it had uncommitted changes. The
  container has no git history, so the commit is passed in when the image is built, and
  the build stops without it.
- **the fingerprint:** a hash of everything that shapes the result, which is the
  instructions, the JSON fields, the model and its settings
- **how many quotes were rejected,** as a simple measure of trust

A video needs a rerun when its fingerprint differs from the current one. The commit
alone cannot decide this: it also changes when only a README does.

### Picks

- Code, not the LLM, ranks instruments, so the same mentions always give the same
  ranking. The LLM writes the reasoning, using only the quotes.
- A switch picks the period: week (what is new), month (what keeps coming back) or year
  (what lasts). A channel's feed holds only its 15 newest videos, so the year needs a
  one-time, slow download of older transcripts.
- Each creator counts once per instrument. Ten videos by one fan do not beat three
  independent people.
- Each pick shows its bullish and bearish counts and its quotes linked to the moment
  in the video. Step 3 adds the brokers that sell it.
- A pick from a single creator is marked as weak evidence. With one channel that is
  every pick, so until a second one is added the list shows that creator's picks, not a
  consensus.

### Risk and possible results

- Each pick shows its past range over 1 week, 1 month and 1 year: a bad case, the middle
  and a good case (1 in 20 results was worse, or better), and how often it ended with a
  loss. It is labelled as the past, not a forecast.
- Broad ETFs also show 10 and 30 years, from the history of the index they follow.
  Single stocks do not: the ones with 30 years of history are the survivors, so their
  numbers mislead.
- Ranges are shown in PLN too, with the exchange rate counted in.
- The risk level (`low`, `medium`, `high`) comes from the price swings and the biggest
  fall. It stands next to the ranking and does not change it.

### This week in short

The main topics several creators talked about in the last 7 days, such as interest
rates or the dollar, each with links to the videos.

### Done when

- A new video on a followed channel appears with its mentions and no manual step.
- Every quote opens the video at the right moment.

## Step 3: Brokers

A table of instruments with price, price in PLN, daily change and the brokers that sell
them, with search and a broker filter. No existing tool was found that checks brokers by
ISIN.

### Broker lists

Broker lists are joined on ISIN, the international ID of a security. Tickers do not
work for this, because one security has a different ticker on each exchange.

| Broker | Source | Securities | List date |
|---|---|---|---|
| XTB | [PDF](https://xtb.scdn5.secure.raxcdn.com/file/0104/37/4dab393b-9fa3-47b6-acbe-1f7561841d28/05-omi-specification-tables-pl-clean.pdf) | about 8,670 | 2025-12-18 |
| mBank | [PDF](https://www.mbank.pl/pdf/ind/inwestycje/lista-funduszy-etf.pdf), foreign exchanges only | about 2,560 | 2026-12-11 |
| Alior | [PDF](https://www.aliorbank.pl/dam/jcr:e8be3f05-a081-408e-9132-7d070e707f6d/Komunikat-lista-instrumentow-RZ-9.pdf), foreign exchanges only | about 3,100 | 2026-08-07 |
| Trading 212 | [API](https://docs.trading212.com/api/instruments/instruments), needs an account key | not tested | refreshed every 10 minutes |

- XTB [closed its API in March 2025](https://www.xtb.com/int/help-center/our-platforms-1/do-you-offer-api-1),
  so its PDF is imported again when a new one appears. The UI shows the date of each
  list, because an old list can be wrong.
- XTB symbols turn into Yahoo symbols by their ending. Tested on one listing each:
  `AAPL.US` → `AAPL`, `PKO.PL` → `PKO.WA`, `VWCE.DE` → `VWCE.DE`,
  `VWRA.UK` → `VWRA.L`.
- mBank and Alior list foreign exchanges only, so Warsaw stocks need another source
  for these two.

### Prices

- Yahoo Finance, tested for US, Warsaw, German and London listings. Prices are cached
  in the database and never fetched per page view.
- The [NBP API](https://api.nbp.pl/api/exchangerates/rates/a/usd/last/3/?format=json)
  gives the official daily USD/PLN. Tested, needs no key.
- Not Stooq: the CSV address tried returned 404.

### Done when

- Filtering by a broker leaves only instruments from that broker's list.
- A US, a Warsaw and a German listing show their price in PLN.

## Later steps

- **Creator scores:** compare each call with the price some days later. Better
  creators then weigh more in the picks.
- **Ask:** search over transcripts and posts; answers cite video and timestamp.
- **Forum:** mentions per ticker, sudden spikes and sentiment, with links to posts.
- **Gem:** compare the 12-month return of the S&P 500, world stocks outside the US
  and US Treasury bills, and say stocks or bonds.

## Proposed stack

- **Backend and workers:** Python, FastAPI, Pydantic to validate LLM output.
- **Database:** Postgres. LLM results are kept whole in a JSON column, and mentions are
  rows, so they can be joined with prices and brokers. pgvector adds Ask's search, so
  there is one database.
- **Panel:** Glance. Our own pages are small and served by the service they belong to.
- **Running:** Docker Compose.

## Data model (sketch)

- `instruments`: id, isin, name, type. The ISIN is optional, because crypto has none.
- `listings`: id, instrument_id, exchange, yahoo_symbol, currency. One instrument can
  trade on several exchanges.
- `prices`: listing_id, date, close
- `brokers`: id, name, list_date
- `broker_instruments`: broker_id, instrument_id
- `creators`: id, name, platform, channel_id, language
- `videos`: id, creator_id, url, title, published_at, transcript, status
- `extractions`: id, video_id, created_at, model_requested, model_returned, git_commit,
  has_uncommitted_changes, fingerprint, result (JSON), quotes_total, quotes_rejected,
  is_current
- `mentions`: id, extraction_id, instrument_id, quote, timestamp_s, stance, conviction,
  holding_period, owns_it, paid_by_company, thesis
- `mention_risks`: id, mention_id, quote, timestamp_s
- `chunks`: id, video_id, text, start_s, end_s, embedding
- `creator_scores`: creator_id, hit_rate, average_return, updated_at

## Open questions

- Which brokers come first? Proposed: XTB and mBank.
- Where do Warsaw stocks for mBank and Alior come from?
- Where does XTB publish its newest list? The one above is a year old.
- Where are the borders between low, medium and high risk?
- After how many days is a creator's call scored?
