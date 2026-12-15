# Tube

Back to [README](../../README.md).

Follows YouTube channels and writes down, for each new video, which companies the creator
talked about and what they said. The result is JSON in Postgres, shown on the Insights page
of [Glance](../../deploy/compose/glance/README.md).

## Follow a channel

On the Insights page, open the Channels tab, paste a link such as
`https://www.youtube.com/@zawodinwestor` and click Add. The list is saved in the database.

- A new channel's newest videos, up to 15, are read at the next check, and each reading
  [costs money](#cost).
- Removing a channel keeps its videos and results, but nothing more is read from it. A
  video being read at that moment is still finished.

## How it works

Tube has no timer of its own. Windmill's job `f/jobs/check_videos` asks it for a check every
30 minutes ([Windmill](../../deploy/compose/windmill/README.md)), so each check shows there among
the runs, with what it did or why it failed. A check, for each followed channel:

1. It reads the channel's feed and saves the new videos. Shorts are skipped.
2. It downloads the captions, Polish or English. A video without captions is tried again
   for 7 days.
3. An LLM reads the transcript and fills in the JSON.
4. Code looks up every quote in the transcript and takes the timestamp from there. A quote
   it cannot find is rejected, and a company left without quotes is dropped with it.
5. The result is saved.

## What it returns

For each company: quotes, key points, risks, whether the creator owns it, whether it pays
the creator, what they do with it (buying, holding, ...), for how long, a summary, how
strongly they speak, and their view (bullish, neutral, bearish). For the whole video: other
topics in short, a summary and a "worth watching" score from 1 to 10.

The fields are in [schemas/](src/tube/schemas/) and their allowed values in
[enums/](src/tube/enums/).

## Change the model or the instructions

Everything that shapes a result is tracked in git, in
[extraction_config/](src/tube/clients/llm/extraction_config/):

- [model.toml](src/tube/clients/llm/extraction_config/model.toml): the provider, the model,
  its settings and the language of summaries
- [instructions.md](src/tube/clients/llm/extraction_config/instructions.md): what the LLM is
  told
- [schemas/](src/tube/clients/llm/schemas/): the JSON fields the LLM fills in. Their order
  matters: quotes come first, so the opinion rests on them.

Change it, commit, then [build](../../deploy/compose/tube/README.md#build) and start again.

### Providers

Write one of these as `provider` in model.toml. Only the chosen one needs its key, as a file
in `deploy/compose/tube/data/secrets/`; Tube does not start without it.

| `provider` | Key file | `model`, for example | Tried here |
|---|---|---|---|
| `local` | none | `qwen/qwen3.8-27b` | yes, with LM Studio |
| `openrouter` | `openrouter_api_key` | `qwen/qwen3.8-27b` | no |
| `openai` | `openai_api_key` | the name from OpenAI's list | no |
| `gemini` | `gemini_api_key` | the name from Google's list | no |
| `claude` | `anthropic_api_key` | `claude-opus-5-5` | no |

- `local` is any server on this machine that speaks OpenAI's format. Its address is
  `LOCAL_LLM_URL`; how to start one is in
  [Tube in Compose](../../deploy/compose/tube/README.md#use-a-local-model).
- `effort` must be one the model has. Claude has no `none` or `minimal`, and Gemini 3 and 4
  cannot turn thinking off. For a model that thinks, raise `max_tokens` too, for example to
  64000, because thinking counts.

## Which version produced a result

Each result records the provider, the model asked for, the model that answered, the commit Tube was built
from, whether there were uncommitted changes, and a fingerprint: a hash of the provider, the
model, its settings, the instructions and the JSON fields.

A result is outdated when its fingerprint differs from the current one. The commit alone
cannot say this, because it also changes when only a README does. Insights marks outdated
results, but nothing is read again by itself, because that costs money. To read one video
again:

```bash
curl -X POST -H 'X-Tube-Action: reread' http://localhost:8091/api/videos/<video-id>/extractions
```

The new result is shown from then on. The old one stays in the database.

## Cost

A local model is free. Claude Opus 5.5 is estimated at $0.15 to $0.20 per video, from list
prices and the length of the first transcripts, not from a bill. Other models were not
estimated. A new channel starts with up to 15 videos.

## Tables

- `creators`: YouTube channels, with `is_followed` false for removed ones
- `videos`: videos and their transcripts
- `extractions`: every reading of a video, with its version and the whole JSON in `result`
- `mentions`: one row per company in each reading, for searching by company

They are described in [models/](src/tube/db/models/) and created by
[migrations/](src/tube/db/migrations/versions/).

## API

- `GET /`: the Newest tab shown in Glance, a list in the style of Glance's own: per video the
  title, the companies coloured by opinion (the creator's strongest words first, then the most
  quoted) and one dim line. Resting on the title or a company
  shows more, "more" opens the full table, and the icon at the right shows how the result was made
  (red when outdated or built from uncommitted code)
- `GET /companies`: the Companies tab, every company mentioned, the most mentioned first
- `GET /companies/{company_key}`: everything said about one company, as a page
- `GET /channels`: the Channels tab, to add and remove channels
- `GET /api/channels`, `POST /api/channels`, `DELETE /api/channels/{channel_id}`: the same,
  as JSON
- `GET /api/videos`: the newest videos with their results
- `GET /api/companies/{company_key}/mentions`: the same as the company page, as JSON
- `POST /api/checks`: checks every channel once and reads the new videos; answers when done.
  Refused with 409 while another check runs, and 502 when the LLM cannot be asked
- `POST /api/videos/{video_id}/extractions`: reads a video again
- For a reader outside Tube, such as a Windmill agent. `fingerprint` is the reader's version;
  its failures count apart from other versions:
  - `GET /api/videos/extraction-schema`: the JSON schema the reader fills in, its fields in the
    order to write them (evidence before verdicts). A reader passes it to the model as is: a copy
    stored in Windmill would come back with its fields sorted
  - `GET /api/videos/waiting?fingerprint=...`: videos of followed channels with a transcript
    and no result yet, the transcript as plain text
  - `GET /api/videos/{video_id}/transcript`: the same for one video, also one already read, to
    read it again
  - `PUT /api/videos/{video_id}/extraction`: stores the reader's answer as the video's current
    result, after dropping quotes not found in the transcript; answers with what was kept
  - `POST /api/videos/{video_id}/failures`: records a reading with no usable answer; after a few,
    the video stops waiting for that reader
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

- When the LLM cannot be reached or refuses the key, videos wait for the next check and
  nothing is lost. A video whose answer was unusable 3 times is left alone until the model,
  instructions or fields change.
- There is no fallback to another model. If the model declines a video, that is saved as a
  failure, so a result never comes from a model git does not name.
- Captions are automatic, so names can be misspelled in quotes. The LLM corrects the name
  and fills in the ticker itself, and nothing checks the ticker yet. The local model guessed
  most of them wrong, and a company with two tickers shows up as two companies.
