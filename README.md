<div align="center">

<img src="assets/banner.svg" alt="BriefBuddy — vague client request in, structured project brief out" width="100%"/>

# BriefBuddy

### Six Gemini AI agents that turn vague client requests into structured, evidence-backed project briefs — before a single line of code is written.

[![React](https://img.shields.io/badge/React.js-61dafb?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![Vite](https://img.shields.io/badge/Vite-646cff?style=for-the-badge&logo=vite&logoColor=white)](https://vite.dev/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-38bdf8?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![shadcn/ui](https://img.shields.io/badge/shadcn%2Fui-000000?style=for-the-badge&logo=shadcnui&logoColor=white)](https://ui.shadcn.com/)
[![Gemini AI](https://img.shields.io/badge/AI-Google%20Gemini-7c6cff?style=for-the-badge&logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-1c3c3c?style=for-the-badge&logo=langchain&logoColor=white)](https://www.langchain.com/langgraph)
[![MongoDB](https://img.shields.io/badge/MongoDB-47a248?style=for-the-badge&logo=mongodb&logoColor=white)](https://www.mongodb.com/)
[![Vercel](https://img.shields.io/badge/Deploy-Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://vercel.com/)

**Main stack: React.js · Vite · Tailwind CSS · shadcn/ui** &nbsp;|&nbsp; Python · FastAPI · LangGraph · Google Gemini API · MongoDB · Redis · WebSockets · SHA-256 · ReportLab

**Paste a real client request → agents analyse and debate it → clarify what's unclear → approve → download the 17-section brief.**
No login. No setup. Works end-to-end in the browser.

</div>

---

## 🎯 The problem

Freelancers, developers, startups and small teams constantly receive client requests like:

> *"Hi, I need a modern website for my bakery. Customers should order online and pay by UPI. Please make it fast and launch soon…"*

What does *modern* mean? How *fast*? *Soon* — this week or this month? What's the budget? Who manages the menu? **Unclear expectations about features, deadlines, budgets and deliverables are the #1 cause of scope creep, delays and disputes** — and they are cheapest to fix *before* development starts.

## 💡 The solution

**BriefBuddy** is an AI-powered multi-agent platform for intelligent requirement discovery. It reads the raw client message and splits it into five buckets:

| | Bucket | What it means |
|---|---|---|
| ✅ | **Confirmed** | Concrete requirements the client explicitly asked for — each backed by an **evidence quote copied verbatim** from their message |
| ⚠️ | **Unclear** | Vague wording (*modern, fast, soon, simple, cheap…*) flagged with a **clarification question** and tappable answer options |
| 🔍 | **Missing** | Decisions the client never mentioned — deadline, budget, platform, payments, design, hosting… — surfaced *before* they become arguments |
| 🟣 | **Assumed / Risky** | Implied but unverified needs (refunds behind payments, roles behind admin) — never upgraded to confirmed without human approval |
| ⚪ | **Out of Scope** | Explicit exclusions/deferrals (“later”, “phase 2”) recorded so re-adding them is visible scope change |

Then a human stays in control: **answer clarifications, approve / edit / reject every requirement**, review the recommended tech stack, and export a clean, structured **project brief (copy · Markdown · PDF)**.

<div align="center">
<img src="assets/preview.svg" alt="BriefBuddy dashboard — dark bento-grid interface with confirmed, unclear and missing requirement tiles" width="100%"/>
<sub>Dark bento-grid interface (Apple / Linear inspired) — rounded cells, subtle borders, zero learning curve for judges and clients alike.</sub>
</div>

---

## 🤖 Meet the six agents

BriefBuddy uses a **hierarchical multi-agent architecture**: a Supervisor coordinates five specialised agents, and an Evidence Auditor cross-checks everything before it reaches you.

| Agent | Job |
|---|---|
| 🧭 **Supervisor** | Coordinates the analysis, merges findings, writes the project summary |
| ✅ **Requirements** | Extracts confirmed scope, sentence by sentence, with evidence |
| ⚠️ **Ambiguity** | Detects vague wording and turns it into clarification questions |
| 🔍 **Missing Info** | Finds undecided items the client never mentioned |
| 🛠 **Tech Advisor** | Matches a practical tech stack to the detected features |
| 🧾 **Evidence Auditor** | Verifies every quote exists **verbatim** in the request; records decisions in the hash-chained ledger |

> **Anti-hallucination by design:** the Evidence Auditor rejects any quote that doesn't exist character-for-character in the original client message. BriefBuddy never invents requirements the client didn't state.

<div align="center">
<img src="assets/architecture.svg" alt="BriefBuddy architecture — client request to Gemini agents to evidence audit to final brief, with SHA-256 ledger and fallback engine" width="100%"/>
</div>

---

## ✨ Features

- 🤖 **Real Gemini AI analysis** — six agents orchestrated as a **LangGraph** `StateGraph` in a **FastAPI** backend, structured JSON output
- 🧾 **Evidence-backed requirements** — every confirmed item quotes the client's exact words
- 💬 **Interactive clarification** — unclear/missing/assumed items become questions with one-tap options (or type the client's exact answer)
- ⚔️ **Agent Debate Arena** — proposer findings → challenge round → rebuttal → Evidence Auditor verdict, with dissent recorded in the ledger
- 🕸 **Dependency & provenance graph** — depends-on / conflicts-with / derived-from edges, ripple-effect highlighting, orphan (no-evidence) flags
- 💬 **Conversational Q&A** — ask about the brief; answers grounded in requirements with evidence citations (Gemini or retrieval fallback)
- 🔀 **What-If Simulator** — toggle payments/mobile/multi-language/AI chat/admin changes; see scope, dependency, complexity and readiness deltas
- 📡 **Scope Creep Radar** — paste a new client message; out-of-baseline and previously-deferred additions are flagged against the approved baseline
- 🎯 **Risk & Readiness Intelligence** — readiness score (0–100), top risks and complexity estimate (indicative only)
- 📥 **Document input** — paste a client message, chat export or voice-note transcript, or upload a .txt/.md file
- ✋ **Human approval workflow** — approve, edit inline, or reject any requirement
- 🛠 **Tech-stack recommendations** — matched to detected features (payments → Razorpay, booking → notifications, …)
- ⛓ **Tamper-evident ledger** — SHA-256 hash chain over every analysis, answer and approval, with one-tap **Verify chain**
- 📄 **17-section project brief** — overview → goals → users → confirmed/unclear/missing/out-of-scope → roles → flows → prioritised features → tech → architecture → dependencies → risks → assumptions log → acceptance checklist → decision record; copy, Markdown, or real **ReportLab-generated PDF**
- 💾 **Saved projects** — persisted in **MongoDB** when configured, always mirrored in browser localStorage
- 🔴 **Live agent progress** — **WebSocket** streaming shows each agent as it runs (with automatic HTTP fallback)
- ⚡ **Redis caching** — repeat analyses are served from cache; progress events publish to Redis pub/sub
- 🛟 **Never breaks** — if Gemini/MongoDB/Redis aren't configured, graceful fallbacks complete the same workflow
- 🌑 **Bento Grid + Dark Mode UI** — React + Tailwind + shadcn/ui, responsive and mobile-first

## ⛓ Tamper-evident decision ledger

Every agent step and human decision is appended to a **SHA-256 hash-chained ledger**: each entry contains the hash of the previous one. Change any past entry and verification fails at exactly that point — so the brief's history is provably intact when a client later asks *"who agreed to this?"*

---

## 🧰 Tech stack

### ⭐ Main stack

| Layer | Technology | Role |
|---|---|---|
| 🎨 Frontend | **React.js · Vite · Tailwind CSS · shadcn/ui** | Component-based bento-grid dashboard, fast dev/build tooling, utility-first styling with accessible UI components |
| ⚙️ Backend | **Python · FastAPI** | High-performance APIs for projects, requirement processing and user interactions |
| 🕸 Agent orchestration | **LangGraph** | Supervisory multi-agent graph coordinating the six specialised agents |
| 🤖 AI integration | **Google Gemini API** | Requirement extraction, ambiguity detection and technical evaluation |
| 🗄 Database | **MongoDB** | Projects, requirement versions, agent activity and decision history |
| ⚡ Caching / coordination | **Redis** | Task coordination and caching for agent workflows |
| 🔴 Real-time | **WebSockets** | Live agent activity and clarification updates |
| 🔐 Integrity | **SHA-256** | Tamper-evident, hash-chained activity ledger |
| 📄 PDF generation | **ReportLab** | Downloadable structured project briefs |
| 🛠 Tooling | **Git · GitHub · VS Code** | Version control and development |

### How it runs on Vercel

One repository, one deployment: the **React + Vite** frontend builds to static assets, and the **FastAPI** backend runs as a Python Vercel Function (`api/index.py`) — the API key and database credentials stay server-side in environment variables. WebSocket agent-progress streaming works on Vercel's Fluid compute; the frontend automatically falls back to the HTTP analyse endpoint if a socket can't connect, and to a built-in analysis engine if the backend is unreachable, so the workflow always completes for judges.

---

## 🚀 Run it locally

```bash
git clone https://github.com/jeevan0354/BriefBuddy.git
cd BriefBuddy

# Backend — FastAPI + LangGraph (terminal 1)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your GEMINI_API_KEY (optional but recommended)
uvicorn backend.main:app --reload --port 8000

# Frontend — React + Vite (terminal 2)
npm install
npm run dev            # http://localhost:5173, /api proxied to FastAPI
```

Get a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey). Without a key (or MongoDB/Redis), the built-in fallback engine, in-memory store and localStorage keep the full workflow working.

## ▲ Deploy on Vercel

1. Import this repository at [vercel.com/new](https://vercel.com/new) — root directory = repository root. Vercel auto-detects the Vite frontend build and the Python FastAPI function (`api/index.py`); `vercel.json` wires `/api/*` to FastAPI and everything else to the SPA.
2. In **Settings → Environment Variables**, add:
   - `GEMINI_API_KEY` — your key from Google AI Studio *(never commit this to GitHub)*
   - `GEMINI_MODEL` — optional, defaults to `gemini-2.5-flash`
   - `MONGODB_URI` — optional, e.g. a MongoDB Atlas connection string
   - `REDIS_URL` — optional, e.g. an Upstash Redis URL
3. Deploy. Every push to `main` redeploys automatically.

## 📁 Project structure

```
BriefBuddy/
├── index.html                  # Vite entry
├── src/                        # ⚛️ React frontend
│   ├── App.jsx                 #   Bento-grid dark UI: analyse → clarify → approve → brief
│   ├── components/ui/          #   shadcn/ui components (button, card, badge, tabs…)
│   └── lib/                    #   API/WebSocket client, SHA-256 ledger, fallback + intelligence engines
├── backend/                    # 🐍 Python + FastAPI backend
│   ├── main.py                 #   REST + WebSocket endpoints (/api/*)
│   ├── agents.py               #   🕸 LangGraph StateGraph — the six agents
│   ├── gemini_client.py        #   🤖 Google Gemini API (structured JSON)
│   ├── fallback_engine.py      #   Deterministic analysis fallback
│   ├── intelligence.py         #   Debate, dependencies, risk, what-if, scope-creep, Q&A, 17-section brief
│   ├── store.py                #   MongoDB projects + Redis cache/pub-sub
│   ├── ledger.py               #   SHA-256 hash-chained decision ledger
│   └── pdf.py                  #   📄 ReportLab PDF brief generation
├── api/
│   └── index.py                # ▲ Vercel Python entrypoint (FastAPI app)
├── tests/                      # Backend test suite (pytest)
├── requirements.txt            # Python dependencies
├── vercel.json                 # Vite build + /api routing
└── assets/                     # README banner, preview & architecture artwork
```

## 🔐 Security notes

- The Gemini API key lives **only** in a server-side environment variable — it is never sent to the browser or committed to this repo.
- All user text is HTML-escaped before rendering.
- Evidence quotes are verified verbatim server-side before results are returned.
