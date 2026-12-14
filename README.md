# Heroes of Egypt / أبطال مصر

**One-line pitch:** a kind-hearted open-world game set in Cairo during Ramadan, where you can type anything to story characters and an AI language model answers in character.

**Status: hackathon prototype.** This public repo contains the game's code, the dialogue server and tooling, but **not** the Unity scenes, art or builds, so the game cannot be opened or played from this repository alone (see "What's in this repository"). This repository is the hackathon submission; the full project source is kept in a separate private repository.

AI Summit 2026 AI Hackathon (Arab Open University, Egypt), **Track 1: AI-Driven Game Development & Immersive Interactive Experiences**.
Team **wanted فالخير**, El Sewedy University of Technology (SUTech).

![Gameplay](docs/img/gallery_main.jpg)

## The idea

Open-world games are usually set in foreign cities, reward crime, and have characters who repeat the same two lines. Heroes of Egypt is the opposite:

- **Real Cairo:** Downtown, Islamic Cairo, the Nile and the desert road to SUTech. Street layouts for the Downtown to Al-Hussein area (a bounding box of roughly 30.040-30.056 N, 31.236-31.268 E in `Tools/osm_to_layout.py`) and the Nile outline (`Tools/nile_from_osm.py`) are generated from real OpenStreetMap data. The SUTech campus and the Ismailia road are built by separate Blender scripts (`Tools/blender_build_sutech_campus.py`, `Tools/blender_build_ismailia_road_kit.py`), not from OSM, and buildings are largely stand-in or hand-made models, so it is a stylised Cairo, not a survey-accurate one.
- **Positive missions:** 11 story levels of rising difficulty, including decorating the hara, racing iftar meals before the Adhan, an ambulance shift in the rain, a sandstorm rescue, an air ambulance and suhoor deliveries on the Nile. The heroes help people; they never commit crimes.
- **Characters who talk back:** type anything to a story character and an AI model answers in character, in English with Masri words.
- **Two-player split screen:** play as Zain (cybersecurity student); a friend joins as Nour (computer science & AI student) when a gamepad is plugged in (`HeroJoinManager.cs`).
- **Ramadan time:** an in-game clock uses a solar calculation (`SolarCalculator.cs`) for Fajr, Maghrib and so on, and `IftarCannon.cs` fires the cannon and plays the Adhan at Maghrib.

## How the AI works

![Architecture](docs/img/architecture.png)

1. The player walks up to a character, presses E and types anything (`Unity/Scripts/AI/NpcDialogueClient.cs`, `DialogueUI.cs`).
2. The game sends the character's persona (`Unity/Story/Personas/*.asset`, `NpcPersona.cs`), the live mission state and the last few messages to the dialogue server (`Server/server.py`).
3. The server builds a **layered prompt**: world rules, then the character, then the mission, then the conversation (`Server/prompts.py`).
4. A language model writes the reply in character (`Server/backends.py`). The model is swappable:
   - **local** (default): an open-weight model through Ollama, free, offline and private. The server's default model is `qwen2.5:3b`; the team reports using Hermes 3 (`hermes3:latest`) for the demo video (`Video/make_proposal_roughcut.py` captions a real Hermes 3 reply). No latency or quality benchmarks are included in the repo;
   - **claude**: the Claude API (optional, paid, needs `ANTHROPIC_API_KEY` on the server only; default model name in `server.py` is `claude-opus-5-5`; I did not exercise this mode);
   - **mock**: no model, builds replies from the persona's own knowledge (for testing). I ran this mode and the test client successfully while checking this README.
5. If the server is slow or down, the character falls back to lines we wrote, so the game never freezes.

Safety: characters stay in character, never ask for personal data, and the server limits message size and request rate.

We also use AI in the workflow:
- **A scripted test autopilot** plays levels by following the on-screen objective marker (walk, drive, fly, press E) and records timings and screenshots (`Unity/Scripts/Editor/CaptureBridge.cs`, `Tools/`, results in `docs/LEVEL_REPORT.md`). It is rule-based, **not** an LLM agent, and the report's figures come from the team's own runs; they cannot be reproduced from this repo because the scenes are private.
- **Procedural world building:** the Unity editor script `Unity/Scripts/Editor/RamadanSceneBuilder.cs` assembles the playable scene (roads, traffic loops, props, hero building slots) from the OSM-derived layout files plus the private art assets. It is a code generator, not AI.

## What's in this repository

This public repository holds **our own code and documents**. The full Unity project also contains third-party 3D models (RenderPeople, Sketchfab and others) whose licences don't allow sharing the raw files publicly, so the art, scenes and builds are kept in our private repository. The playable Windows build is linked in our proposal.

| Folder | Contents |
|---|---|
| `Unity/Scripts/` | All game code (C#, Unity 6.3 LTS, URP): players, missions, story, AI dialogue, crowd, traffic, vehicles, UI, editor tools |
| `Unity/Story/Personas/` | The 26 story characters' persona data |
| `Server/` | The Python dialogue server (local LLM, Claude API or mock) |
| `Tools/` | Python and Blender scripts: map import, model kits, recording and test harness |
| `Video/` | The scripts that edit our proposal video |
| `docs/` | Game plan, level report, asset credits |

## Running the dialogue server

Requirements: Python 3.10+ and Windows PowerShell (the `.ps1` launchers); the Unity side is not needed. The `local` and `mock` modes use only the Python standard library at runtime; `Server/requirements.txt` lists `anthropic==2.14.0`, needed only for the optional `claude` mode (the launchers also create a `.venv` and install it).

```powershell
cd Server
.\run_mock.ps1                                  # no model needed: canned in-character replies (http://localhost:8787)
.\run_server.ps1 --local-model hermes3:latest   # needs Ollama and that model pulled; default model is qwen2.5:3b
.\run_claude.ps1                                # optional paid Claude mode, needs ANTHROPIC_API_KEY
```

Test it (second window, server running):

```powershell
cd Server
python test_client.py --npc all --checks        # prints RESULT: OK when the JSON contract holds
```

`Server/test_client.py` is the only automated test in the repo. There are no unit tests for the Unity C# code. The playtest numbers in `docs/LEVEL_REPORT.md` come from the autopilot, run inside the private Unity project.

## Status and honesty notes

- **Not runnable as a game from this repo.** Only `Unity/Scripts/`, `Unity/Story/Personas/`, package/version files, tools, docs and the server are public. There are no `Assets/`, scenes or build, so Unity cannot open it as-is.
- **Tools are author-machine scripts.** Many `Tools/` and `Video/` scripts contain hard-coded Windows paths (for example `G:\GTA Egypt\...`) and need Blender and/or the private Unity project.
- **Hackathon and playable-build claims are the team's own** (AI Summit 2026, Track 1, team wanted فالخير, playable build "linked in our proposal"); none can be verified from this repo. This repo's git history is a single commit by one author.
- **Screenshots** in `docs/img/` show the game, but the build that produced them is not in this repository, so they cannot be regenerated from it.
- **No secrets found.** No API keys, `.env` files or large datasets are tracked; the Claude key is read only from an environment variable.

## What it cannot do (yet)

- **Run as a game from this repo**: scenes and third-party art are private, by licence.
- **Speak or render Arabic dialogue natively**: replies are English with Masri words in Latin letters because the in-game text box could not shape Arabic script when the server prompt was written (`ArabicShaper.cs` exists for some UI text).
- **Guarantee reply quality or safety**: the prompt asks the model to stay in character, family-friendly and avoid personal data, and the server caps sizes and request rate, but there is no automated moderation test; small local models can still produce off-script replies. Unity falls back to written lines if the server is down.
- **Stream replies**: the Unity client waits for the whole reply.
- **Work online or multi-user**: split screen is local only (two players on one PC); the dialogue server is meant for localhost or a trusted LAN, not the internet.
- **Run outside Windows** as documented (PowerShell launchers; `Tools/unity_refresh.sh` is the only shell script).
- **Show measured AI performance**: no latency, cost or quality benchmarks are included for the local models.

## Credits

Third-party assets and their licences are listed in `docs/CREDITS_ThirdParty.md` and `docs/CREDITS_Sketchfab.md`. AI tools used to build the project are disclosed in our proposal.
