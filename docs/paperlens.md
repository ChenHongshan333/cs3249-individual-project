# PaperLens: technical documentation

> This is the full technical README written for CS3249 Assignment 2 (moved here from the repository root when the
> repository became a portfolio; see the [portfolio overview](../README.md)). File paths below are relative to the
> repository root. Section 10 describes how the backend can be hosted (prepared afterwards, not active).

PaperLens helps university students read an academic paper through conversation. The learner uploads a
text-based PDF, picks a reading goal, asks questions, and gets short answers with expandable layers. Every
claim links to verifiable passages (PDF page + original text). If the goal is to explore research use, the
learner describes their research, runs a critical review, records **their own** verdict and rationale, and
gets an editable research-use note drafted from the real session.

The Assignment 1 prototype (scripted answers) is preserved at tag `a1-submission`. `master` contains the
Assignment 2 system described here. It runs locally (section 1) with its Python backend and an OpenRouter key.
GitHub Pages serves the same frontend as an interface preview; it has no backend (section 10).

---

## 1. Install and run

Requirements: Node 18+ (tested with 25.9), Python 3.13 (tested with 3.13.15), an OpenRouter API key
(https://openrouter.ai/keys). A full test (indexing one paper and a dozen questions) costs well under US$0.10.

```bash
# frontend dependencies
npm ci

# backend virtual environment
cd backend
py -3.13 -m venv .venv                                    # macOS/Linux: python3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.lock.txt   # macOS/Linux: .venv/bin/python -m pip ...
copy .env.example .env                                    # macOS/Linux: cp .env.example .env
# then open backend/.env and set OPENROUTER_API_KEY=<your key> (see section 2)
cd ..
```

Start both processes in two terminals:

```bash
npm run backend    # FastAPI on http://127.0.0.1:8000  (scripts/backend.mjs -> uvicorn app.main:app --reload; restart after editing .env, or if a code change does not seem to apply)
npm start          # Vite dev server on http://127.0.0.1:5173, proxies /api to the backend
```

Open http://127.0.0.1:5173 and drop a PDF into the left pane, for example one from `test_papers/` (section 9).
Indexing takes about a minute; then choose a reading goal and ask questions. To try the research-use flow,
choose "Explore potential use in my research", describe your research, and use the critical-review and judgment
buttons. API docs: http://127.0.0.1:8000/docs.

Checks:

```bash
npm test               # local script tests (Node)
npm run test:backend   # backend offline tests (pytest; no API key needed)
npm run build          # typecheck + production build of the frontend
```

## 2. Models, APIs and configuration

All model calls go through **OpenRouter** (OpenAI-compatible API) with one key. Configuration lives in
`backend/.env` (template: `backend/.env.example`). Non-empty values in `.env` override system environment
variables. If `OPENROUTER_API_KEY` is already set as a system variable, it can stay empty in `.env`. The key is
never sent to the frontend and never written to logs.

| Setting | Default | Used for |
|---|---|---|
| `CHAT_MODEL` | `anthropic/claude-haiku-5.5` | query rewriting, answers, critical review, judgment feedback, overview, notes |
| `EMBEDDING_MODEL` | `openai/text-embedding-3-small` | chunk and query embeddings for retrieval |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | API endpoint |
| `PIPELINE_VERSION` | `v1` | `v0` = ablated baseline (see section 6) |
| `TOP_K`, `CHUNK_SIZE`, `CHUNK_OVERLAP` | 6, 1200, 200 | retrieval and chunking |

Structured replies use OpenRouter "structured outputs" (strict JSON schema from the Pydantic models in
`backend/app/schemas.py`). Prices at the time of writing (OpenRouter model list): Haiku 5.5 $0.10 / $0.50 per
million input/output tokens; text-embedding-3-small $0.02 per million tokens.

Libraries: FastAPI, LangGraph (turn workflow), LangChain (`langchain-openai` model clients,
`langchain-text-splitters` chunking), Chroma (local persistent vector store), pypdf (text extraction),
pypdfium2 + Pillow (page images for figure descriptions; the same chat model reads the images).
Exact versions: `backend/requirements.txt` (direct) and `backend/requirements.lock.txt` (all packages),
`package-lock.json` (frontend).

## 3. Architecture

Report figures (system overview and one learner turn) are drawn in `docs/architecture.html`; open it in a browser
and use "Download PNG". The diagram below is the detailed, file-level version.

```mermaid
flowchart LR
  subgraph Browser["Browser - React + TypeScript (src/)"]
    UI["PaperLensWorkspace.tsx<br/>state + actions"]
    PV["PaperPane.tsx + PdfViewer.tsx<br/>upload, indexing status,<br/>PDF.js viewer + quote highlight"]
    CV["Conversation.tsx<br/>layered answers, sources,<br/>judgment step"]
    NT["SessionNotes.tsx<br/>editable note"]
    API["api.ts<br/>typed fetch client"]
    UI --- PV & CV & NT
    UI --> API
  end
  API -- "/api (Vite proxy)" --> MAIN

  subgraph Backend["FastAPI backend (backend/app/)"]
    MAIN["main.py<br/>HTTP routes"]
    CORE["core.py<br/>service layer: run_turn, run_critical_review,<br/>submit_judgment, generate_note, export_session"]
    ING["ingest.py<br/>extract -> clean -> chunk -> index -> overview"]
    subgraph G["graph.py - LangGraph turn workflow"]
      direction LR
      N1[load_session] --> N2[rewrite_query] -->|scope=overview| N3[load_overview] --> N4[retrieve]
      N2 -->|scope=local| N4
      N4 --> N5[generate_answer] --> N6[validate_citations] --> N7[save_session]
    end
    LLM["llm.py<br/>structured_call, embed_*"]
    RET["retrieval.py<br/>Chroma search filtered by paper_id"]
    PR["prompts/*.md"]
    ST["storage.py<br/>papers, sessions, JSONL logs"]
    MAIN --> CORE --> G
    MAIN --> ING
    N2 & N5 --> LLM
    N2 & N5 -.-> PR
    N4 --> RET --> LLM
    ING --> RET
    ING --> LLM
    N1 & N7 --> ST
    CORE --> ST
  end

  LLM -- "chat + embeddings" --> OR[("OpenRouter<br/>Claude Haiku 5.5<br/>text-embedding-3-small")]
  RET --- CH[("Chroma<br/>data/chroma")]
  ST --- FS[("data/papers, data/sessions,<br/>data/logs/*.jsonl")]
  SCR["backend/scripts/run_conversation.py<br/>(test conversations)"] --> CORE
```

**Two flows.**

1. **Ingestion** (once per PDF, background task): `ingest.run_ingestion` extracts text per page (pypdf),
   removes repeated headers/footers and page numbers, re-joins broken lines, and rejects PDFs without enough
   text. **Hidden text** (`hidden_text.py`, added after red-teaming, prompt p7): text that is in the PDF's text layer
   but invisible on the page (glyphs under 2 pt, or drawn in the background colour) is removed before anything
   else reads the pages, stored in `paper.json` as `hidden_text`, and shown to the learner as a notice above the
   PDF. Otherwise such text (e.g. instructions or claims aimed at AI reviewers) would reach retrieval and the
   overview summaries like the authors' visible text (see `red_team/fixes.md`). **Figures and tables** (`figures.py`): captions such as "Figure 3:" or "Table 2.4" are found at line
   starts; pages without a caption but with a large image or vector drawing are added as candidates. Each page is
   rendered (pypdfium2) and the vision model writes a description, stored as a figure chunk
   `<paper8>-p<page>-fig<n>` = description + the authors' caption (`prompts/figure.md`; at most 20 per paper;
   a failure here is logged in `figures.json` and never fails the paper). It then splits each page into
   overlapping chunks. Each chunk gets a stable ID `<paper8>-p<page>-c<n>` plus its `paper_id`, PDF page and
   printed page label. Text chunks and figure chunks are embedded and stored in Chroma. Finally it writes
   overview summaries of consecutive page groups, each keeping its page range.
   Status: `queued -> parsing -> figures -> indexing -> summarizing -> ready | failed`.
2. **Turn** (every learner message, critical-review request and judgment): `core.run_turn` runs the
   LangGraph workflow above. It is a fixed retrieve-then-answer pipeline with one branch: whole-paper
   questions also receive the overview summaries.

**Session state** (`data/sessions/<id>.json`): paper ID, reading goal, research context, response language,
current concept, messages (with sources), PaperLens's suggestion (`system_suggestion`), the learner's own
`judgment` (verdict + rationale exactly as typed), and the note. The per-turn LangGraph state (`graph.TurnState`)
adds the retrieval query, scope, retrieved passages, overview items, raw model output and invalid citations.

## 4. One learner message, from input to reply

Example: the learner asked "What are the limitations of the Transformer?" and now types
**"Does that affect my study?"**

| # | Step | File and function |
|---|---|---|
| 1 | Enter in the composer submits the form | `src/components/Chrome.tsx` `Composer` -> `src/components/PaperLensWorkspace.tsx` `submit` -> `ask` |
| 2 | Show the message as pending, call the API | `PaperLensWorkspace.tsx` `runTurn` -> `src/api.ts` `api.sendMessage` (POST `/api/sessions/{id}/messages`, proxied by `vite.config.ts`) |
| 3 | HTTP route | `backend/app/main.py` `send_message` -> `backend/app/core.py` `run_turn` (validates input, streams the graph, logs) |
| 4 | Load stored state | `backend/app/graph.py` `load_session` (reads `data/sessions/<id>.json` via `storage.load_session`, checks the paper is `ready`) |
| 5 | Rewrite into a standalone query | `graph.rewrite_query`: prompt `prompts/rewrite.md` + `learner_context` + `format_history` -> `llm.structured_call(..., QueryRewrite)`. Result, e.g. *"Transformer limitations ... applicability to small-dataset sentiment classification on a single GPU"*, `scope=local` |
| 6 | Branch | `graph.route_by_scope` -> `retrieve` (or `load_overview` first for whole-paper questions) |
| 7 | Retrieve | `graph.retrieve` -> `backend/app/retrieval.py` `search` (`llm.embed_query`, then Chroma `query(where={"paper_id": ...})`, top 6). It also carries over the passages cited in the previous answer |
| 8 | Generate | `graph.generate_answer`: system prompt `prompts/answer.md` + `prompts/shared_rules.md`; user prompt = context + history + `<passage id=...>` blocks -> `llm.structured_call(..., AnswerPayload)` |
| 9 | Verify citations | `graph.validate_citations`: keeps only IDs provided this turn, attaches page/label/text from stored metadata, records invalid IDs, drops `system_suggestion` outside critical review, caps sections at 4. Each `evidence_quotes` entry is checked with `quotes.match_quote` against its cited passage; matches are attached to the source as `quotes`, failures are logged in `quote_checks` |
| 10 | Save | `graph.save_session` appends the user and assistant messages, updates the current concept (`storage.save_session`) |
| 11 | Log | `core.run_turn` writes one JSONL event (`graph.log_view` + model, prompt, pipeline version, config, latency, error) to `data/logs/<session>.jsonl` |
| 12 | Render | `runTurn` reloads the session (`api.session`) -> `src/components/Conversation.tsx` `AssistantBubble` (short answer, `RefChips`, `EvidenceNotice`, sections with kind labels, source list). Clicking a source -> `src/components/PaperPane.tsx` `PaperViewer` -> `PdfViewer.tsx` scrolls to the page, renders it with its text layer, and `highlight.locateOnPage` finds the verified quote; the matched words are highlighted on the page and the panel shows the quote |

If a model call fails, `run_turn` returns `{ok: false, error}` and logs it without changing the session. The UI
keeps the question and shows **Retry**.

## 5. Main components

| Path | Role |
|---|---|
| `src/components/PaperLensWorkspace.tsx` | Screen flow and all actions (upload, polling, session, turns, review, judgment, notes, export) |
| `src/components/PaperPane.tsx` | Upload card, indexing status with retry, cited-passage panel (quote, highlight status, summary page links) |
| `src/components/PdfViewer.tsx` | PDF.js viewer: lazy page rendering, text layer, zoom/fit, page navigation, highlight boxes |
| `src/highlight.ts` | Finds a cited quote in a page's text-layer items (exact, then anchored; never guesses); unit-tested in `highlight.test.ts` |
| `src/components/Conversation.tsx` | Layered answers, evidence notices, numbered sources, judgment step (verdict + own rationale) |
| `src/components/SessionNotes.tsx` | Research-use note: generated, editable, saved; learner judgment vs PaperLens suggestion shown separately |
| `src/components/Chrome.tsx` | Header (incl. log export), goal picker, research-context form, starter questions, composer, history, language |
| `src/api.ts` | Types and HTTP client |
| `src/i18n.ts` | Interface text in English, 简体中文, 繁體中文 and 日本語; display of stored values (verdicts, goals, request messages) |
| `src/styles/app.css`, `theme.css`, `a2.css` | A1 visual style + A2 additions |
| `backend/app/main.py` | REST API |
| `backend/app/core.py` | Single service layer used by the UI **and** test scripts |
| `backend/app/graph.py` | LangGraph turn workflow and citation validation |
| `backend/app/quotes.py` | Checks that each evidence quote occurs in its cited passage (word-level, small fuzziness) |
| `backend/app/ingest.py` | PDF -> pages -> figures -> chunks -> Chroma -> overview |
| `backend/app/figures.py` | Finds captioned (and large uncaptioned) figures/tables, renders pages, gets vision descriptions |
| `backend/app/retrieval.py`, `llm.py`, `storage.py`, `config.py`, `schemas.py` | Vector store, model clients, persistence, settings, output schemas |
| `backend/app/prompts/` | All prompts (versioned by `PROMPT_VERSION` in `config.py`) |
| `backend/scripts/run_conversation.py` | Runs scripted multi-turn conversations through `core.py` and saves full transcripts |
| `backend/tests/test_offline.py` | Tests for cleaning, chunking, scanned-PDF rejection and citation validation |
| `llm_judge/`, `red_team/`, `ai_logs/` | Folders and instructions for Assignment 2 Step 2 evidence |

### Language

* The **language setting** (globe icon, remembered in the browser, default English) sets both the interface
  language and the language PaperLens answers in. "PaperLens" and paper titles are not translated; quotes from
  the paper stay in the paper's language so they can be highlighted.
* An **explicit request in the chat** ("please answer in English from now on") is detected by the query-rewrite
  step (`language_request`, prompt p4; mapped by `graph.canonical_language`). For one of the four supported
  languages it changes the language setting itself, so the answers **and** the interface switch, and the
  frontend follows after the reply. For any other language only the answers switch, for the rest of the
  session (`session.language_override`); choosing a language in the settings clears it. Writing a message in
  another language is not treated as a request.
* Stored and logged values stay in English (verdicts, reading goals, the critical-review and judgment request
  texts); only their display is translated, so evaluation data is comparable across languages. Logs record
  `answer_language` and `language_override` for every turn. The downloaded note uses the interface language.

## 6. Logs, export and test support

* Every action writes a JSONL event to `backend/data/logs/<session_id>.jsonl`: session/paper IDs, user
  message, reply, retrieval query, retrieved chunk IDs + pages + text + similarity, raw model output, invalid
  citations, quote checks (each evidence quote: matched or not, reason, similarity), chat/embedding model,
  prompt version, pipeline version, config, timestamps, latency and errors. Internal reasoning is not logged.
* **Downloads** (download icon in the header):
  * *Research-use note (.md)*: the learner-facing note as Markdown (`GET /api/sessions/{id}/note.md`). The
    learner's decision and PaperLens's suggestion are separate sections. Also on the note page; unsaved edits
    are saved first.
  * *Session log (.json)*: paper metadata, session and all events, for evaluation (`GET /api/sessions/{id}/export`).
* **Deleting a session** (bin icon or right-click in Chat history, then confirm) is a soft delete: the session
  is hidden from the learner, but its file and JSONL log are kept and a `session_deleted` event is appended,
  so evaluation records are never lost (`DELETE /api/sessions/{id}`).
* **Scripted runs**: `backend/scripts/run_conversation.py` (see `llm_judge/README.md`).
* **`PIPELINE_VERSION=v0`** runs the same code with three safeguards off: no history-aware query rewriting, no
  overview routing, and no citation validation / suggestion guardrail. It is an *ablated baseline* for
  expected-fail conversations, not a historical build. Real development failures remain in the logs.

## 7. Known limitations

* Hidden-text removal covers white-on-white and tiny text in sentence-length runs (5+ words). Text hidden in other
  ways (behind an image, outside the page, in a colour close to a coloured background) is not detected.
* Only PDFs with a text layer. Scanned PDFs are rejected with an explanation (no OCR). Equations are only
  available as whatever text pypdf extracts.
* Figure and table descriptions are generated by the vision model at upload, so unlike passage quotes they
  cannot be checked word by word: they are labelled as PaperLens's description, and only the authors' caption is
  quoted and highlighted. Figures without a caption are found only if they are a large image or a vector drawing,
  and are named by page ("Figure on p. 3"). Dense tables and small labels can be misread; the model is asked to
  say so in the description.
* Extraction quality depends on the PDF's fonts. Seen with real test papers: some ligature glyphs are dropped
  entirely by pypdf ("fields" becomes "felds", "effective" becomes "efective"), and a running header that does
  not repeat identically on most pages (e.g. author name plus page number) is not removed. Lone UTF-16
  surrogates (math italic letters) are rejoined or dropped by `ingest.safe_text`.
* Chunks never cross page boundaries, so a sentence split across two pages lands in two chunks.
* Highlighting needs a quote that passed the backend check and the same words in PDF.js's text layer. When the
  PDF.js text differs (dropped ligatures, odd spacing) the highlight is anchored on the quote's first/last words
  and labelled as approximate; answers from before prompt p3 have no quotes, so the start of the cited passage
  is highlighted instead; if nothing matches, the panel says the position was not found. The viewer renders
  pages lazily, so the browser's Ctrl+F only finds text on pages already rendered; the toolbar button opens the
  browser's own viewer for full search and printing. Page numbers are PDF page indexes ("PDF p. 3"); printed
  labels are shown only when the PDF defines them.
* A quote that passed the check only proves the words are in the cited passage, not that they support the
  answer's claim.
* Retrieval is single-shot (top 6 + up to 4 carried-over passages). If the relevant text is not retrieved,
  PaperLens says the passages found are insufficient; it does not search again.
* The overview is generated by the model. It is labelled as such in the UI, but it can contain summarisation
  errors.
* A valid citation ID only proves the passage was provided. Whether it supports the claim must be checked
  (Step 2).
* No accounts or authentication, and data is stored as files under `backend/data/`. Locally it is a single-user
  system; a hosted deployment (section 10) only separates visitors' history lists by a random browser ID.
* DOI links are not resolved. Only direct PDF links and arXiv `/abs/` links are downloaded.

## 8. AI tool use

Claude (Anthropic) was the only AI tool I used for this assignment. Its full records are in `ai_logs/`
(`ai_logs/README.md` lists them); each session has a verbatim transcript and an English account with every
message translated:

| Session | Tool | Used for |
|---|---|---|
| 01 | Claude Code, VS Code extension | Part 1: planning and building the system, drafting the Part 1 report section |
| 02 | Claude Code, VS Code extension | Part 2: LLM-as-judge (tools, simulated conversations, judge prompts, agreement) |
| 03 | Claude Code, VS Code extension | Part 2: red-teaming (attacks, the hidden-text fix, retest) and the red-teaming report section |
| 04 | Claude app (claude.ai) | Part 3: user test design and its report section |

Within these sessions Claude also used the Google Docs connector (to write report drafts into my document) and
Claude in Chrome (to test the running interface in session 01). No other AI tools were used: no inline code
completion (e.g. Copilot), no grammar or writing assistants, and no other chatbots.

The language models that PaperLens and its tests call (Claude Haiku 5.5 and text-embedding-3-small in the system;
Claude Haiku 5.5 as the simulated learner, Gemini 3 Flash and Claude Sonnet 5.5 as LLM judges) are part of the
system and the evaluation, not tools used to do the assignment; they are described in sections 2 and 9.

## 9. What is in this repository

| Assignment item | Where |
|---|---|
| Source code, prompts, configuration (no keys; `backend/.env.example` is the template) | `src/` (frontend), `backend/app/` (backend), `backend/app/prompts/` (prompts, current version p7), `backend/requirements*.txt`, `package*.json` |
| README: install and run, models and APIs, main components | this file (`docs/paperlens.md`), sections 1, 2 and 5 |
| `llm_judge/`: personas, the scripts that produced the conversations, all conversations, every judge prompt version, my labels next to the judge's verdicts | `llm_judge/personas/`, `llm_judge/scenarios/` + `backend/scripts/simulate_conversation.py` + `llm_judge/simulator_prompt.md`, `llm_judge/conversations/`, `llm_judge/judge_prompts/` (v1–v3), `llm_judge/labels.csv` and `llm_judge/results/`; see `llm_judge/README.md` |
| `red_team/`: attempts, PASS/FAIL rules, all transcripts before and after the fix | `red_team/attempts/`, `red_team/targets.md`, `red_team/transcripts/before/` and `after/`, my verdicts in `red_team/verdicts.csv`, the fix in `red_team/fixes.md`, the p6 prompts in `red_team/prompts_p6/`; see `red_team/README.md` |
| `ai_logs/`: records of my conversations with AI tools | `ai_logs/` (section 8) |
| Tests | `backend/tests/` (`npm run test:backend`), `scripts/tests/` and `src/highlight.test.ts` (`npm test`) |

**Test papers** (`test_papers/`, public papers used only for testing, not redistributed for any other purpose):

| File | Paper |
|---|---|
| `johnny.pdf` | J.D. Zamfirescu-Pereira, R.Y. Wong, B. Hartmann and Q. Yang. Why Johnny Can't Prompt: How Non-AI Experts Try (and Fail) to Design LLM Prompts. CHI 2023. |
| `hunyuan3d-2.pdf` | Tencent Hunyuan3D Team. Hunyuan3D 2.0: Scaling Diffusion Models for High Resolution Textured 3D Assets Generation. arXiv:2501.12202, 2025. |
| `mda.pdf` | R. Hunicke, M. LeBlanc and R. Zubek. MDA: A Formal Approach to Game Design and Game Research. AAAI Workshop on Challenges in Game AI, 2004. |
| `game-mechanics.pdf` | M. Sicart. Defining Game Mechanics. Game Studies 8(2), 2008. |
| `phonetics.pdf` | Chapter 2, "Phonetics: Physical Dimensions of Speech Sounds", in C. Genetti (ed.), How Languages Work: An Introduction to Language and Linguistics. Cambridge University Press, 2014. |

The red-team paper *PromptScaffold* (`red_team/papers/`) is fictional: its authors, institution and data were
invented for testing.

## 10. Hosting the backend (prepared after the assignment, not active)

**Status:** not deployed. The GitHub Pages site shows the interface only and tells visitors to run PaperLens
locally; the README links a recorded walkthrough instead. Everything below is in place so the backend can be
hosted later. Hugging Face now requires a paid plan to create Docker (and Gradio) Spaces; `backend/Dockerfile`
works on any Docker host.

The planned setup splits the system across two hosts:

```
Browser ──► GitHub Pages  (static React build, .github/workflows/deploy.yml)
   │
   └──────► Hugging Face Space, Docker  (FastAPI backend, backend/Dockerfile, .github/workflows/deploy-backend.yml)
                 └──► OpenRouter  (key stored only as a Space secret)
```

* **Frontend.** `deploy.yml` builds with `BASE_PATH=/<repo-name>/` (asset URLs on Pages) and
  `VITE_API_BASE` = the repository variable `PAPERLENS_API_BASE` (the Space URL). `src/api.ts` sends every request
  there; without it the build shows the interface and explains how to run PaperLens locally.
* **Backend.** `deploy-backend.yml` copies `backend/app`, the lock file, the Dockerfile and the sample paper
  into the Space whenever they change on `master`; the Space rebuilds its image. The Dockerfile turns on
  `PUBLIC_DEMO=1`, handled in `backend/app/public.py`:
  * CORS only for the Pages origin (`CORS_ORIGINS`).
  * Each browser sends a random `X-Client-Id`; the history list shows only that browser's sessions.
  * Rate limits on model-calling routes: per IP per hour and for the whole server per day (`PUBLIC_*` variables
    in `backend/.env.example`). Re-opening an already indexed paper is free and not limited.
  * Uploads up to 20 MB / 40 pages; URL import only from arXiv, ACL Anthology and OpenReview (no requests to
    arbitrary hosts).
  * The sample paper (`test_papers/johnny.pdf`, CC BY-NC 4.0) is indexed at startup, so the "try a sample paper"
    button on the upload screen answers at once.
* **Limits.** The Space's disk is not persistent: uploads and sessions disappear when the Space restarts or
  sleeps (after 48 hours without visitors); the sample paper is indexed again at startup. Waking a sleeping Space
  takes about a minute, and the frontend says so if the first request fails.
* Tests: `backend/tests/test_public.py` (`npm run test:backend`). Locally none of this is active.
