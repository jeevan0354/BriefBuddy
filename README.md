<div align="center">

<img src="assets/banner.svg" alt="BriefBuddy — vague client request in, structured project brief out" width="100%"/>

# BriefBuddy

### AI agents that turn vague client requests into structured, evidence-backed project briefs and proposals — before a single line of code is written.

[![React](https://img.shields.io/badge/React.js-61dafb?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-646cff?style=for-the-badge&logo=vite&logoColor=white)](https://vite.dev/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-38bdf8?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![shadcn/ui](https://img.shields.io/badge/shadcn%2Fui-000000?style=for-the-badge&logo=shadcnui&logoColor=white)](https://ui.shadcn.com/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-1c3c3c?style=for-the-badge&logo=langchain&logoColor=white)](https://www.langchain.com/langgraph)
[![Gemini AI](https://img.shields.io/badge/AI-Google%20Gemini-7c6cff?style=for-the-badge&logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![MongoDB](https://img.shields.io/badge/MongoDB-47a248?style=for-the-badge&logo=mongodb&logoColor=white)](https://www.mongodb.com/)
[![Vercel](https://img.shields.io/badge/Deploy-Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://vercel.com/)

**Main stack: React.js · Vite · Tailwind CSS · shadcn/ui** &nbsp;|&nbsp; Python · FastAPI · LangGraph · Google Gemini API · MongoDB · Redis · WebSockets · SHA-256 · ReportLab

**Paste a client request → agents analyse it → clarify what's unclear → approve → generate the 24-section proposal.**
No login required: guest mode runs the full workflow, and optional accounts add ownership and sharing. Gemini powers the intelligence when configured; a built-in deterministic engine (clearly labelled) completes the same workflow when it isn't.

</div>

---

## 🎯 The problem

Freelancers, developers, startups and small teams constantly receive client requests like:

> *"Hi, I need a modern website for my bakery. Customers should order online and pay by UPI. Please make it fast and launch soon…"*

What does *modern* mean? How *fast*? *Soon* — this week or this month? What's the budget? Who manages the menu? **Unclear expectations about features, deadlines, budgets and deliverables are a leading cause of scope creep, delays and disputes** — and they are cheapest to fix *before* development starts.

## 💡 The solution

**BriefBuddy** is an AI-powered multi-agent platform for intelligent requirement discovery. It reads the raw client message and splits it into seven buckets:

| | Bucket | What it means |
|---|---|---|
| ✅ | **Confirmed** | Concrete requirements the client explicitly asked for — each backed by an **evidence quote copied verbatim** from their message |
| ⚠️ | **Unclear** | Vague wording (*modern, fast, soon, simple, cheap…*) flagged with a **clarification question** and tappable answer options |
| 🔍 | **Missing** | Decisions the client never mentioned — deadline, budget, platform, payments, design, hosting… — surfaced *before* they become arguments |
| 🟣 | **Assumed / Risky** | Implied but unverified needs (refunds behind payments, roles behind admin) — never upgraded to confirmed without human approval |
| ⚪ | **Out of Scope** | Explicit exclusions/deferrals (“later”, “phase 2”) recorded so re-adding them is visible scope change |
| 🔴 | **Contradictory** | Both sides stated (“guest checkout” *and* “login mandatory”) — quoted verbatim, a human picks one |
| 💡 | **Suggested** | BriefBuddy's own proposals derived from open items — labelled as suggestions, never as client scope |

Then a human stays in control: **answer clarifications, review every requirement** (Pending / Accepted / Rejected / Modified / Deferred / Approved, with version history), run a guided **discovery interview**, generate a **24-section proposal**, put it in front of a **seven-stakeholder Virtual Boardroom**, and export **brief, proposal and boardroom PDFs**.

<div align="center">
<img src="assets/preview.svg" alt="BriefBuddy dashboard — dark bento-grid interface with requirement tiles" width="100%"/>
<sub>Dark bento-grid interface (Apple / Linear inspired) — rounded cells, subtle borders, zero learning curve.</sub>
</div>

---

## 🧠 The six intelligence systems

BriefBuddy is organised as six cooperating systems, all wired into the API (39 endpoints) and the UI. Task-level evidence lives in [docs/MASTER_STATUS.md](docs/MASTER_STATUS.md); the full write-up is [docs/FINAL_REPORT.md](docs/FINAL_REPORT.md).

| # | System | What it does |
|---|---|---|
| 1 | **Requirement Intelligence Engine (RIE)** | Six-agent LangGraph pipeline → seven requirement buckets with verbatim evidence, clarification questions, tech recommendations, debate, dependencies and risk. Gemini runs through a centralised LLMGateway (retry, circuit breaker, injection safeguards, evidence validation); every slice has a deterministic fallback |
| 2 | **Interactive Discovery** | Guided interview over domain decision trees (e-commerce, booking, SaaS, mobile, portfolio, enterprise) plus knowledge gaps from the analysis, with plain/technical phrasing, conditional follow-ups and answer provenance |
| 3 | **Proposal Generation** | 24-section, evidence-backed proposal with version history, per-section regeneration and explicit human approval; unknowns stay `Pending/TBD`, never invented |
| 4 | **Virtual Boardroom** | Seven stakeholder agents + a separate Supervisor review the audited brief in bounded rounds (review → challenge → re-evaluation → verdict). Advisory only — it never edits scope or grants approval |
| 5 | **Change Intelligence** | Impact analysis over the dependency graph (direct + indirect, transitive closure), version compare, scope-drift timeline, plus Scope Creep Radar and What-If simulation |
| 6 | **Quality & Accountability** | Definition of Done, acceptance criteria, test cases and a traceability matrix with coverage math; SHA-256 hash-chained decision ledger over every analysis, answer, review and approval |

Platform around them: optional accounts with RBAC and guest mode, `.txt`/`.md`/`.pdf`/`.docx` ingestion with upload hardening, grounded Q&A with citations, ReportLab PDFs, MongoDB/Redis with graceful fallbacks, and WebSocket progress streaming.

## 🤖 Meet the agents

BriefBuddy uses a **hierarchical multi-agent architecture**: a Supervisor coordinates specialised agents, and an Evidence Auditor cross-checks everything before it reaches you.

| Agent | Job |
|---|---|
| 🧭 **Supervisor** | Scopes the request, detects features, frames the analysis |
| ✅ **Requirements** | Extracts confirmed scope, sentence by sentence, with evidence |
| ⚠️ **Ambiguity** | Detects vague wording and turns it into clarification questions |
| 🔍 **Missing Info** | Finds undecided items the client never mentioned |
| 🛠 **Tech Advisor** | Matches a practical tech stack to the detected features |
| 🧾 **Evidence Auditor** | Verifies every quote exists **verbatim** in the request; assembles debate, dependencies and risk |
| 🏛 **Virtual Boardroom** | Project Manager, Technical Architect, Business/Financial Analyst, Security/Privacy, QA, UX/End-User and Client Representative, consolidated by a Boardroom Supervisor |

> **Anti-hallucination by design:** the Evidence Auditor blanks any quote that doesn't exist character-for-character in the original client message, and every Gemini output in every system is evidence-validated the same way — fabricated citations are rejected, never shown. BriefBuddy never invents requirements the client didn't state.

> **Honest labelling:** every output says which engine produced it — `Gemini AI agents via LangGraph (<model>)` or `built-in engine via LangGraph (Gemini fallback)`, with per-agent source badges in the UI. Fallback output is never dressed up as AI output, and human approval is never auto-granted.

<div align="center">
<img src="assets/architecture.svg" alt="BriefBuddy architecture — client request to agents to evidence audit to final brief, with SHA-256 ledger and fallback engine" width="100%"/>
</div>

---

## ✨ Features

- 🤖 **Gemini AI analysis when configured** — six RIE agents orchestrated as a **LangGraph** `StateGraph` in a **FastAPI** backend, structured JSON output through a centralised **LLMGateway**, per-agent deterministic fallback
- 🧾 **Evidence-backed requirements** — seven categories, every confirmed item quoting the client's exact words, verified server-side
- 💬 **Interactive clarification** — unclear/missing/assumed/contradictory/suggested items become questions with one-tap options (or type the client's exact answer)
- 🧭 **Discovery interview** — domain decision trees + knowledge gaps, conditional follow-ups, plain/technical literacy modes, provenance per answer
- 📄 **24-section proposal** — executive summary → human approval status, version history, section regeneration, human edits; plus the original **17-section brief** (copy · Markdown · PDF)
- 🏛 **Virtual Boardroom** — seven stakeholders + Supervisor, challenge round, bounded verdicts, dissent and conditions preserved
- ⚔️ **Agent Debate Arena** — proposer findings → challenge round → rebuttal → Evidence Auditor verdict, dissent recorded in the ledger
- 🕸 **Dependency & provenance graph** — depends-on / conflicts-with / derived-from edges, orphan (no-evidence) flags
- 🔀 **Change Intelligence** — impact analysis with transitive closure and labelled estimates, version compare, scope-drift timeline
- 📡 **Scope Creep Radar + What-If Simulator** — new client messages checked against the baseline; toggle payments/mobile/multi-language/AI chat/notifications/admin and see scope, complexity and readiness deltas
- 🎯 **Risk & Readiness + Quality system** — readiness score (0–100, indicative), Definition of Done, acceptance criteria, test cases, traceability matrix and coverage
- 💬 **Conversational Q&A** — ask about the brief; answers grounded in requirements with evidence citations (Gemini or retrieval fallback)
- 🤖 **AI chatbot** — floating assistant across the app; project-aware (requirements, proposal, boardroom verdict, risks) with evidence citations and suggested actions, Gemini via LLMGateway with labelled deterministic fallback
- 📥 **Document ingestion** — paste a client message or upload `.txt`/`.md`/`.pdf`/`.docx` (5 MB, signature-checked, exact-offset chunks, SHA-256 source records)
- ✋ **Human review workflow** — six review statuses, inline edits, per-requirement version history; approval is always a named human action
- 👥 **Accounts, RBAC & guest mode** — Argon2id + JWT with refresh rotation, owner/editor/viewer roles, invitations, BOLA protection; guests keep the full workflow
- ⛓ **Tamper-evident ledger** — SHA-256 hash chain over every analysis, answer and approval, with one-tap **Verify chain**
- 📑 **ReportLab PDFs** — 17-section brief, 24-section proposal report and Virtual Boardroom report
- 💾 **Saved projects** — persisted in **MongoDB** when configured (projects, users, refresh tokens, sources, discovery sessions), in-memory otherwise, always mirrored in browser localStorage
- 🔴 **Live progress** — **WebSocket** streaming for analysis and boardroom, with automatic HTTP and local-engine fallbacks
- ⚡ **Redis** — analysis caching, progress pub/sub and rate limiting when configured; optional ARQ background jobs
- 🛟 **Never breaks** — if Gemini/MongoDB/Redis aren't configured, graceful fallbacks complete the same workflow
- 🌑 **Bento Grid + Dark Mode UI** — React + Tailwind + shadcn/ui, 11 views (Dashboard, Projects, Analysis, Discovery, Proposal, Boardroom, Change, Quality, Ledger, Reports, Settings), responsive

## ⛓ Tamper-evident decision ledger

Every agent step and human decision is appended to a **SHA-256 hash-chained ledger**: each entry contains the hash of the previous one. Change any past entry and verification fails at exactly that point — so the brief's history is provably intact when a client later asks *"who agreed to this?"* (Tamper-*evident*, not tamper-proof: the chain is unsigned today — see [docs/SECURITY.md](docs/SECURITY.md).)

---

## 🧰 Tech stack

### ⭐ Main stack

| Layer | Technology | Role |
|---|---|---|
| 🎨 Frontend | **React.js · Vite · Tailwind CSS · shadcn/ui** | Component-based bento-grid dashboard, fast dev/build tooling, utility-first styling with accessible UI components (JSX/JavaScript today; TypeScript migration deferred — [ADR-0004](docs/adr/ADR-0004-typescript-deferred.md)) |
| ⚙️ Backend | **Python · FastAPI** | 39-endpoint API (37 HTTP + 2 WebSockets) for analysis, projects, discovery, proposal, boardroom, change, quality and reports |
| 🕸 Agent orchestration | **LangGraph** | Supervisory multi-agent graphs for the RIE pipeline and the Virtual Boardroom |
| 🤖 AI integration | **Google Gemini API** | Requirement extraction, discovery questions, proposal/boardroom/change/quality intelligence — structured JSON through a centralised LLMGateway, deterministic fallback everywhere |
| 🗄 Database | **MongoDB** | Projects, users, refresh tokens, ingested sources, discovery sessions (optional; in-memory + localStorage fallback) |
| ⚡ Caching / coordination | **Redis** | Analysis caching, progress pub/sub, rate limiting, optional ARQ jobs (optional; skipped gracefully) |
| 🔴 Real-time | **WebSockets** | Live agent/boardroom progress, with HTTP/local fallbacks |
| 🔐 Integrity & auth | **SHA-256 · Argon2id · JWT** | Tamper-evident hash-chained ledger; password hashing and rotating refresh tokens |
| 📄 PDF generation | **ReportLab** | Brief, proposal and boardroom report PDFs |
| 🛠 Tooling | **Git · GitHub · VS Code** | Version control and development |

### How it runs on Vercel

One repository, one deployment: the **React + Vite** frontend builds to static assets, and the **FastAPI** backend runs as a Python Vercel Function (`api/index.py`) — the API key and database credentials stay server-side in environment variables. WebSocket progress depends on the hosting runtime supporting long-lived connections; the frontend automatically falls back to the HTTP analyse endpoint, and then to a built-in browser engine, so the workflow always completes. For guaranteed realtime streaming and background workers, the backend can move to a long-lived host — see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [ADR-0005](docs/adr/ADR-0005-vercel-serverless-backend-host.md).

---

## 🚀 Run it locally

```bash
git clone https://github.com/jeevan0354/BriefBuddy.git
cd BriefBuddy

# Backend — FastAPI + LangGraph (terminal 1)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your GEMINI_API_KEY (optional)
uvicorn backend.main:app --reload --port 8000

# Frontend — React + Vite (terminal 2)
npm install
npm run dev            # http://localhost:5173, /api proxied to FastAPI

# Tests — no keys or services needed (Gemini is mocked/absent)
pip install -r requirements-dev.txt && pytest tests/ -q   # 64 tests
```

Get a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey). Without a key (or MongoDB/Redis), the built-in fallback engine, in-memory store and localStorage keep the full workflow working.

## ▲ Deploy on Vercel

1. Import this repository at [vercel.com/new](https://vercel.com/new) — root directory = repository root. Vercel auto-detects the Vite frontend build and the Python FastAPI function (`api/index.py`); `vercel.json` wires `/api/*` to FastAPI and everything else to the SPA.
2. In **Settings → Environment Variables**, add:
   - `GEMINI_API_KEY` — your key from Google AI Studio *(never commit this to GitHub)*
   - `GEMINI_MODEL` — optional, defaults to `gemini-2.5-flash`
   - `MONGODB_URI` — optional, e.g. a MongoDB Atlas connection string
   - `UPSTASH_REDIS_REST_URL` + `UPSTASH_REDIS_REST_TOKEN` — optional, Upstash Redis over REST (preferred on serverless); or `REDIS_URL` for a classic Redis connection
   - `JWT_SECRET` — long random string for auth tokens (without it an insecure dev fallback is used and `/api/health` says so)
   - `CORS_ORIGINS` — optional comma-separated allowlist (defaults to `*`)
3. Deploy, then check `GET /api/health` — it reports which integrations are configured/connected (booleans only, never secrets).

Full runbook, backend-host options, backups and honest limits: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## 📚 Documentation

| Doc | Contents |
|---|---|
| [docs/FINAL_REPORT.md](docs/FINAL_REPORT.md) | Final report: problem, architecture, six intelligence systems, security, testing, deployment, limitations |
| [docs/MASTER_STATUS.md](docs/MASTER_STATUS.md) | Phase 0–9 task status with file/route/test evidence, outstanding gates, known inconsistencies |
| [docs/API.md](docs/API.md) | All 39 endpoint & WebSocket contracts as wired |
| [docs/DATABASE.md](docs/DATABASE.md) | 5 MongoDB collections, embedded artefacts, Redis, localStorage, provenance |
| [docs/PRODUCT.md](docs/PRODUCT.md) | Vision, PRD summary, personas, journeys, six-systems catalogue |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System/component/deployment architecture, RIE vs Boardroom boundary, trust boundaries |
| [docs/AGENTS.md](docs/AGENTS.md) | Agent specifications: RIE agents, Virtual Boardroom, discovery |
| [docs/SECURITY.md](docs/SECURITY.md) | Threat model, prompt-injection safeguards, auth/RBAC/BOLA |
| [docs/TESTING.md](docs/TESTING.md) | Test strategy and inventory |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Env vars, Vercel + backend-host options, health checks, backups |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | End-user walkthrough |
| [docs/PRESENTATION.md](docs/PRESENTATION.md) | Presentation material |
| [docs/adr/](docs/adr/README.md) | Architecture decision records (ADR-0001 … ADR-0006) |

## 📁 Project structure

```
BriefBuddy/
├── index.html                  # Vite entry
├── src/                        # ⚛️ React frontend (JSX)
│   ├── App.jsx                 #   Analysis workspace: analyse → clarify → review → brief
│   ├── components/             #   AppShell + Dashboard/Projects/Discovery/Proposal/
│   │                           #   Boardroom/Change/Quality/Ledger/Reports/Settings/Auth panels
│   ├── components/ui/          #   shadcn/ui components (button, card, badge, tabs…)
│   └── lib/                    #   API/WebSocket client, auth, source labelling, exports,
│                               #   SHA-256 ledger, fallback + intelligence engines
├── backend/                    # 🐍 Python + FastAPI backend (modular monolith)
│   ├── main.py                 #   Core REST + WebSocket endpoints, middleware, router wiring
│   ├── agents.py               #   🕸 LangGraph StateGraph — the six RIE agents
│   ├── llm_gateway.py          #   Centralised Gemini gateway (retry/circuit-breaker/guards)
│   ├── gemini_client.py        #   🤖 Google Gemini API (structured JSON)
│   ├── fallback_engine.py      #   Deterministic analysis fallback (per-agent slices)
│   ├── intelligence.py         #   Debate, dependencies, risk, what-if, scope-creep, Q&A, brief
│   ├── auth.py / access.py     #   Argon2id + JWT, RBAC, guest mode, BOLA guard, rate limiting
│   ├── ingestion.py            #   .txt/.md/.pdf/.docx extraction with upload hardening
│   ├── discovery.py            #   Domain decision trees + knowledge-gap interview
│   ├── proposal.py             #   24-section proposal generation + versioning
│   ├── boardroom.py            #   Virtual Boardroom LangGraph (7 stakeholders + Supervisor)
│   ├── change.py / quality.py  #   Change impact/compare/drift; DoD/criteria/tests/traceability
│   ├── models.py               #   Pydantic API contract models
│   ├── store.py                #   MongoDB (5 collections) + Redis + in-memory fallback
│   ├── jobs.py                 #   Optional ARQ background jobs, in-process fallback
│   ├── ledger.py               #   SHA-256 hash-chained decision ledger
│   └── pdf.py                  #   📄 ReportLab brief/proposal/boardroom PDFs
├── api/
│   └── index.py                # ▲ Vercel Python entrypoint (FastAPI app)
├── docs/                       # 📚 Final report, status, API, database, security, ADRs…
├── tests/                      # Backend test suite (pytest, 64 tests)
├── requirements.txt            # Python dependencies
├── vercel.json                 # Vite build + /api routing
└── assets/                     # README banner, preview & architecture artwork
```

## 🔐 Security, privacy & honest limits

- The Gemini API key lives **only** in a server-side environment variable — it is never sent to the browser or committed to this repo.
- **Guest mode is the default:** guest projects are scoped by a browser-held guest ID, and unowned guest-pool projects on a shared deployment should be treated as public. Accounts add ownership, RBAC and BOLA protection ([ADR-0003](docs/adr/ADR-0003-guest-mode-optional-auth.md)).
- **Synthetic data only to Gemini** until billing/privacy approval is recorded (DEC-OPEN-03, [ADR-0006](docs/adr/ADR-0006-synthetic-data-only-gemini.md)). Every Gemini path is currently **mock-tested**; no live Gemini call has been verified from this repository.
- **Live MongoDB, Redis and ARQ are unverified** from this repository; their in-process fallbacks are what the test suite exercises. TypeScript is deferred ([ADR-0004](docs/adr/ADR-0004-typescript-deferred.md)), and browser visual QA (screenshots, responsive/accessibility verification) is still outstanding.
- All user/model text is escaped before rendering (UI and PDF); evidence quotes are verified verbatim server-side before results are returned; client text is treated as data, never as instructions, in every LLM prompt.
- Full threat model and controls: [docs/SECURITY.md](docs/SECURITY.md). Verified status and gates: [docs/MASTER_STATUS.md](docs/MASTER_STATUS.md).
