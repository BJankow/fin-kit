---
name: lm-studio-server
description: Run LM Studio on this machine as the LLM server for fin-kit's Windmill (the video_reader script, agents) - the address containers can reach, loading models on request so each reader or agent can use its own model, per-model context length, where each setting is stored, and how to check it all from the containers. Use whenever the user starts, configures or debugs LM Studio or the local model, asks why process_videos or an agent cannot reach the model, adds an agent with a different local model, or asks about the processing panel on Glance's Sources page or Tube's Channels tab, even if they don't say "LM Studio".
---

# LM Studio as fin-kit's LLM server

LM Studio runs on the machine, outside Docker. Only Windmill calls it, as
`http://host.docker.internal:1234/v1` (the resource `f/models/local_llm`), through
`extra_hosts: host.docker.internal:host-gateway` in its compose file. Tube has the same line,
only to ask which models are loaded (`LM_STUDIO_URL`, `/api/v0/models`). Tube calls no model:
Windmill's reader fills in Tube's form.

## The goal: every agent can use its own model

The server is the only shared part. Each Windmill agent names its model in its own Model
field; the `process_videos` flow takes its model as the `model` input, set in
`f/jobs/process_videos.schedule.yaml`. LM Studio loads whichever model a request names. So:

- Do not preload a model with `lms load` as the normal way to run. It ties everything to one
  model. Load by hand only to test.
- Do not add a dashboard check for one named model. It goes stale with the next agent.

## Address: 172.17.0.1, nothing else

| Bind | Containers reach it | Other computers reach it |
|---|---|---|
| `127.0.0.1` (LM Studio's default) | no | no |
| `172.17.0.1` (`docker0`, Docker's bridge) | yes | no |
| `0.0.0.0` or the GUI's "Serve on Local Network" | yes | yes, with no password |

The GUI cannot pick an address; only the CLI can:

```bash
lms server start --bind 172.17.0.1 --port 1234
```

It warns "Server will accept connections from the network": it says that for any address
but `127.0.0.1`. `172.17.0.1` exists only while Docker runs, so start Docker first.

LM Studio remembered this address after one CLI start (`networkInterface` below), and
`autoStartOnLaunch` is on, so opening the app should bring the server up on it. Not yet seen
after a reboot: check the Processing panel then, and record the result here.

## Settings, and where they are stored

Change them in the app, not in the files: it may overwrite a file edited while it runs. The
screens named are a guess from the keys, not checked in 0.4.31.

| Setting | Wanted | File, key | Probably in the app |
|---|---|---|---|
| Load a model on request (JIT) | on | `~/.lmstudio/.internal/http-server-config.json`, `justInTimeModelLoading` | Developer → Server Settings |
| Server address | `172.17.0.1` | same file, `networkInterface` | CLI only |
| Start the server with the app | on | same file, `autoStartOnLaunch` | Developer → Server Settings |
| Unload the previous JIT model on load | on: 48 GB holds one 27B model at its full context | `~/.lmstudio/settings.json`, `unloadPreviousJITModelOnLoad` | Developer → Server Settings |
| Unload after idle time | on, 3600 s | `settings.json`, `jitModelTTL` | Developer → Server Settings |
| Default context, any model | 8192 | `settings.json`, `defaultContextLength` | Settings → Model Defaults |
| Context of one model | enough for its prompt and answer | `~/.lmstudio/.internal/user-concrete-model-default-config/<publisher>/<model>.json`, `llm.load.contextLength` | My Models → gear next to the model |

Every model an agent uses needs its own context set, or it loads with the default 8192.
The video reader needs 32768 for `qwen/qwen3.8-27b`: transcript, instructions and
`max_tokens = 16000`.

Seen on 2026-12-15: a model loaded on request uses its own saved context. The first
request after the server came up loaded qwen with context 200192 (its saved 200000), TTL
1h, and it generated about 53 tokens/s. Lowering it to 32768 would free graphics memory; not
done.

## Graphics cards: only the Radeon is used

The machine has an AMD Radeon Pro W7900 (48 GB) and an NVIDIA RTX 4090 (24 GB). LM Studio runs
GGUF models with one engine, picked in its runtime settings; on 2026-12-19 that was
`llama.cpp-linux-x86_64-amd-rocm-avx2@2.86.1`. ROCm sees only AMD cards, so every model runs on
the W7900 (qwen at context 200192 took 36.5 GB of it) and the 4090 sits idle. Its CUDA engines
are installed but older (2.41.0). Plan to use it: [development plan](../../../docs/development-plan.md).

```bash
lms runtime ls      # installed engines, the selected one ticked
lms runtime survey  # the cards the selected engine sees
nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu --format=csv
```

`nvidia-smi` fails inside the sandbox ("couldn't communicate with the NVIDIA driver"): run it
with the sandbox off.

Windmill's flow `f/jobs/process_videos` processes waiting videos at :05 each hour, five
minutes after each discovery. So the model may be loaded and busy without anyone pressing Run:
look at that flow's runs in Windmill. It skips itself when the server does not answer.

## Check, one step at a time

From the project root. Each needs the sandbox off: it reaches this machine or a container.

1. Where the server listens. Expect `172.17.0.1:1234`, not `127.0.0.1:1234`:

   ```bash
   ss -ltn 'sport = :1234'
   ```

2. That a container reaches it. Expect a JSON list; "Could not connect" means a wrong bind:

   ```bash
   docker exec fin-kit-windmill-1 curl -sS -m 5 http://host.docker.internal:1234/v1/models
   ```

   `/v1/models` lists **downloaded** models, loaded or not. It does not prove a model is
   loaded.

3. What is loaded, and with which context. `loaded_instances` is empty when not loaded:

   ```bash
   lms ps
   docker exec fin-kit-windmill-1 curl -sS -m 5 http://host.docker.internal:1234/api/v1/models
   ```

4. Loading on request (loads about 17 GB into the graphics card; ask first). Send one small
   request naming the model, then repeat step 3 and compare the context with the model's
   saved value:

   ```bash
   docker exec fin-kit-windmill-1 curl -sS -m 300 http://host.docker.internal:1234/v1/chat/completions \
     -H 'Content-Type: application/json' \
     -d '{"model": "qwen/qwen3.8-27b", "messages": [{"role": "user", "content": "Say ok."}], "max_tokens": 5}'
   ```

## The Processing panel

Glance's Sources page embeds Tube's Channels tab (`/channels`), whose lower part is processing. Tube asks
`http://host.docker.internal:1234/api/v0/models` at each load, and the page reloads itself every
minute. A green pulsing dot names each loaded model with its context; "no model loaded" means
the server answers and the next run loads its own model; red, with the start command, means it
does not answer, also while LM Studio runs on `127.0.0.1`. Below it, one row per reader
(provider and model) from Tube's results: what it processed in the last 24 hours, and its last
error when its newest attempt failed.

## Traps met

- LM Studio started from the GUI listens on `127.0.0.1`, which looks fine on this machine
  and fails in every container.
- The sandbox blocks connections to this machine: a sandboxed `curl` to port 1234 or 80 fails
  with "Could not connect" whatever the server does.
- Windmill refuses LLM servers on private addresses unless listed in `WINDMILL_LOCAL_LLM`
  (`deploy/compose/windmill/.env.example`). A new server address goes there too.
- `api_key: none` in `f/models/local_llm` is the word "none", a filler: LM Studio checks no key.
