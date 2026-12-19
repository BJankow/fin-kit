# Tube

Back to [README](../../README.md).

Follows YouTube channels and keeps, for each new video, which companies the creator talked
about and what they said. The result is JSON in Postgres, shown on the Insights page of
[Glance](../../deploy/compose/glance/README.md).

Tube calls no model. A reader outside it, run by Windmill's job `f/jobs/process_videos`, fills in
Tube's form for each video; Tube checks the answer against the transcript and stores it.

## Follow a channel

On Glance's Sources page, under Add a channel on the Channels tab, paste a link such as
`https://www.youtube.com/@zawodinwestor` and click Add. Remove, next to a channel, stops following it
and keeps its videos and what was read from them. The list is saved in the database.

- A new channel's newest videos, up to 15, are found at the next discovery and then processed.
- Older videos come in by hand: on the Channels tab, under Discover older videos, pick a channel
  (or all followed channels, the first choice) and the first and last day, click Preview to see about how many there are, then Discover. They
  are saved with their captions and wait on hold; nothing is processed until a run asks for all.
  While a discovery runs, the hourly one too, the same box says what it does: which channel, which
  video page of how many, then the captions. One runs at a time. It runs inside Tube, so
  restarting Tube cuts it off, and a channel whose pages were not all read saves none of them.
- Removing a channel keeps its videos and results, but nothing more is processed from it. A
  video already handed to a reader is still saved.

## How it works

Tube has no timer of its own and calls no model. Two jobs in
[Windmill](../../deploy/compose/windmill/README.md) drive it, so each step shows there among the
runs, with what it did or why it failed:

1. Discover: `f/jobs/discover_videos`, every hour, has Tube read each followed channel's feed and
   save the new videos. Shorts are skipped.
2. In the same discovery Tube downloads their captions, Polish or English. A video without
   captions is tried again for 7 days.
3. Process: `f/jobs/process_videos` takes the videos waiting in Tube, has a model fill in
   [Tube's form](#the-form) for each one, and sends the answers back. On schedule it takes only
   new videos, published in the last week; older ones, such as a new channel's back catalogue,
   stay on hold until a run started by hand asks for all, so a backlog never runs the model by
   itself. The Channels tab starts such a run: Process N newest, Process all, or Reprocess
   outdated; Newest's Reprocess does it for one video.
4. Tube looks up every quote in the transcript and takes the timestamp from there. A quote
   it cannot find is rejected, and a company left without quotes is dropped with it.
5. The result is saved.

## What it returns

For each company: quotes, key points, risks, whether the creator owns it, whether it pays
the creator, what they do with it (buying, holding, ...), for how long, a summary, how
strongly they speak, and their view (bullish, neutral, bearish). For the whole video: other
topics in short, a summary and a "worth watching" score from 1 to 10.

The fields are in [schemas/](src/tube/schemas/) and their allowed values in
[enums/](src/tube/enums/).

## The form

The fields a reader fills in are [InsightDraft](src/tube/schemas/insight_draft.py) and its parts.
Tube serves them at `GET /api/videos/extraction-schema` and checks every answer against them.
Their order matters: a model writes top to bottom, so quotes come before the opinion that rests
on them, and the reason for the score before the score. A company's name comes twice: first as the
transcript spells it (automatic captions mishear names), then the official name the reader
repairs it to, which is what stock market data is searched for.

The model and the instructions are not here: they belong to the reader, in Windmill's
`f/agents/video_reader` ([Windmill](../../deploy/compose/windmill/README.md)). Change the form,
commit, then [build](../../deploy/compose/tube/README.md#build) and start again.

## Which version produced a result

Each result records the provider, the model asked for, the model that answered, the commit Tube was built
from, whether there were uncommitted changes, and a fingerprint: the reader's version (for
`video_reader`, its script version and the model), then `schema:` and a hash of the form, which
Tube adds itself.

A result is outdated when its form differs from the one Tube serves now. So is every result
made before Tube stopped calling the model. Newest marks outdated results, and Channels counts
them, but nothing is processed again by itself: Channels' Reprocess outdated takes them all
(`scope: outdated`), and Reprocess under a video's "more" takes one (its `video_id`). The new
result is shown from then on. The old one stays in the database.

## Runs side by side

Processing runs may overlap: a run by hand next to the hourly one, or two by hand.

- A run claims one video at a time, just before reading it (`POST /api/videos/claims`). Tube picks
  the video and marks it held in one statement that skips rows another claim is taking at that
  moment (`FOR UPDATE SKIP LOCKED`), so two runs asking at once get different videos.
- A claim lasts until the reading or its failure is saved, or 30 minutes pass, so a run that
  crashed frees its video by itself.
- The graphics card is a separate lock. The steps that call the model (`video_reader`,
  `company_checker`) run only on Windmill's `gpu` worker, which runs one step at a time. Two runs
  take turns on the card, a video each, and never share it. See
  [Windmill's README](../../deploy/compose/windmill/README.md).
- A discovery of older videos still runs inside Tube, one at a time.

## Tables

- `creators`: YouTube channels, with `is_followed` false for removed ones and the address of each
  channel's picture
- `videos`: videos and their transcripts, and which job holds each now (`claimed_by`, until
  `claimed_until`)
- `extractions`: every reading of a video, with its version, the whole JSON in `result` and how
  long the model took (`duration_ms`, measured by Windmill) and the run that saved it (`job_id`);
  both null for readings saved before they were kept
- `mentions`: one row per company in each reading, for searching by company
- `prices`: daily closing prices of the listings that confirmed a company, as traded and adjusted
  for splits and dividends (for returns), from a week before the company's first mention on
- `lookups`: what Yahoo Finance's search, Wikidata and OpenFIGI answered the company checker, by
  question, kept a month so other spellings of a company and later checks do not ask again

They are described in [models/](src/tube/db/models/) and created by
[migrations/](src/tube/db/migrations/versions/).

## API

- `GET /`: opens the first tab, Signals, which Glance's Insights page shows first
- `GET /newest`: the Newest tab, a list in the style of Glance's own: per video the
  YouTube thumbnail with the watch score in its corner (gold from 7, dim up to 4), the title, the
  companies a stock listing confirmed, under the listing's name, with an arrow for the creator's
  opinion (bullish or bearish first, neutral after; then the strongest words, then the most quoted)
  and one dim line. A company no listing confirmed is not shown, as it is not counted; one from a
  new video shows once Windmill's hourly check confirms it. In the reader's text (summaries, key points,
  risks) a misspelling of a confirmed company shows as its listing's name, "Synex" as Synektik;
  abbreviations stay, quotes stay as said, and the API returns the text as the reader wrote it. Resting on the title or a company
  shows more, "more" opens the full table, and the icon at the right shows how the result was made
  (a red dot when outdated or built from uncommitted code). "more" also holds Reprocess, which
  has Windmill process that video now, as does a failed reading's line; a video a job holds shows
  "processing now" in its place
- `GET /signals`: the Signals tab, the first one: every company mentioned that a stock listing
  confirmed, under the listing's name and ticker. Mentions whose different spellings one listing
  confirmed count as one company. Each spelling is checked against the listings on its own, keyed
  by its lower-case name: the reader's ticker guess only helps the search, since a wrong guess (PKO
  for Pekao) once joined two banks under one listing. A field on top finds a company by name or
  ticker in both lists below; a row under it picks which videos count: from the last month, 3
  months (the default: an old opinion is not a current one), year or all time (`?period=`).

  First the companies with a signal, with what the price did since the videos praised them. The
  price at a call is the adjusted close of the day the video came out, or the last trading day
  before it. The change compares the newest close with the mean of the bullish calls' prices.
  Code, not the model, sets the signals:
  - cheaper than praised: more bullish videos than bearish, and the price at least 5% below the
    bullish calls
  - ran up since praised: the same, at least 5% above them
  - opinion turning: the newest video scores at least half a step below the older ones' mean
    (bullish 1, neutral 0, bearish -1)

  An ⓘ in each row shows the change and each signal check worked out with its numbers. Cheaper than
  praised comes first, the biggest drop first; then opinion turning, then ran up. Horizon is the holding
  period the bullish and bearish videos state most often. Risks flag one voice (one channel
  only), a creator paid by the company, and big swings (beta above 1.5), next to how many risks
  the videos named. Below, the other companies, best opinion first, with their opinions and when
  they were last mentioned. The ⓘ by each company says what it is: its listing's description cut
  to three lines, sector, market value, beta and P/E with the source and date, when it was last
  mentioned and what the newest video says; for a company with a signal, also its price line since a
  week before the first call, with a dot per call, and the videos with the price at each. Each
  opinion says how many videos take it and from how many channels, since five bullish videos from
  one creator are one voice; bullish and bearish always show, 0 included. Pointing at an opinion
  lists its videos, the strongest first, then the newest; each opens on YouTube at the earliest
  quote about the company. A name no listing confirmed is not counted, like a quote not found in
  the transcript; a closed box at the bottom says how many were left out and opens to list them,
  each with its name as written and whether it waits for a check or matched no listing. It is a
  list to check, not advice
- `GET /signals/{symbol}`: everything said about one company, as a page under the Signals tab,
  headed by its listing's name; the ticker gathers the mentions under every spelling it confirmed
- `GET /channels`: the Channels tab, the first on Glance's Sources page, whose tabs are only
  Channels and Jobs; the other pages show only Signals and Newest. Every followed channel, and removed ones that left videos, each with its picture; under
  Videos, how many were discovered, processed and wait (new or on hold); the span from the
  oldest to the newest, and their average watch score; a name opens its page. Under it, processing:
  each run going now, from Windmill (which video of how many, the scope, since when); how many videos
  wait, new and on hold, and how many results are outdated, in large numbers; and the queue itself, newest first as processing takes them (a query
  over the stored videos with captions and no result, so nothing has to be kept in step; a video a
  run holds is tagged processing);
  LM Studio's server with a pulsing green dot per loaded model, or red with the command that
  starts it; and one row per reader, a model at a provider, with what it processed in the last
  24 hours and its last error when its newest attempt failed; hovering over its processed count
  lists those videos and how long the model took on each, and over its failed count, those videos,
  why, and whether a later reading by any reader worked. It reloads itself every minute,
  every 15 seconds while a run goes, except while one of its forms is in use. Process N newest,
  Process all and Reprocess outdated start a run at once, as below, also beside a run going, and
  count only videos no run holds. They always show, so you know where they are, but are off when
  there is nothing for them to take. Process's number is capped at how many wait: typing more sets
  it to that.
  Tube only asks LM Studio which models it holds (`LM_STUDIO_URL`); running them stays Windmill's
  job. A channel's picture is shown from YouTube's address, which each discovery looks up again
  once a day, since it changes with the picture; a new channel's shows after the next discovery
- `GET /channels/{channel_id}`: one channel's newest videos, listed as on the Newest tab; the
  channel's name in a video's dim line opens it too
- `GET /jobs`: the Jobs tab: the jobs going now, each with its start, its step (the flow's step it
  is on of how many, such as `1 / 2`, with the step's summary from the flow file), its progress (inside
  a loop, the item it is on of how many, such as `15 / 61`; a step that is one script shows none) and
  what it was asked for, then the last 20 that finished, with how long they took; runs that found nothing to
  do are left out. Windmill's jobs come from its API, a discovery of older videos from Tube itself;
  nothing about jobs is stored. Hovering over a processing run's progress, or its time once
  finished, lists its videos: read (and in how long) or failed (and why), as each reading stored
  the run that saved it; then the one it holds now, reading or waiting for the graphics card while
  another run's reader holds it; then how many it has yet to claim. It reloads itself every 15
  seconds while a job goes
- `GET /docs`: the API's documentation, which FastAPI writes; the API link after the tabs opens it
- `GET /api/processing`: the processing part of the Channels tab, as JSON
- `POST /api/processing` with `{"limit": N}`, or `{}` for every video waiting, and the header
  `X-Tube-Action: process`: has Windmill run `f/jobs/process_videos` now with `scope: all`, so
  videos on hold come too, newest first, with the model its hourly schedule passes.
  `"scope": "outdated"` takes the videos with an outdated result instead. Tube still
  runs no model: it only queues the run (`WINDMILL_URL`, and a token that may do nothing else,
  written by Windmill's setup). Runs may go side by side; see [Runs side by side](#runs-side-by-side).
  Answers 202 with the run's job ID; 409 when no video waits that no run holds; 502 when Windmill
  does not answer
- `POST /api/processing/videos/{video_id}` with the same header: the same for one video, also one
  processed before. 404 for a video not stored, 409 for one without captions or one a job holds
- `GET /api/channels`, `POST /api/channels`, `DELETE /api/channels/{channel_id}`: the same,
  as JSON
- `GET /api/videos`: the newest videos with their results, as the reader wrote them; each company
  carries its `key`, and `listings` gives the stock listing that confirmed each key (keys with none
  are left out), `spellings` the reader's misspellings with the listing's name the pages show
- `GET /api/signals/{symbol}/mentions`: the same as the company page, as JSON: each mention
  as the reader wrote it, with the `listing` that confirmed the company, or null
- `POST /api/discoveries`: discovers each channel's new videos once, downloads their captions and
  looks up the pictures not looked up for a day; answers when done. Refused with 409 while another
  discovery runs
- `GET /api/discoveries/current`: how far the discovery running now got (step, channel, done of
  total), or `null` when none runs
- `GET /api/discoveries/preview?channel_id=...&published_from=...&published_to=...`: about how
  many videos a followed channel published in those days, both included, and how many of them
  Tube already has. Without `channel_id`, every followed channel's, with `channels` saying how
  many. Saves nothing. The dates are YouTube's approximate ones from the channel's list
  (yt-dlp), so the count is near, not exact
- `POST /api/discoveries/span`, with the same fields as a JSON body (`channel_id` left out for
  every followed channel, one after another) and the header
  `X-Tube-Action: discover`: saves those videos and downloads their captions. The list is read a
  few days past each end, and each video's own page gives its exact day, so only the span's videos
  are kept. A few seconds a video; answers when done. Refused with 409 while another discovery
  runs, 404 for a channel not followed, 422 when the first day is after the last
- For a reader, such as the one Windmill's `f/jobs/process_videos` runs. `fingerprint` is the reader's version;
  its failures count apart from other versions:
  - `GET /api/videos/extraction-schema`: the JSON schema the reader fills in, its fields in the
    order to write them (evidence before verdicts). A reader passes it to the model as is: a copy
    stored in Windmill would come back with its fields sorted
  - `GET /api/videos/waiting?fingerprint=...&scope=...`: videos of followed channels with a
    transcript and no result yet, newest first, the transcript as plain text; `scope=new` gives
    only those published in the last week, `all` (the default) also those on hold, `outdated`
    instead those whose result was made with an older form. Videos a job holds are left out
  - `POST /api/videos/claims` with `{"job_id", "fingerprint", "scope"}`, or a `video_id` for one
    video: hands the job the next video `waiting` would list, or the one named, and holds it for
    that job, so no other run reads it. Answers the video as `transcript` does, or `null` when no
    free one waits
  - `GET /api/videos/waiting/count`: how many videos wait, `new` and `on_hold`; videos a reader
    gave up on are left out
  - `GET /api/videos/{video_id}/transcript`: the same for one video, also one already processed, to
    process it again
  - `PUT /api/videos/{video_id}/extraction`: stores the reader's answer as the video's current
    result, after dropping quotes not found in the transcript; answers with what was kept
  - `POST /api/videos/{video_id}/failures`: records a reading with no usable answer; after a few,
    the video stops waiting for that reader
- For a company checker, such as Windmill's `f/jobs/check_companies`, which looks each company up
  on Wikidata, Yahoo Finance and OpenFIGI:
  - `GET /api/profiles/waiting?limit=...`: companies with no profile, one older than a
    month, or no listing found for a week (a misheard name a later reading may spell right), with
    what the newest video says about each and the listing confirmed before, if any, so a refresh
    skips the search; the most mentioned first
  - `GET /api/profiles/confirmed`: every spelling a listing confirmed, with its ticker, so a checker can
    reuse it for the same name spelled apart, such as `Cyberfolks` for `cyber folks`
  - `PUT /api/profiles/{company_key}`: stores the listing's profile, or `not_found` when
    no listing matched; the company then stays out of Signals' lists until checked again
  - `GET /api/lookups/{source}?query=...`: a public service's kept answer to that question, if
    less than a month old, else 404; `source` is `yahoo_search`, `wikidata_listings` or
    `openfigi_search`
  - `PUT /api/lookups/{source}?query=...`: keeps an answer (`{"answer": ...}`), replacing the one
    before
- For a price fetcher, such as Windmill's `f/jobs/fetch_prices`:
  - `GET /api/prices/waiting`: confirmed listings with days missing, each with the first day to
    fetch: a week before the company's first mention when none are stored, else the newest day
    stored again, since it may have been fetched before that day's close
  - `PUT /api/prices/{symbol}`: stores a listing's daily prices with their source, replacing those
    of the same days
- `/docs`: all of it, to try in a browser

## Run and test alone

Tests need nothing running:

```bash
uv run pytest services/tube/tests/unit
```

Tube itself runs with its database, see [Tube in Compose](../../deploy/compose/tube/README.md).
Its settings are in [.env.example](../../deploy/compose/tube/.env.example). Tests against a
real database are in [Development](../../docs/development.md#end-to-end-tests).

## Good to know

- While the model server is off, `f/jobs/process_videos` is skipped and the videos wait; nothing
  is lost. A video whose answer was unusable 3 times is left alone until the reader or the
  form changes.
- Captions are automatic, so names can be misspelled in quotes. The reader corrects the name
  and fills in the ticker itself, and nothing checks the ticker yet. The local model guessed
  most of them wrong, and a company with two tickers shows up as two companies.
