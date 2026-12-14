# Heroes of Egypt: NPC dialogue server

> **Default: a free, open-source model on this PC.** Install [Ollama](https://ollama.com), run `ollama pull qwen2.5:3b` once
> (about 1.9 GB), then `.\run_server.ps1`. No API key, no cost, nothing leaves the PC. `.\run_mock.ps1` needs nothing at all;
> `.\run_claude.ps1` is the optional Claude API mode (needs `ANTHROPIC_API_KEY`). Options: `--local-model qwen2.5:7b`
> (8 GB+ GPU), `--local-url http://127.0.0.1:1234` (LM Studio) or `:8080` (llama.cpp `llama-server`).


This small Python server lets the game's NPCs talk: the lantern maker, the witness, Zain's family, the SUTech professors and so on.

```
Unity (NpcDialogueClient.cs) --POST /npc/reply--> this server --> local model (default) | Claude API | mock
```

> Note: most of this file was written for the Claude backend and describes `run_server.ps1` as the Claude launcher. In the current code `run_server.ps1` starts the **local** backend (Ollama, default `qwen2.5:3b`) and `run_claude.ps1` starts the Claude backend. The Claude-specific sections below (key, effort, caching, costs) apply only to `run_claude.ps1` / `--backend claude`. The Claude pricing and token figures are the author's estimates, not measurements from this repo.

When the Claude backend is used, the API key lives **only on this server**, in the `ANTHROPIC_API_KEY` environment variable. Never put it in Unity: anyone can pull text out of a game build. If the server is down, slow, or declines a request, Unity shows the NPC's offline `fallbackLines`, so the game always keeps working.

## Files

| File | What it does |
|---|---|
| `server.py` | HTTP server (Python standard library): routing, size limits, per-client rate limiting, logging |
| `backends.py` | The local (Ollama / OpenAI-style local server), Claude (streaming, deadline, refusal and error handling) and mock backends |
| `prompts.py` | The fixed world prompt (lore and rules) plus the persona, mission and history assembly |
| `test_client.py` | Sends sample requests the way Unity does, and checks the JSON contract |
| `run_server.ps1` | Starts the local-model backend (default) |
| `run_claude.ps1` | Starts the optional Claude backend (needs `ANTHROPIC_API_KEY`) |
| `run_mock.ps1` | Starts mock mode (no Claude call, no key needed) |
| `requirements.txt` | `anthropic==2.14.0` (the official SDK) |
| `.venv\` | Created by the run scripts (not in git). |

## Setup (once)

You need Python 3.10 or later . The `.venv` folder is created by the run scripts; to build it by hand:

```powershell
cd Server
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Set the API key (once per PowerShell window)

Create a key in the Claude Console (platform.claude.com, under API keys). Then, in the PowerShell window where you will start the server:

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

This sets the key for this window only and saves nothing to disk. Don't put the key in Unity, in a file inside the project, in git, in screenshots or in chat. The server reads it once at startup and never prints, logs or stores it.

## Run

```powershell
cd Server
.\run_claude.ps1          # Claude mode: http://localhost:8787 (refuses to start without the key)
.\run_server.ps1          # local-model mode (Ollama)
.\run_mock.ps1            # mock mode: no key, no cost, instant in-character replies
```

If PowerShell blocks scripts, run `powershell -ExecutionPolicy Bypass -File .\run_server.ps1`. Press Ctrl+C to stop.

Any extra option is passed through to `server.py`, for example `.\run_mock.ps1 --debug-text` or `.\run_server.ps1 -Port 9000 --effort medium`.

| Option | Default | Meaning |
|---|---|---|
| `--mock` | off | Answer without calling Claude (`run_mock.ps1` sets this) |
| `-BindHost` / `--host` | `127.0.0.1` | `0.0.0.0` lets other PCs on your LAN connect (trusted networks only) |
| `-Port` / `--port` | `8787` | Port |
| `--model` | `claude-opus-5-5` | Claude model (env `NPC_MODEL` also works) |
| `--effort` | `low` | `low` / `medium` / `high` / `xhigh` / `max` |
| `--max-tokens` | `2048` | Output cap, including the model's hidden thinking |
| `--deadline` | `10` s | Give up and return an error before Unity's 12 s timeout |
| `--no-fallback` | off | Turn off the server-side refusal fallback (see below) |
| `--cache-ttl` | `5m` | `1h` keeps the prompt cache alive through long pauses (writes cost more) |
| `--rate` / `--burst` | 30/min, 10 | Per-client-IP rate limit |
| `--max-concurrent` | 8 | Simultaneous Claude calls; extra requests get 503 `busy` |
| `--max-body` | 65536 | Maximum request size in bytes |
| `--debug-text` | off | Also log the player's line and the reply (debugging only) |

## Test

With the server running (mock or real), open a second PowerShell window:

```powershell
cd Server
.venv\Scripts\python.exe test_client.py                    # lantern maker
.venv\Scripts\python.exe test_client.py --npc all          # lantern maker, witness, professor
.venv\Scripts\python.exe test_client.py --message "Where did the thief go?" --language English
.venv\Scripts\python.exe test_client.py --npc all --checks # also tests bad JSON, oversize, 404, health
```

`RESULT: OK` (exit code 0) means the server kept the JSON contract. A health check is also available: open `http://localhost:8787/health` in a browser.

## How Unity connects

- `NpcDialogueClient.serverUrl` defaults to `http://localhost:8787`, which matches the defaults here. Start the server before you press Play.
- Unity sends `{ npcId, persona, knowledge, language, missionContext, history[], playerMessage }` and reads `{ "reply": "..." }`. It waits up to 12 s. The server always answers within about 10 s.
- An empty `reply`, an HTTP error, or no server at all all lead to the same result: Unity uses the persona's `fallbackLines`.
- **Co-op on two PCs:** start the server with `-BindHost 0.0.0.0`, allow it through the Windows Firewall prompt, and on the other PC set `serverUrl` to `http://<this-PC's-LAN-IP>:8787`. Never expose the server to the internet: anyone who can reach it spends your Claude credit.
- If Unity logs `Insecure connection not allowed`, set Player Settings > Other Settings > **Allow downloads over HTTP** to "Always allowed" (or "Allowed in Development Builds").

### Contract details

| Situation | HTTP | Body |
|---|---|---|
| Normal reply | 200 | `{"reply": "Ramadan Kareem ya basha! ..."}` |
| Claude declined (refusal), or the reply was cut off | 200 | `{"reply": ""}`, so Unity uses the fallback line |
| No API key on the server | 503 | `{"reply": "", "error": "server_not_configured"}` |
| Claude busy, overloaded or unreachable | 503 | `{"reply": "", "error": "upstream_unavailable"}` |
| Too slow (deadline) | 504 | `{"reply": "", "error": "timeout"}` |
| Bad key, bad model, other API error | 502 | `{"reply": "", "error": "upstream_error"}` (details only in the server log) |
| Rate limited / all slots busy | 429 / 503 | `{"reply": "", "error": "rate_limited" \| "busy"}` |
| Bad JSON / wrong field types / too large | 400 / 400 / 413 | `{"reply": "", "error": ...}` |
| Mock mode | 200 | `{"reply": "...", "mock": true}` (Unity ignores the extra field) |

The server never sends a stack trace or an HTML error page. Overlong fields are cut, not rejected: persona and knowledge to 4000 characters, mission context to 3000, the player's line to 500, and the last 16 history entries of up to 800 characters each.

## Model, effort, caching and streaming

- **Model: `claude-opus-5-5` (Claude Opus 5.5) at `low` effort**, as GAME_PLAN.md section 6 says, and the Claude API guidance agrees. On Opus 5.5 thinking is always on (adaptive), so the server sends no `thinking` setting and controls latency and cost with `output_config.effort`. The model's own default effort is `medium`, so the server sets `low` explicitly. If replies feel flat, try `--effort medium`. If you want lower cost or latency, GAME_PLAN suggests comparing **Claude Haiku 5.5** (`--model claude-haiku-5-5`, $0.10 / $0.50 per million tokens). That is your call after measuring it; it has not been tested here.
- **Streaming:** the server streams from Claude, so it can stop exactly at its deadline instead of hanging. Unity's client currently waits for the whole JSON reply, so the player sees the line all at once.
- **Prompt caching** (a prefix match, so the order matters):
  1. `system[0]`: the long fixed **world prompt** (about 2.7K tokens): Ramadan in Cairo; Downtown/Talaat Harb, Al-Azhar Street, Al-Hussein, Khan el-Khalili, El-Moez, Bab Zuweila/Taht el-Rab', the Citadel, SUTech on the Cairo-Ismailia road; Zain, Nour and Zain's family; the content rules, language rules and output format; and the rules for professors. It is byte-identical on every call. **Cache breakpoint 1.**
  2. `system[1]`: the NPC's **persona, knowledge and language mode**. It is identical on every call for the same NPC. **Cache breakpoint 2.**
  3. `system[2]`: the **mission context** (only if Unity sends one), not cached.
  4. `messages`: the **history** (player = user, npc = assistant), then the **player's new line**, not cached.

  Nothing per-request (time, ids, player text) goes into the cached part. The default TTL is 5 minutes, and every hit refreshes it. To confirm caching works, run the same NPC twice within 5 minutes: the server log should show `cache_read=` around 2,700 or more on the second call.
- **Refusals:** the request asks for the server-side refusal fallback (beta `server-side-fallback-2026-07-01`, `fallbacks: "default"`). If Opus 5.5's safety classifier declines a harmless line, the API retries it on a fallback model inside the same call. If the final `stop_reason` is still `refusal`, or the reply is cut off (`max_tokens`), the server returns an empty reply and Unity shows its offline line. Turn the fallback off with `--no-fallback`. If your account ever rejects the beta, the server retries once without it and switches it off for that run (a warning is logged).
- **Content rules in the prompt:** family-friendly (PEGI 12); stay in character and never mention being an AI; 1-3 short sentences; never encourage crime (the police make every arrest; real emergency numbers 122/123/180/126); respectful of Muslims and Christians, with no religious rulings or debates; no politics; no real private people; never ask for or repeat personal data. The game's text box can't shape Arabic script yet, so replies use **English with Masri words in Latin letters** by default ("Ramadan Kareem ya basha!"). With `language = "EgyptianArabic"`, replies are **fully in Masri written in Latin letters** (Franco-Arabic). With `Auto`, the NPC switches to Masri if the player writes in Arabic or Franco. Professors ask **one real question at a time** about the students' project.

## Costs (estimates; check your real usage)

Claude Opus 5.5 prices per million tokens: $4 input, $20 output, $0.20 for cache reads, and $5 (5-minute) or $8 (1-hour) for cache writes.

| Per NPC line | Tokens (rough) | Cost (rough) |
|---|---|---|
| Cached world and persona prefix (read) | about 3,000 | about $0.0006 |
| Mission context, history and player line (uncached) | 200-800 | $0.001-0.003 |
| Output (hidden thinking at low effort + 1-3 sentences) | 100-400 | $0.002-0.008 |
| **Total** | | **about $0.004-0.012 per line**, so roughly $4-12 per 1,000 lines |

The first line for each NPC in a 5-minute window also pays a cache write of about $0.015. Without caching, every line would pay about $0.012 for the prefix alone. Each request's log line shows `tokens in= cache_read= cache_write= out=`, and the Claude Console shows the exact bill. Set a monthly spend limit in the Console before demo day.

## Logging and privacy

Each request produces one log line: client IP, npcId, language, number of history turns, the **length** of the player's line (not the text), the HTTP status and outcome, the time taken, token usage and the Claude request id. The player's text and the reply are logged only with `--debug-text`. The key is never logged. Players' names and personal data are never requested, and the prompt tells NPCs not to ask for them.

## Troubleshooting

- **Every reply is a fallback line:** check the server window. `no_api_key` means set `$env:ANTHROPIC_API_KEY` in *that* window and restart. `auth_failed` means the key is wrong or revoked. `model_not_found` means check `--model`.
- **`Cannot listen on ...:8787`:** another server is already running; stop it or use `-Port`.
- **Slow replies or 504s:** lower `--effort` (it is already `low` by default), check your internet connection, or compare `--model claude-haiku-5-5`.
- **Replies contain Arabic script:** this shouldn't happen (the prompt forbids it). If it does, note the npcId and persona text and tighten that persona.
