# CropGuard (web prototype)

> **AI can make mistakes.** CropGuard only gives a farmer a first look at what may be wrong. Before applying any pest or disease control, talk to a crop pathologist, an agriculturalist or an agrovet. This caution is shown at the top of every screen and on every result and answer.

A farmer picks a crop from a dropdown (maize, tomato, beans, Irish potato, kale, cabbage, cassava, sorghum or banana), photographs an affected leaf or a pest, and gets:

1. a likely identification from the **Gemini API** (restricted to a fixed list of supported conditions),
2. an honest outcome: **Identified**, **Possible – verify**, or **Could not identify**,
3. treatment guidance **looked up from a source-referenced knowledge base** (`app/kb.json`), never written by the AI.

It also has an **Ask** tab for general farming questions (drying grain, yellow leaves, earthing up, variety choice...), answered from a library of cited sources, or from the AI's general knowledge (clearly labelled) when the library has nothing. It is a phone-friendly web page backed by a small Python (FastAPI) service. The Gemini key stays on the server.

## Run it on your computer

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Optional but needed for REAL identification (see "Getting a Gemini key"):
export GEMINI_API_KEY="your-key"     # Windows PowerShell: $env:GEMINI_API_KEY="your-key"
export GEMINI_MODEL="<a current Gemini model name>"

uvicorn app.main:app --reload
```

Open <http://localhost:8000>. To try it on your phone, run `uvicorn app.main:app --host 0.0.0.0` and open `http://<your-computer-ip>:8000` on the same Wi-Fi (the phone camera button works best over HTTPS once deployed).

**Without `GEMINI_API_KEY` the app runs in DEMO mode**: a yellow banner is shown and results are fake. This lets you test the screens, but nothing it says is a real identification.

### Keeping the key in a `.env` file (recommended)
Create a file called `.env` in the project folder (next to `requirements.txt`) containing:

```
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.5-flash
```

The app reads it whenever it starts, from any terminal or from VS Code's Run button. Values already set in the terminal take priority. `.env` is listed in `.gitignore`, so it is never pushed to GitHub.

### Getting a Gemini key
Create a key in Google AI Studio and put it in the `GEMINI_API_KEY` environment variable. Never put the key in the web page code or commit it to Git. Model names change over time, so check Google's current list and set `GEMINI_MODEL` (the code defaults to `gemini-3.8-flash`; `gemini-2.5-flash` was retired for new users in November 2026, and names keep changing). Check the data-handling terms of the key type you use before collecting real farmers' photos, and record the model name and date with your results.

## Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | none | Enables live mode. Missing = demo mode. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Model used for identification. |
| `CROPGUARD_MIN_CONFIDENCE` | `high` | Lowest model confidence still shown as "Identified". Tune on your validation images. |
| `CROPGUARD_RUNS` | `1` | Ask the model N times; if answers disagree the result drops to "Possible – verify". |
| `CROPGUARD_RATE_PER_MIN` | `12` | Requests allowed per IP per minute. |
| `CROPGUARD_ASK_MIN_SCORE` / `CROPGUARD_ASK_MIN_HITS` | `3.0` / `2` | How well a library passage must match a question before the app tries to answer. Raise them to make it decline more often. |
| `GEMINI_BASE_URL` | Google's endpoint | For tests only. |

## How it works (maps to your report)

```
photo -> validate, remove EXIF/GPS, shrink -> Gemini (labels restricted to the crop's list, JSON answer)
      -> normalise (anything odd becomes 'none') -> uncertainty rule -> knowledge-base lookup
```

* **Restricted labels**: the prompt lists only the chosen crop's conditions plus `none`. Anything outside the list is treated as not identified.
* **Uncertainty rule** (`decide()` in `app/pipeline.py`): Identified only if the model says `high` confidence and repeated runs agree; otherwise Possible – verify; unclear or unsupported photos are Could not identify.
* **Advice only when Identified**, and only from `kb.json`. For uncertain results the app shows the candidate conditions and sends the user to the Library instead of showing treatments.
* **Offline**: the Library and page are cached by a service worker. Photo identification always needs internet.


## The Ask feature (general farming questions)

```
question -> keyword search (BM25) over app/library/*.md
   -> relevant passages found: Gemini writes a short answer from ONLY those passages, cites them,
      and states what they do NOT say  (badge: "Answer from sources")
   -> nothing relevant (or the sources cannot answer): Gemini answers from its GENERAL KNOWLEDGE
      (badge: "AI general knowledge - not verified", dashed outline, warning text, certainty level,
      "what to confirm locally"). No source cards are shown because there are none.
   -> not a farming question: declined.
```

* **Two kinds of answer, always labelled.** Source answers cite documents. AI-knowledge answers are a deliberate design choice (agreed with the supervisor/student) so farmers get help on topics the library does not cover. They are riskier, so the prompt forbids pesticide product names, mixing rates and doses, and invented varieties, dates or figures, and tells the model to say when it is unsure.
* AI-knowledge answers need an API key; in demo mode they are unavailable.
* Every source answer shows kind (UN agency, research paper, newspaper...), publisher, year and region, and lets the farmer open the exact source text.
* **The library is the quality of the verified answers.** `app/library/` holds 9 short documents (grain drying/storage, yellow maize leaves, turmeric earthing up (Indian source, labelled), bean varieties). Add documents approved by an extension officer. Format: header (`title`, `publisher`, `year`, `kind`, `region`, `url`) between `---` lines, then one paragraph per passage separated by blank lines. Restart the server.

## Languages (English / Kiswahili)

* A **Language** selector sits in the header; the choice is remembered in the browser. The whole interface, server messages, cautions, photo-result explanations and Ask answers switch language (the `X-Lang` header tells the server).
* Treatment advice in the knowledge base is stored in English (it is quoted from sources). In Kiswahili mode it is shown in English with a **"Translate to Kiswahili (AI)"** button. The translation is accepted only if every number (dose, percentage) survives; otherwise the English is kept. It is labelled "AI translation, may contain errors" and the farmer can switch back.
* A Kiswahili question is translated to English only to search the English library.
* **All Kiswahili text was written by AI and must be reviewed by a fluent speaker (ideally an extension officer) before real use.** Interface text is in `static/i18n.js`, server messages in `app/i18n.py`. Add confirmed Kiswahili pest/disease names as `name_sw` in `kb.json` (only fall armyworm so far).

## The knowledge base (`app/kb.json`) — this is Objective 1

* Entries with `"status": "sourced"` contain treatment text taken only from the cited source (currently: fall armyworm, Tuta absoluta).
* Entries with `"status": "pending_sourcing"` have **no treatment advice**; the app tells the farmer guidance has not been added. Fill them from KALRO / extension / Pest Control Products Board-registered product information and have an agricultural expert review them before real use.
* `look_hint` descriptions are indicative (they steer the AI prompt and the Library) and also need expert review.
* To add a condition: add an entry with a unique `id` (`<crop>_<name>`), and the app, prompt and Library pick it up. No code change is needed. To add a crop: add it under `crops` and give conditions that `crop` id.

## Tests

```bash
python -m pytest -q          # 70 tests; Gemini is faked, no key needed
```

## Evaluation for Objective 4

```bash
python evaluate.py DATASET --runs 1 --out results.csv
```

`DATASET/<crop>/<label_id>/*.jpg` (use label `none` for photos that should not be identified). It runs every image through the same pipeline as the app and prints accuracy, per-class precision/recall/F1, macro-F1, confusion matrix, outcome distribution, confident-but-wrong rate and response time. Report results on public-dataset images and on your own field photos separately. Use a validation split to choose `CROPGUARD_MIN_CONFIDENCE`, then run the test split once.

## Deploying

Any host that can run a Python web service works. Set the environment variables on the host (never in the code), start with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and serve over HTTPS. For more than a handful of users, replace the in-memory rate limiter with a shared one.

## Known gaps / next steps

* The CNN baseline (MobileNet transfer learning) from Chapters 1–2 is not built yet.
* Most knowledge-base entries still need sourced, expert-reviewed guidance.
* Kiswahili text needs native-speaker review; most condition names are shown in English.
* The Ask library is small and needs expert-approved documents; Ask does not yet use the disease knowledge base, and photo diagnosis does not yet take a typed question.
* No user accounts, no result history, no photo storage (by design).
* Not yet tested against real Gemini responses: the request format follows Google's REST API, but run a few photos with a real key and check the answers before relying on it.
