# Pip's Magic Classroom ✏️ — How to run

A whiteboard learning game for UKG kids. Pip the chick draws letters, numbers, and
shapes that the child asks for — by **button**, **voice**, or **hand gestures in the air** —
then **reads them aloud** with confetti. Color crayons included.

## ▶ Run it (important!)

The camera and microphone only work from a **secure context** (`localhost`), **not** by
double-clicking the file. From this folder, start a tiny web server (you already have Python):

```
python -m http.server 8000
```

Then open **Chrome or Microsoft Edge** at:

```
http://localhost:8000
```

> Use Chrome/Edge — Firefox has no voice recognition and Safari is flaky.
> When you tap **Camera** or **Talk**, the browser will ask for permission — click **Allow**.

## 🎮 How a child plays

| Input | What to do |
|-------|------------|
| **Buttons** (always works) | Tap a letter (A–Z), number (0–9), or shape ⭐. Pip writes it. |
| **🎤 Talk** | Say *“draw A”*, *“draw a star”*, *“number five”*, *“spell cat”*, *“red”*, *“clean the board”*. |
| **📷 Camera + ✏️ My Turn** | Point **one finger** at the camera and draw in the air on the board. |
| **✋ Numbers** | Hold up fingers — Pip counts them and draws the number. |
| **Crayons** | Tap a color to change the marker. |
| **Mouse / touch** | You can also just draw directly on the board. |

The 🐢–🐇 slider sets how fast Pip writes. **🧽 Clean the Board** wipes it.

## 🖼️ New: picture cards

Whenever Pip writes a letter, number, or shape, a matching **picture card** pops up under the
board: *A → 🍎 “A is for Apple”*, a **counting set** for numbers (*12 → twelve apples*), and the
shape itself. Tap **🎨 Pictures** to cycle **Cartoon → Photo → Off**, and numbers now go to **20**.

> Pictures live in `assets/` (already downloaded — works offline). Cartoons are Twemoji
> (CC-BY 4.0); photos are from Wikimedia Commons. Credits in `assets/ATTRIBUTIONS.md`.
> Re-download anytime with `node tools/fetch_assets.mjs`.

## 💬 New: talk, stories & family faces (for every child — and gentle for autistic learners)

These features are designed to **invite speech without pressure**. Any attempt counts as a
win — Pip never marks a child "wrong" (errorless / no-fail). Built from evidence-based
practice: First-Then structure, generous wait time, predictable & parent-controlled pacing,
tap-*or*-talk answers, and calm/sensory controls.

| Feature | What it does |
|---------|--------------|
| **💬 Let's Talk** | Pip shows a letter / number / colour / shape (or a family face) and gently asks *"Can you say…?"*. The child can **say it** (mic) **or tap** the matching picture. Every try earns a ⭐ and cheer. |
| **📖 Story Time** | Short stories with simple **animated scenes**, narrated in the teacher voice, with gentle "can you say…" moments between pages. |
| **⚙️ Grown-up Settings** | Pick the **female teacher voice**, speed/pitch/volume; set how often talk prompts appear (**Off / Gentle / Medium / Lots**); turn on **Calm mode**, **Reduce motion**, **Mute**; and **add family faces**. |
| **🧒 Family faces** | Tap **⚙️ → Add a face** to import a photo of Mama, Dada, a sibling or pet (with a name). Pip then greets them in talks and **stars them as the hero of stories** — boosting motivation. Photos **stay on the device only** (saved in the browser; never uploaded anywhere). |

> **Tip for autistic learners:** start with **Settings → Gentle** (or **Off** for fully
> child-led), turn on **Calm mode** and **Reduce motion**, and enable **"Listen for my
> child's voice (any try counts!)"**. Add a couple of family faces first — recognising
> Mama/Dada is a powerful, low-stress way to get a child talking.

## 🗣️ New: Ask Pip — local AI chat (off by default)

The **🗣️ Ask Pip** button lets Pip answer free questions using **your own local LLM** (Ollama).
Pip **streams** the reply and starts **talking sentence-by-sentence** so there's no long wait.
The child can **speak** (mic → words → AI) or **type**; Pip echoes *"I heard: …"* so mishears
are obvious.

Turn it on in **⚙️ Settings → Ask Pip**: tick the switch, set **API URL / Model / API key**
(defaults: `http://localhost:11434/v1/chat/completions`, `qwen2.5:7b`), then **🔌 Test
connection**. Any OpenAI-compatible server works (LM Studio, llama.cpp, …).

> **CORS:** the page is served from `localhost:8000` and calls Ollama on `localhost:11434`,
> which Ollama allows by default. If you serve from a different host/port and get a connection
> error, start Ollama with `OLLAMA_ORIGINS=*` (or your page's origin).
>
> **Child-safety is layered, not absolute.** A short directive system prompt keeps replies to
> 1–2 simple warm sentences and refuses scary/grown-up topics; an **output keyword guard** then
> checks **each sentence before Pip speaks it** and swaps a fixed safe line if it trips. Small
> local models still aren't perfectly controllable — **keep a grown-up nearby**. Only text is
> sent to the AI; **never photos**. Voice input needs Chrome/Edge (Web Speech) + internet.

## Notes
- Works fully **without** camera/mic — buttons + read-aloud are the reliable core.
- Single self-contained file: `index.html`. No build step, no install.
- Hand tracking uses Google MediaPipe (loaded from CDN — needs internet the first time).
- Tip: voice recognition struggles with single spoken letters; prefer *“draw a star”*,
  *“spell dog”*, or just use the buttons. Numbers and words work best.
