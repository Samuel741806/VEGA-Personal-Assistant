# VEGA

**A calm, bilingual English–Tamil personal AI agent** — voice in, voice out,
persistent memory, a natural-language task planner, live weather, web research,
career roadmaps, screen vision and safe local app control.

Built as a final-year project with a demo-first philosophy: **every core feature
works without a paid API key**. Add an LLM key when you want open-ended
reasoning, mixed-language Whisper voice and screen understanding.

```
User:    VEGA, இன்று Chennai weather எப்படி இருக்கு?
VEGA:    சென்னையில் இப்போது 28°C, லேசான தூறல். இன்று high 29°C / low 24°C,
         evening rain chance 11%.

User:    Tomorrow என்ன tasks இருக்குனு சொல்லு.
VEGA:    சரி — tomorrow's open tasks இதோ:
         1. Submit AI assignment — நாளை 5:00 PM

User:    VEGA, VS Code open pannu.
VEGA:    சரி — Visual Studio Code open பண்றேன்.

User:    What's on my screen?
VEGA:    You have VS Code open with app/brain.py. The terminal shows a passing
         test run, and the Problems panel is empty.
```

---

## What works right now (no API keys)

| Capability | How |
|---|---|
| English / Tamil / Tanglish detection | Unicode + romanised-Tamil lexicon |
| Chat brain | Deterministic intent router + bilingual response templates |
| Voice input | Browser SpeechRecognition (Chrome/Edge), EN-IN or TA-IN |
| Voice output | Browser speechSynthesis, chooses Tamil and English voices separately |
| Task planner | "tomorrow", "நாளை", "மாலை 5 மணிக்கு", `#id` completion, SQLite |
| Memory | Name, goal, city and free-form facts in SQLite |
| Weather | Live Open-Meteo API — no key required |
| Web search | Keyless Bing scraping with sources; Tavily/Serper optional |
| Roadmaps | AI Engineer, Data Scientist, Full Stack, generic template |
| Computer control | Open allowlisted apps and folders locally (Chrome, Edge, VS Code, Explorer, Documents, Downloads, Desktop) |
| Persistence | Chat history, tasks and memory survive restarts |

With `OPENAI_API_KEY` (or an OpenAI-compatible endpoint such as Ollama,
OpenRouter or Groq) you additionally get: open-ended reasoning, richer search
summaries, arbitrary coding answers, **Whisper mixed Tamil/English voice** and
**screen vision** ("What's on my screen?").

---

## Architecture

```
Browser mic / recorder / screen share / text
        │
        ▼
 Next.js 15 dashboard ───────────────┐
        │  /api/chat /api/transcribe  │ tasks / memory REST
        │  /api/vision /api/system    │
        ▼                            ▼
 FastAPI backend  ── language detection
        │
        ├── Memory (SQLite)     ── profile + facts
        ├── Planner             ── NL dates/times → tasks
        ├── Weather tool        ── Open-Meteo (keyless)
        ├── Search tool         ── Bing → Tavily/Serper → DuckDuckGo
        ├── App control         ── allowlisted local launcher
        ├── Vision (optional)   ── OpenAI-compatible image understanding
        └── LLM (optional)      ── OpenAI-compatible chat completions
        │
        ▼
 reply + actions + sources
        │
        ├── chat bubble (Markdown + code + citations)
        ├── spoken aloud (Tamil/English voices)
        └── task & memory panels refresh
```

The agent is **tool-first**: weather, tasks, memory and app control are
deterministic and never hallucinated. The LLM is used only for open-ended
language work and screen understanding.

### Safety model for computer control

- Only an explicit **allowlist** of apps and folders can be opened; no arbitrary
  commands, executable paths or user-supplied paths are accepted.
- The HTTP endpoint is **loopback-only** by default (`VEGA_ALLOW_REMOTE_CONTROL=0`).
- The feature can be fully disabled with `VEGA_COMPUTER_CONTROL=0`.
- The assistant asks which app to open when the request is ambiguous.

---

## Project layout

```
jarvis-tn/                 # repository folder keeps its original name
├── .github/
│   └── workflows/ci.yml     # GitHub Actions: tests, build, evaluation
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI routes, status, transcription, vision
│   │   ├── brain.py         # intent routing and bilingual replies
│   │   ├── language.py      # EN/TA/Tanglish detection, city aliases
│   │   ├── planner.py       # natural-language task parsing
│   │   ├── memory.py        # profile + fact extraction
│   │   ├── weather.py       # Open-Meteo client with offline demo
│   │   ├── search.py        # Bing/Tavily/Serper/DuckDuckGo
│   │   ├── system_control.py# allowlisted local app launcher
│   │   ├── vision.py        # screen understanding client
│   │   ├── llm.py           # optional OpenAI-compatible transport
│   │   └── db.py            # SQLite schema + legacy DB migration
│   ├── tests/               # 36 pytest tests
│   └── requirements.txt
├── evaluation/
│   ├── dataset.jsonl        # 80 labelled EN/TA/mixed cases
│   ├── run_eval.py          # hermetic offline evaluation harness
│   ├── report_baseline.md   # baseline results and error analysis
│   └── results_baseline.json
├── frontend/
│   ├── app/                 # Next.js App Router + Tailwind
│   ├── components/          # chat, tasks, memory, voice/vision UI
│   └── lib/                 # API client, speech + screen helpers, types
├── start-backend.cmd        # one-click backend (creates .venv on first run)
├── start-frontend.cmd       # one-click frontend (installs deps on first run)
├── start-vega.cmd           # starts both in separate windows
├── .env.example
├── .gitignore
├── LICENSE
└── README.md
```

---

## Quick start

Requirements: **Python 3.10+**, **Node.js 18+**, Chrome or Edge for voice.
On this Windows machine use `npm.cmd` because `npm.ps1` is blocked by the
execution policy — do not disable that policy.

### One-click start (Windows)

Double-click **`start-vega.cmd`**. It opens two terminals, creates the Python
virtual environment and installs npm packages on first run, then starts both
servers. Open <http://localhost:3000> once the frontend says it is ready.

Or start each side separately with `start-backend.cmd` and
`start-frontend.cmd`.

### 1. Backend (manual)

```powershell
cd jarvis-tn\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload
```

Check <http://127.0.0.1:8000/api/status>. Interactive API docs:
<http://127.0.0.1:8000/docs>.

### 2. Frontend

In a second terminal:

```powershell
cd jarvis-tn\frontend
npm.cmd install
npm.cmd run dev
```

Open <http://localhost:3000>.

The frontend proxies `/api/*` to `http://127.0.0.1:8000`, so no CORS setup is
needed for local development.

### 3. Optional keys

```powershell
cd jarvis-tn\backend
Copy-Item ..\.env.example .env
```

Edit `backend/.env`. Every value is optional. Restart the backend after changes.

```env
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini

# Or use a local/other OpenAI-compatible server:
# OPENAI_BASE_URL=http://127.0.0.1:11434/v1
# OPENAI_MODEL=llama3.1

# More reliable search (optional):
# TAVILY_API_KEY=tvly-...
# SERPER_API_KEY=...

# Mixed Tamil/English Whisper voice + screen vision use the key above.
# VEGA_VISION_MODEL=gpt-4o-mini
# OPENAI_TRANSCRIBE_MODEL=whisper-1

# Safe local app control (default on, loopback only).
# VEGA_COMPUTER_CONTROL=1
# VEGA_ALLOW_REMOTE_CONTROL=0
```

---

## Demo script (3 minutes)

1. **Voice**: click the mic, say *“VEGA, இன்று Chennai weather எப்படி இருக்கு?”*
   → live weather, spoken in Tamil/English, plus a source chip.
2. **Mixed voice**: click the waveform button and speak a natural sentence
   like *“VEGA, tomorrow 5 PM-க்கு AI assignment submit task வை”* → Whisper
   transcribes the code-switched audio into the composer (needs a key).
3. **Tanglish task**: *“Add a task to submit AI assignment tomorrow at 5 PM”*
   → task appears in the right panel; ask *“Tomorrow என்ன tasks இருக்குனு சொல்லு”*.
4. **Complete**: *“Complete the AI assignment task”* → checkbox updates in the UI.
5. **Memory**: *“My name is Karthik and I want to become an AI Engineer”* →
   profile card updates; ask *“What do you know about me?”*.
6. **Roadmap**: *“AI Engineer ஆகணும். Give me a roadmap.”* → six-phase plan with
   weeks, resources and portfolio projects.
7. **Research**: *“Latest AI news சொல்லு”* → live Bing results with source links.
8. **Control**: *“VEGA, VS Code open pannu”* or *“Chrome-ஐ திற”* → the app
   opens locally and the reply confirms it.
9. **Vision**: click the monitor button, share this window → *“What's on my
   screen?”* is answered from the screenshot (needs a key).
10. **Reset**: use the trash icon to clear chat only; tasks and memory stay.

Judge-friendly proof points: language mirroring, persistent memory, deterministic
tools with an allowlisted safety model, graceful offline fallbacks, cited
sources, and a 36-test suite.

---

## API reference

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/status` | Mode, LLM/search/voice/vision/control configuration, memory stats |
| POST | `/api/chat` | `{message, lang_hint}` → reply, actions, sources |
| GET | `/api/history` | Recent messages |
| DELETE | `/api/history` | Clear chat history |
| GET | `/api/tasks?status=open\|completed\|all` | List tasks |
| POST | `/api/tasks` | Create a task |
| PATCH | `/api/tasks/{id}` | Update status/title/due/priority |
| DELETE | `/api/tasks/{id}` | Delete a task |
| GET | `/api/memory` | Profile, facts and stats |
| PUT | `/api/memory/profile` | Update name/goal/city |
| POST | `/api/memory/facts` | Add a memory |
| DELETE | `/api/memory/facts/{id}` | Forget a memory |
| POST | `/api/transcribe` | Whisper transcription of mixed Tamil/English audio (needs key) |
| POST | `/api/vision` | Analyse a screenshot (needs key) |
| POST | `/api/system/open` | Open an allowlisted app/folder (loopback only) |

`/api/chat` returns:

```json
{
  "reply": "✓ “Submit AI assignment” marked complete. Nice work!",
  "lang": "en",
  "intent": "task_complete",
  "actions": [{"type": "task_updated", "task": {}}],
  "sources": [],
  "used_llm": false,
  "demo": false
}
```

The UI uses `actions` to refresh the task and memory panels immediately. App
launches return `{"type": "app_opened", "target": "vscode", "label": "..."}`.

---

## Tests

```powershell
cd jarvis-tn\backend
.\.venv\Scripts\python.exe -m pytest -q
```

Covers language detection, Tamil/Tanglish date parsing, task CRUD, memory
extraction, weather/search mocking, the full chat brain, app-control safety
rules, vision error handling and every REST route.

Current status: **36 passed**.

---

## Evaluation

A reproducible 80-case offline evaluation lives in `evaluation/`. It runs the
real `VegaBrain` in demo mode with weather, search and app launches mocked and a
fresh seeded SQLite database per case.

- `dataset.jsonl` — labelled English, Tamil, mixed and Tanglish cases
- `run_eval.py` — hermetic evaluation harness
- `report_baseline.md` — baseline results, per-style breakdown and error analysis
- `results_baseline.json` — raw per-case results

Reproduce the committed baseline from the repository root:

```powershell
.\backend\.venv\Scripts\python.exe evaluation\run_eval.py --label baseline `
  --json evaluation\results_baseline.json --report evaluation\report_baseline.md
```

Baseline (demo brain, no LLM): **87.5% intent accuracy** (70/80), **83.8%
end-to-end** (67/80), **98.8% response-language adherence**. See
`evaluation/report_baseline.md` for details.

---

## Configuration notes

- **Database**: `backend/data/vega.sqlite`. An older `jarvis.sqlite` is copied
  automatically on first start, so existing demo data survives the rebrand.
  Delete the database while the server is stopped to reset the demo.
- **Search reliability**: keyless Bing works today but can rate-limit under heavy
  use. For a live demo, add a free Tavily key — the provider switches
  automatically.
- **Weather**: Open-Meteo is keyless; if the network fails the reply is clearly
  marked as sample data.
- **Whisper**: the browser mic is the default and stays keyless. The waveform
  button records a single utterance with MediaRecorder and sends it to
  `/api/transcribe`, which handles Tamil/English code-switching. Without a key
  the button is disabled with an explanatory tooltip.
- **Vision**: type a specific question in the composer (optional) and click the
  monitor button. VEGA captures one frame with `getDisplayMedia`, downsizes it to
  1600 px wide and posts it to `/api/vision`. Screenshots are **not stored on
  disk**; only a short `[screen] …` note and the reply are kept in chat history.
  Needs an OpenAI-compatible vision model.
- **Computer control**: only allowlisted targets. On Windows, VEGA tries the
  standard Chrome/Edge/VS Code install paths, then PATH. Folder targets open
  Documents/Downloads/Desktop via the shell. Remote calls are rejected unless
  explicitly allowed.
- **Voice**: Chrome/Edge recommended. Tamil TTS quality depends on the Tamil
  voice installed in Windows; the UI falls back to the default voice if none.
- **Next.js native SWC**: if Application Control blocks the native binary, Next
  automatically falls back to the WebAssembly compiler — the build still works.

---

## Known limitations / next milestones

- Whisper records one utterance per click; continuous streaming transcription
  would need the Realtime API or a local Whisper server.
- Task grammar is pattern-based, not full NLU. It deliberately covers common
  English/Tamil/Tanglish phrasings.
- Computer control opens apps and folders only — no typing, clicking or file
  editing yet. That is intentional for safety.
- Screen vision sends the selected frame to the configured vision provider;
  review the provider's data policy before sharing sensitive screens.
- Single-user local deployment; add authentication before exposing it publicly.

Suggested next steps for the final report/demo: continuous voice mode, calendar
export, a local Whisper option for offline code-switching, and an evaluation
table comparing intent accuracy across English, Tamil and Tanglish.

---

## தமிழ் வழிகாட்டி (சுருக்கம்)

**எளிதான வழி:** `start-vega.cmd`-ஐ double-click செய்யவும் — backend, frontend
இரண்டும் தனித்தனி window-ல் தொடங்கும். கீழே கைமுறை படிகள்:

1. `jarvis-tn\backend`-ல்: `python -m venv .venv`, பின்
   `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. `.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload`.
3. இன்னொரு terminal-ல் `jarvis-tn\frontend`-க்கு சென்று `npm.cmd install`,
   பின் `npm.cmd run dev`.
4. <http://localhost:3000> திறக்கவும். Chrome அல்லது Edge-ல் mic வேலை செய்யும்.
5. “வேகா” என்ற wake word கட்டாயம் இல்லை — நேரடியாகத் தட்டச்சு செய்யலாம்
   அல்லது mic-ஐ அழுத்திப் பேசலாம்.
6. Weather, tasks, memory, roadmap, web search, app control அனைத்தும் API key
   இல்லாமல் இயங்கும். LLM key இருந்தால் Whisper mixed voice, screen vision,
   coding மற்றும் விரிவான விளக்கங்களும் கிடைக்கும்.

---

Built with FastAPI, Next.js, TailwindCSS and SQLite. No external CDNs; Tamil and
English render with local system fonts.
