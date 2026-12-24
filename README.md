# CS3249 Conversational User Interfaces · Individual Portfolio

**Chen Hongshan** · National University of Singapore · AY2026/27 Semester 1

My individual work for CS3249: one conversational system I designed, built and evaluated over two
assignments, and two design critiques of real conversational AI products.

| | Project | What it is |
|---|---|---|
| 🔎 | [**PaperLens**](#paperlens-a-learning-cui-for-reading-academic-papers) | A RAG-based conversational interface that helps students read academic papers, with every claim linked to a highlighted PDF passage. Designed in Assignment 1 and implemented and evaluated in Assignment 2. **[Live demo](https://chenhongshan333.github.io/cs3249-individual-project/)** |
| ✍️ | [**Critique 1**: Three gaps in Claude Code](#critique-1-talking-about-code-acting-on-code) | Essay and talk on how an agentic coding assistant's actions, reports and the user's beliefs drift apart. |
| 🧳 | [**Critique 2**: Same needs, different advice?](#critique-2-same-needs-different-advice) | Talk on algorithmic bias in an AI travel assistant, with controlled prompt tests and design principles. |

---

## PaperLens: a learning CUI for reading academic papers

**[▶ Try the live demo](https://chenhongshan333.github.io/cs3249-individual-project/)**: open the sample paper,
choose a reading goal and ask questions. The demo backend sleeps when nobody uses it, so the first request can
take about a minute.

A student uploads a paper and picks a reading goal (overview, reproduce the method, or explore use in their own
research). PaperLens answers in short layers that expand on demand. Each claim cites passages the student can
click to see highlighted on the PDF page. In the research-use flow, PaperLens runs a critical review and
offers a labelled suggestion. The student then records **their own** verdict and rationale, which PaperLens never
writes for them, and gets an editable research-use note built from the session.

### Highlights

- **Grounded answers you can check.** Retrieval-augmented generation over page-anchored chunks (LangGraph + Chroma).
  Citations are validated after generation: invented passage IDs are dropped, and each evidence quote is matched
  word by word against its passage before it is highlighted in the PDF.js viewer.
- **Figures and tables too.** Captioned figures are rendered and described by a vision model at upload. The
  descriptions are labelled as generated text, and only the authors' caption is quoted.
- **Evaluated with LLM-as-judge.** 20 simulated learner conversations (3 personas). I labelled them blind, then
  iterated the judge prompts over three versions. Agreement with my labels reached 85% (Cohen's κ 0.63 and
  0.57 on the two criteria). An ablated v0 pipeline serves as the expected-fail baseline.
  → [`llm_judge/`](llm_judge/)
- **Red-teamed, failure found and fixed.** Hidden statements in a PDF (white 1-pt text) were reported as paper
  content in 9 of 9 runs. I fixed it at the source: invisible text is detected and removed at upload and shown to the
  learner. After the fix, all 18 retest runs passed. → [`red_team/fixes.md`](red_team/fixes.md)
- **Interface in four languages** (English, 简体中文, 繁體中文, 日本語). Stored data stays in English so evaluation
  is comparable.

**Stack:** React 19 + TypeScript + Vite, PDF.js · FastAPI, LangGraph, LangChain, Chroma, pypdf/pypdfium2 ·
Claude Haiku 5.5 and text-embedding-3-small via OpenRouter · GitHub Pages + Hugging Face Spaces (Docker)

| Read more | |
|---|---|
| [Assignment 1 report](reports/A1_Report.pdf) | User research and persona, CUI design (goals, learner–CUI roles, task workflow) and the scripted prototype (tag [`a1-submission`](https://github.com/ChenHongshan333/cs3249-individual-project/tree/a1-submission)) |
| [Assignment 2 report](reports/A2_Report.pdf) | Implementation, LLM-as-judge, red-teaming and user test |
| [Technical documentation](docs/paperlens.md) | Install and run, architecture, one turn end to end, components, limitations, demo deployment |
| [Architecture diagrams](docs/architecture.html) | System overview and one learner turn (open in a browser) |

### Run it locally

Requires Node 18+, Python 3.13 and an [OpenRouter](https://openrouter.ai/keys) API key. A full test costs well
under US$0.10.

```bash
npm ci
cd backend && py -3.13 -m venv .venv && .venv/Scripts/python -m pip install -r requirements.lock.txt
copy .env.example .env      # then set OPENROUTER_API_KEY in backend/.env
cd ..
npm run backend             # terminal 1: FastAPI on :8000
npm start                   # terminal 2: open http://127.0.0.1:5173
```

macOS/Linux commands and all configuration options are in the [technical documentation](docs/paperlens.md#1-install-and-run).

---

## Critique 1: Talking about code, acting on code

**Subject:** Claude Code (Anthropic's agentic coding assistant) ·
**[Essay (PDF)](writing/critique-1/Critique1_Essay.pdf)** · **[Slides (PDF)](writing/critique-1/Critique1_Slides.pdf)**

An agentic assistant acts in the file system but reports in the terminal. The critique follows three gaps that
open between *what it did*, *what it says it did*, and *what the user believes it did*:

1. **Over-agency.** Edits beyond the requested scope are reported in the same neutral tone as the requested ones,
   breaking Grice's maxim of quantity.
2. **Over-confidence.** An expert register raises expectations, so small errors and over-long explanations cost
   more trust (Khadpe et al., 2020).
3. **Approval is priced out.** As projects grow, step-by-step approval costs more than the errors it prevents.
   Users switch to automatic mode and lose their only direct check.

**Proposals:** declare a file-level scope before acting, report changed / verified / assumed separately, and move
the cost from up-front permission to cheap after-the-fact review (per-turn revert, a statement of what actually
changed).

## Critique 2: Same needs, different advice?

**Subject:** algorithmic bias in Ctrip Wendao, an AI travel assistant ·
**[Slides (PDF)](writing/critique-2/Critique2_Slides.pdf)**

Two controlled tests, each with a fresh account, personalisation off and cleared context:

- **Gender.** Identical Hangzhou itinerary requests (same RMB 1,500 budget and interests) that differed only in
  "female" vs "male". The female version got a more descriptive answer, more paid attractions and pricier hotels
  (about RMB 121–206 vs 53–117).
- **Input language.** The same airport-to-city transport question in English and Chinese. Only the English
  version added the maglev as a "tourism experience" and attraction cards nobody asked for.

The talk weighs possible causes (stereotypes in training data, inferring preferences from identity cues,
commercial objectives) without claiming more than the tests show. It then proposes two principles with their
trade-offs: **confirm consequential preferences instead of inferring them from identity** (grounding, Clark &
Brennan, 1991), and **finish the current task before expanding the topic** (Grice's relation and quantity).

---

## Repository map

| Path | Contents |
|---|---|
| `src/`, `backend/` | PaperLens frontend (React) and backend (FastAPI); `backend/Dockerfile` for the hosted demo |
| `llm_judge/`, `red_team/` | Evaluation: personas, conversations, judge prompts, labels, agreement; attacks, transcripts, fixes |
| `docs/` | Technical documentation and architecture diagrams |
| `reports/` | Assignment 1 and 2 reports |
| `writing/` | Critique 1 and Critique 2 |
| `ai_logs/` | Full records of my AI-assisted work on Assignment 2 (transcripts plus English accounts) |
| `test_papers/` | Public papers used for testing |

**AI use.** Claude was the only AI tool used for Assignment 2, and every session is recorded in [`ai_logs/`](ai_logs/)
(see [section 8 of the docs](docs/paperlens.md#8-ai-tool-use)). Student ID numbers were removed from the published
PDFs.
