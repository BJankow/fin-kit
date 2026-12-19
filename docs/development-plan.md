# Development plan

Back to [README](../README.md).

What gets built, in what order, and why. Step 1 is running. Of step 2, reading videos is
built; picks, risk ranges and "this week in short" are not. Sources marked "tested" were
called on 2026-12-13.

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
small services and show inside it, as a page inside a page. Glance's
own extension feature would fit too, but is still marked as work in progress.

- **Prices and USD/PLN** come from Yahoo Finance, which is unofficial and does not
  publish its limits.
- **Two pages:** World shows what happens, Insights shows what people make of it, which is
  Tube's page.
- **Left to do:** Reddit, which needs a registered app.

## Step 2: Tube

Starts with one channel, [Zawód Inwestor](https://www.youtube.com/@zawodinwestor), in
Polish.

### Built: reading videos

A new video is found, its transcript downloaded and read by an LLM, its quotes checked and
the result saved to Postgres and shown on Insights. How it works, what it returns and how
each result records the version that produced it: [Tube](../services/tube/README.md).

The worker runs at home, because
[YouTube often blocks cloud servers](https://github.com/jdepoix/youtube-transcript-api/issues/593).

Left to do:

- **Try it on real answers.** Read 20 or more videos, compare the results with the videos,
  and correct the instructions.
- **Videos without captions:** `faster-whisper` can transcribe them.
- **Give the local model the form's field descriptions.** LM Studio turns the form into a
  grammar that keeps its shape and drops its descriptions: asked with the rules in the
  descriptions only, the model answered `{"word": "apple", "number": 42}`; with them in the
  instructions, `{"word": "banana", "number": 7}` (2026-12-19). So `video_reader` should append
  each field's description to its instructions. That changes its fingerprint, so every result
  turns outdated and is read again.
- **Use the RTX 4090 too.** LM Studio runs every model on the Radeon Pro W7900 through its
  ROCm engine, which does not see the 4090, so that card sits idle. First measure: update LM
  Studio's CUDA engine (2.41.0 against ROCm's 2.86.1), load `qwen/qwen3.8-27b` on the 4090 with a
  32768 context (200192 does not fit 24 GB) and compare its tokens per second with the W7900.
  If it pays, a second model server on the 4090 lets Process and Check companies run side by
  side instead of taking turns on one card: a second address in Windmill and a second GPU tag.
- **Check tickers** against Yahoo Finance by name. LLMs guess them, and a company with two
  tickers shows up as two companies.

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

The first version is a job in [Windmill](../deploy/compose/windmill/README.md): every Monday
an agent sums up the last 7 days. Left to do: try it on real answers, add the links to the
videos, and show it on the Insights page.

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

`creators`, `videos`, `extractions` and `mentions` exist, see
[Tube's tables](../services/tube/README.md#tables). Mentions hold a company's name and
ticker; step 3 links them to `instruments`. Still to come:

- `instruments`: id, isin, name, type. The ISIN is optional, because crypto has none.
- `listings`: id, instrument_id, exchange, yahoo_symbol, currency. One instrument can
  trade on several exchanges.
- `prices`: listing_id, date, close
- `brokers`: id, name, list_date
- `broker_instruments`: broker_id, instrument_id
- `chunks`: id, video_id, text, start_s, end_s, embedding
- `creator_scores`: creator_id, hit_rate, average_return, updated_at

## Open questions

- Which brokers come first? Proposed: XTB and mBank.
- Where do Warsaw stocks for mBank and Alior come from?
- Where does XTB publish its newest list? The one above is a year old.
- Where are the borders between low, medium and high risk?
- After how many days is a creator's call scored?
