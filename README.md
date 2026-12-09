# Heroes of Egypt / أبطال مصر

**An AI-driven open-world game set in real Cairo during Ramadan.**

AI Summit 2026 AI Hackathon (Arab Open University, Egypt), **Track 1: AI-Driven Game Development & Immersive Interactive Experiences**.
Team **wanted فالخير**, El Sewedy University of Technology (SUTech).

![Gameplay](docs/img/gallery_main.jpg)

## The idea

Open-world games are usually set in foreign cities, reward crime, and have characters who repeat the same two lines. Heroes of Egypt is the opposite:

- **Real Cairo:** Downtown, Islamic Cairo, the Nile and the desert road to SUTech. The streets are generated from real OpenStreetMap data.
- **Positive missions:** 11 story levels of rising difficulty, including decorating the hara, racing iftar meals before the Adhan, an ambulance shift in the rain, a sandstorm rescue, an air ambulance and suhoor deliveries on the Nile. The heroes help people; they never commit crimes.
- **Characters who talk back:** type anything to a story character and an AI model answers in character, in English with Masri words.
- **Two-player split screen:** play as Zain (cybersecurity student); a friend joins as Nour (computer science & AI student) with a gamepad.
- **Ramadan time:** the clock follows real sun and prayer times for Cairo, so the iftar cannon fires at Maghrib.

## How the AI works

![Architecture](docs/img/architecture.png)

1. The player walks up to a character, presses E and types anything (`Unity/Scripts/AI/NpcDialogueClient.cs`, `DialogueUI.cs`).
2. The game sends the character's persona (`Unity/Story/Personas/*.asset`, `NpcPersona.cs`), the live mission state and the last few messages to the dialogue server (`Server/server.py`).
3. The server builds a **layered prompt**: world rules, then the character, then the mission, then the conversation (`Server/prompts.py`).
4. A language model writes the reply in character (`Server/backends.py`). The model is swappable:
   - **local** (default): an open-weight model through Ollama, free, offline and private (we tested with Hermes 3 8B);
   - **claude**: the Claude API (optional, needs a key on the server only);
   - **mock**: no model, builds replies from the persona's own knowledge (for testing).
5. If the server is slow or down, the character falls back to lines we wrote, so the game never freezes.

Safety: characters stay in character, never ask for personal data, and the server limits message size and request rate.

We also use AI in the workflow:
- **An AI test agent** plays every level by itself and reports problems (`Unity/Scripts/Editor/CaptureBridge.cs`, `Tools/`, results in `docs/LEVEL_REPORT.md`).
- **Procedural world building:** `Unity/Scripts/Editor/RamadanSceneBuilder.cs` builds the whole city from map data.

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

```powershell
cd Server
.\run_server.ps1 --local-model hermes3:latest   # needs Ollama and the model
.\run_mock.ps1                                  # no model needed
```

## Credits

Third-party assets and their licences are listed in `docs/CREDITS_ThirdParty.md` and `docs/CREDITS_Sketchfab.md`. AI tools used to build the project are disclosed in our proposal.
