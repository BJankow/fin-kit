# Windmill

Back to [README](../../../README.md).

Where agents are defined and their jobs scheduled. [Windmill](https://www.windmill.dev) is a
ready-made tool; this module runs its free Community Edition. First start:
[Docker Compose](../README.md).

- An **agent** is a name, a provider, a model and a system prompt.
- A **job** (Windmill says *flow*) is a list of steps. One of them uses an agent by its name.
- A **schedule** runs a job at set times.

## Log in

Open <http://windmill.fin-kit.localhost>, log in as `admin@windmill.dev` and pick the workspace `fin-kit`.
This prints the password:

```bash
cat deploy/compose/windmill/data/secrets/admin_password
```

## What is there from the start

| Name | What it is |
|---|---|
| `f/models/local_llm` | provider: LM Studio on this machine |
| `f/agents/weekly_summary` | agent: sums up what creators said |
| `f/agents/video_reader` | script, not an agent: reads one video's transcript with a model and fills in the form Tube serves at `/api/videos/extraction-schema`. The prompt is in its code, followed by a guide to the form written from the form's own field descriptions: LM Studio holds the answer to the form's shape but never shows the model its descriptions. The model is an input, so each job can pick its own. It is a script because Windmill stores an agent's output schema with its fields sorted by length, and the model then writes the score before its reason |
| `f/jobs/process_videos` | job: hands `video_reader` the videos waiting in [Tube](../../../services/tube/README.md), one at a time, and saves each answer there. `videos_to_process` counts how many it may take; then each turn `claim_video` claims one in Tube, so a run going beside it never reads the same video, the reader reads it on the `gpu` worker, and `save_extraction` saves it, with how long the reader step ran (asked from Windmill, since a change to the reader script would mark every result outdated) and the run's ID, which frees it. Tube drops quotes it cannot find in the transcript. Skipped (not failed) while the model server is down or nothing waits. Scheduled hourly at :05, 5 minutes after each discovery, for up to 20 videos a run, with `scope: new`: only videos published in the last week. Older ones stay on hold until a run started by hand with `scope: all` (the form's default) takes them, newest first; `scope: outdated` takes those processed with an older form again. To process one video again, run it with its `video_id`. Tube's Channels and Newest tabs start these runs too, side by side if asked, and its Jobs tab shows them. Started through the API it gets none of the defaults the form shows, so pass `model` too |
| `f/jobs/discover_videos` | job: has [Tube](../../../services/tube/README.md) discover its channels' new videos, download their captions and look up each channel's picture once a day; processing them is `process_videos`'s job. Scheduled hourly at :00. Tube refuses a second discovery while one runs, so that run fails with 409. A run that gets no answer within 2 hours fails, so it cannot block other jobs |
| `f/jobs/check_companies` | job: confirms each company the videos mention, one spelling at a time, and saves its profile from Yahoo Finance in [Tube](../../../services/tube/README.md). `companies_to_check` asks Wikidata first: when the name, or another name Wikidata knows (PKO BP, Pekao, PZU), is one listed company, its home listing is taken with no model. Else, when another spelling with the same letters was confirmed before (`Cyberfolks` for `cyber folks`, which no search finds written as one word), its listing is reused, still checked by the model against the video; only spaces, signs, case and accents may differ, so `ING` never takes `ING Group`'s. Else it searches Yahoo by the creator's name (also with its words joined, as in `cyber_Folks` for `Cyber-Folks`, and bare: plain letters without legal or exchange words, as `ING Bank Slaski` for `ING Bank Śląski S.A.`, since Yahoo finds nothing for either) and the reader's ticker guess; when no listing's name matches, OpenFIGI, which lists every Warsaw share by official name, then ever shorter beginnings of the name, so a misheard `Synectik` still finds Synektik. A name matches when each word is spelled nearly the same, or when it is the listing's name with its spaces left out (`Cyberfolks`); a fund (ETF) only when named the same in full, so the ETF `Google DeepMind AI Lab Ecosystem` is not Google. When only one company matches, it picks that company's listing alone: the guessed ticker, else the first not on a German regional exchange (Frankfurt, Munich and the like list many foreign shares); when only those are found, it searches again by each listing's own name to find the home one, and when that finds none either, it picks nothing and leaves the search to the model. A pick the reader's ticker guess backs (NVDA for NVDA, XTB for XTB.WA) is saved as it is. Any other goes to `f/agents/company_checker`, a model: with no pick it may search twice more and pick among the listings found, or say none fits; it cannot name one not found, and a pick outside them fails. It then writes what the video and Yahoo's description each say and compares country, business and kind of security; the code drops the pick when one clearly differs: "Synectis" matched Synectics plc, a British surveillance firm, while the video talks of surgical robots. A pick matched by name and dropped so gets one more turn: the model, told what was ruled out and why, may search twice more, by a name or a ticker only, and pick again, which is checked the same way. Every answer of Wikidata, Yahoo's search and OpenFIGI is kept in Tube for a month, so other spellings and later checks do not ask again; Wikidata is asked at most once a second and OpenFIGI, used without a key, every 13 seconds. A refresh after a month reuses the listing confirmed before and only fetches its numbers again. `save_company_profile` saves the profile, or `not_found`. When the model server is down, doubtful companies wait for the next run. Scheduled hourly at :50, for up to 20 companies; a profile is fetched again after a month, a company with none found after a week |
| `f/jobs/fetch_prices` | job: fetches daily closing prices from Yahoo Finance for every listing that confirmed a company, as traded and adjusted for splits and dividends, and saves them in [Tube](../../../services/tube/README.md), which says from which day each one is missing. A listing Yahoo gives no answer for fails the run after the others are saved. Scheduled daily at 23:15, after Wall Street's close |
| `f/jobs/weekly_summary` | job: takes the last 7 days from [Tube](../../../services/tube/README.md), asks the agent, saves the answer. Scheduled for Mondays at 7:00, Warsaw time |

To try the job now, open it and press Run. With no videos read in that time it stops after
the first step and saves nothing.

## Add an agent

1. On the home page create an **AI agent**. Pick the provider and the model and write the
   system prompt.
2. Save it in the folder `agents`, for example as `f/agents/risk_critic`.

Its own page lets you chat with it, test it and see its **Version history**. Every deployed
change is a new version, and an old one can be restored.

## Give it a job

1. Copy `f/jobs/weekly_summary`, or create a new **Flow** in the folder `jobs`.
2. Add an **AI Agent** step and pick yours under **Saved agents**. The step holds only the
   agent's name, so a later change of the agent reaches every job that uses it.
3. To save the answer, keep the last step, `f/jobs/save_result`. It finds the agent and its
   version by itself, but works with one agent step per job.
4. Set the time in the flow's schedule.

## Add a provider

In **Resources** add one of these types in the folder `models`, with its API key:
`openrouter`, `openai`, `googleai` or `anthropic`. Agents can then pick it. Calls to them
cost money.

The local one needs LM Studio running, see [The model server](#the-model-server). If it is off
when a job starts, an agent's job fails and is shown in red under **Runs**; `process_videos` is
skipped instead.

Windmill refuses LLM servers on private addresses unless they are listed. To use another one,
such as Ollama, change `WINDMILL_LOCAL_LLM` in `deploy/compose/.env`.

## Read the answers

Every answer is saved with the job, the agent, the agent's version and the model:

```bash
docker compose -f deploy/compose/compose.yml exec database psql -U fin_kit agents -c 'SELECT created_at, agent, agent_version, model, answer FROM results ORDER BY id DESC LIMIT 5'
```

## Keep agents and jobs in git

Windmill keeps its own versions. To have them in git too, copy them to
[workspace/](workspace/), look at the changes and commit:

```bash
docker compose -f deploy/compose/compose.yml run --rm windmill-pull
git diff deploy/compose/windmill/workspace
```

API keys typed into Windmill as secret variables are left out. A key typed straight into a
resource is **not**: let the form save it as a variable, and read the diff before committing.

It works one way. `windmill-setup` fills only a fresh Windmill from `workspace/`, so it
never undoes what you changed in Windmill; editing the files changes nothing there.

At every start it also checks Tube's token, `../tube/data/secrets/windmill_token`, and makes a
new one, labelled `tube`, when Windmill no longer accepts it. Its scopes let Tube only start
`f/jobs/process_videos`, read jobs and read schedules.

## The model server

The agents and `process_videos` use LM Studio, which runs on this machine outside Docker and is
reached through `f/models/local_llm`. Start its server after every reboot:

```bash
lms server start --bind 172.17.0.1 --port 1234
```

- `172.17.0.1` is this machine as containers see it (`ip addr show docker0`). On the default
  `127.0.0.1` the containers cannot reach the server, and `0.0.0.0` would open it to the whole
  network. The server has no password, so every container on this machine can use it.
- No model has to be loaded by hand. With "Just-in-time model loading" on in LM Studio's server
  settings, it loads the model a request names, with the context length saved for that model,
  so each job can use its own. Those settings live in LM Studio, not in git.
- The context must hold the instructions, the transcript and the answer, up to `max_tokens`
  16000 for `video_reader`.
- `qwen/qwen3.8-27b` fills a 24 GB graphics card while it is loaded. `lms unload --all` frees it.
- The Channels tab on Glance's Sources page says "LM Studio does not answer." when the containers
  cannot reach the server.

## The graphics card's worker

`windmill` runs the server and one worker for everything else. `windmill-worker-gpu` is a second
worker that takes only steps tagged `gpu` (`WORKER_TAGS`), one at a time. The steps that call the
model have `tag_override: gpu` in their flow: `reader` in `process_videos` and `company_checker` in
`check_companies`. So two jobs never use the card at once: they take turns, a step each, and a
step is never interrupted. The other steps (discovery, Tube calls, prices) run on the first
worker, so they do not wait behind a reading.

- While `windmill-worker-gpu` is down, those steps wait in the queue; nothing fails. Its log
  says whether it took them: `docker compose -f deploy/compose/compose.yml logs windmill-worker-gpu`.
- Windmill's Workers page lists both, the second in the group `gpu`.
- Custom tags and a second worker are in the free edition.

## Good to know

- `windmill-database` creates the databases `windmill` and `agents` in our
  [Postgres](../database/README.md), each with its own user, so Windmill cannot read Tube's
  tables.
- It is published only on this machine. Its jobs can run any code, so do not open it to the
  network.
- `data/secrets/` holds the passwords, and `data/cache/` and `data/cache-gpu/` the packages
  scripts use, one per worker. Git ignores them, and `git clean -x` deletes them. `admin_password` is used for the first login and by
  `windmill-setup` and `windmill-pull`: after changing the password in Windmill, write the
  new one there.
- Windmill collects no usage statistics here (`DISABLE_STATS`). The first start downloads the
  forms for providers from Windmill's hub, so it needs the internet.
- To upgrade, change the version in all three places in [compose.yml](compose.yml).
