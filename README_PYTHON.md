# Pip's Magic Classroom — Python / PyQt6 app ✏️

A desktop whiteboard learning game for UKG kids. **Pip** the chick writes the
letters, numbers and shapes a child asks for — by **button**, **voice**, or
**hand gestures in the air** — then **reads them aloud** and cheers.

> This is the native PyQt6 version. There is also a browser version (`index.html`)
> if you prefer — see `HOW-TO-RUN.md`.

## Install & run

**Use Python 3.13** on this machine — it has working `opencv-python` + `mediapipe`.
(The Python 3.11 install here has a broken numpy/opencv combo and no mediapipe, so
the camera won't work there.)

```bash
# from this folder — double-click run.bat, or:
py -3.13 run.py
```

> In **VS Code**, the camera only works if the selected interpreter is **3.13**:
> `Ctrl+Shift+P → Python: Select Interpreter → Python 3.13`. The green
> "Camera helper isn't installed yet" message means you're on the wrong interpreter.

Core only (no camera/voice), any interpreter with PyQt6:
```bash
pip install PyQt6
python run.py
```

For the optional camera + voice features:

```bash
pip install -r requirements.txt
```

> **Camera notes.** Hand tracking uses MediaPipe's modern **Tasks API**, so it
> works on Python **3.9–3.13** (including 3.13, where the old `mediapipe.solutions`
> API isn't built). On first use it downloads a ~7 MB hand-landmark model to
> `pip_classroom/_models/` (needs internet once, then cached). The rest of the
> game works without the camera. Use **Windows**; `QTextToSpeech` read-aloud uses SAPI5.

## How a child plays

| Input | What to do |
|-------|------------|
| **Buttons** (always work) | Tap a letter (A–Z), number (0–9) or shape ⭐. Pip writes it. |
| **🎤 Talk** | Say *“draw A”*, *“draw a star”*, *“number five”*, *“spell cat”*, *“red”*, *“clean the board”*. |
| **📷 Camera + ✏️ My Turn** | Point **one finger** at the camera and draw in the air. |
| **✋ Numbers** | Hold up fingers — Pip counts them and draws the number. |
| **Crayons** | Tap a colour to change the marker. |
| **Mouse / touch** | Draw directly on the board too. |

🐢–🐇 slider sets how fast Pip writes. **🧽 Clean the Board** wipes it.

> **Voice needs internet.** Speech recognition uses Google's free web API; offline
> it simply does nothing (no error). The buttons and read-aloud work offline.

## 💬 Talk, stories & family faces (gentle for autistic learners)

Three buttons sit in the top bar. Everything here is built to **invite speech without
pressure** — any attempt (a tap *or* any sound the child makes) is a win; Pip never marks a
child "wrong" (errorless / no-fail), with First-Then structure, generous wait time, and
parent-controlled pacing.

| Top-bar button | What it does |
|----------------|--------------|
| **💬 Let's Talk** | Pip shows a letter / number / colour / shape (or a family face) and gently asks *"Can you say…?"*. The child can **say it** (mic) **or tap** the matching picture; every try earns a ⭐ and a cheer. |
| **📖 Story Time** | Short stories with simple **animated scenes**, narrated in the teacher voice, pausing for gentle "can you say…" moments between pages. |
| **⚙️ (settings)** | Choose the **female teacher voice** + speed/pitch/volume; set prompt frequency (**Off / Gentle / Medium / Lots**); turn on **Calm mode**, **Reduce motion**, **Mute**; and **add family faces** (Mama, Dada, a pet) that Pip greets in talks and stars as the **story hero**. |

> **Family faces stay on the device** — photos are copied into a per-user app-data folder
> and never uploaded. Settings persist there too (`settings.json`).
>
> **"Listen for my child's voice"** (in settings) needs `SpeechRecognition` + `PyAudio`. It
> counts *any* vocalisation as success (it does **not** try to recognise the exact word —
> child speech is unreliable for ASR). Without it, talk prompts are simply **tap-to-answer**.
>
> **Note on voices:** Windows usually ships only one or two voices (e.g. *Zira*). For a wider
> choice of female teacher voices, the browser version (`index.html`) is richer.

### 🗣️ Ask Pip — local LLM chat (off by default)

The **🗣️ Ask Pip** button opens a calm chat where Pip answers free questions using **your own
local LLM** (e.g. **Ollama**). The child can **speak** (mic → words → LLM) or a grown-up can
**type**; Pip replies on screen and aloud. Heard speech is echoed back (*"I heard: …"*) so
mis-hearings are obvious.

Turn it on in **⚙️ Settings → Ask Pip**: tick *Let Pip answer…*, set the **API URL**, **Model**,
optional **API key**, and hit **🔌 Test connection**. Defaults target Ollama:
`http://localhost:11434/v1/chat/completions`, model `qwen2.5:7b` (any OpenAI-compatible server
works — LM Studio, llama.cpp, etc.).

> **Child-safety is layered, not absolute.** A short directive system prompt keeps Pip's replies
> 1–2 simple, warm sentences and refuses scary/grown-up topics; an **output keyword guard** then
> swaps a fixed safe line if the model slips. Small local models still aren't perfectly
> controllable — **keep a grown-up nearby**. Only text is sent to the LLM; **never photos**. The
> first reply after Ollama is idle can take up to a minute (it loads the model); Pip shows a
> "thinking 🤔" animation. Voice input needs `SpeechRecognition` + `PyAudio` + internet.

## Project layout

```
run.py                  # launcher  ->  python run.py
requirements.txt
pip_classroom/
  main.py               # MainWindow: layout + wiring + voice/gesture routing
  whiteboard.py         # board surface + animated "pen writing" engine
  glyph_engine.py       # letter/number rendering + shape paths (numpy stride-safe)
  pip_character.py      # Pip mascot (QPainter: bob, blink, wiggle, happy jump)
  controls.py           # crayons, ABC/123/shape grids, toggles, speed slider
  camera_worker.py      # QThread: OpenCV + MediaPipe hands  (optional, isolated)
  voice_worker.py       # QThread: SpeechRecognition          (optional, isolated)
  speech.py             # settings-driven teacher voice (QTextToSpeech, pyttsx3 fallback)
  config.py             # colours, facts, constants, letter/shape emoji, story scripts
  settings_store.py     # persisted grown-up settings + on-device family faces
  settings_dialog.py    # ⚙️ voice / pacing / calm / faces dialog
  prompts.py            # gentle no-fail talk prompts (First-Then, tap-or-talk, ⭐)
  talk_mic.py           # QThread: "any vocalisation" + transcribe-once listeners
  stories.py            # Story Time — animated scenes + narration + gentle talk
  llm_worker.py         # Ask Pip — local LLM chat (QThread, child-safe prompt + guard)
  chat_dialog.py        # Ask Pip chat UI (voice + typed, thinking animation)
```

Design notes: every file is < 300 lines, all async work runs in `QThread`
workers (no raw threads), array shapes come from the live frame, and missing
optional dependencies disable **only** their feature — the core game always runs.
