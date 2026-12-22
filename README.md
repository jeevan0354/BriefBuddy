<div align="center">

<img src="assets/banner.svg" alt="BriefBuddy — vague client request in, structured project brief out" width="100%"/>

# BriefBuddy

### Six Gemini AI agents that turn vague client requests into structured, evidence-backed project briefs — before a single line of code is written.

[![Gemini AI](https://img.shields.io/badge/AI-Google%20Gemini-7c6cff?style=for-the-badge&logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![Vercel](https://img.shields.io/badge/Deploy-Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://vercel.com/)
[![JavaScript](https://img.shields.io/badge/JavaScript-ES2022-f7df1e?style=for-the-badge&logo=javascript&logoColor=black)](https://developer.mozilla.org/en-US/docs/Web/JavaScript)
[![SHA-256](https://img.shields.io/badge/Ledger-SHA--256-3ddc97?style=for-the-badge&logo=letsencrypt&logoColor=white)](#-tamper-evident-decision-ledger)
[![Hackathon](https://img.shields.io/badge/Hackathon-Round%202-ff6b7a?style=for-the-badge&logo=github&logoColor=white)](#)

**Paste a real client request → agents analyse it → clarify what's unclear → approve → download the brief.**
No login. No setup. Works end-to-end in the browser.

</div>

---

## 🎯 The problem

Freelancers, developers, startups and small teams constantly receive client requests like:

> *"Hi, I need a modern website for my bakery. Customers should order online and pay by UPI. Please make it fast and launch soon…"*

What does *modern* mean? How *fast*? *Soon* — this week or this month? What's the budget? Who manages the menu? **Unclear expectations about features, deadlines, budgets and deliverables are the #1 cause of scope creep, delays and disputes** — and they are cheapest to fix *before* development starts.

## 💡 The solution

**BriefBuddy** is an AI-powered multi-agent platform for intelligent requirement discovery. It reads the raw client message and splits it into three buckets:

| | Bucket | What it means |
|---|---|---|
| ✅ | **Confirmed** | Concrete requirements the client explicitly asked for — each backed by an **evidence quote copied verbatim** from their message |
| ⚠️ | **Unclear** | Vague wording (*modern, fast, soon, simple, cheap…*) flagged with a **clarification question** and tappable answer options |
| 🔍 | **Missing** | Decisions the client never mentioned — deadline, budget, platform, payments, design, hosting… — surfaced *before* they become arguments |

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

- 🤖 **Real Gemini AI analysis** — serverless agent orchestration with structured JSON output
- 🧾 **Evidence-backed requirements** — every confirmed item quotes the client's exact words
- 💬 **Interactive clarification** — unclear/missing items become questions with one-tap options (or type the client's exact answer)
- ✋ **Human approval workflow** — approve, edit inline, or reject any requirement
- 🛠 **Tech-stack recommendations** — matched to detected features (payments → Razorpay, booking → notifications, …)
- ⛓ **Tamper-evident ledger** — SHA-256 hash chain over every analysis, answer and approval, with one-tap **Verify chain**
- 📄 **Exportable brief** — copy to clipboard, download Markdown, or print to PDF
- 💾 **Saved projects** — pick up any brief later, stored per-browser
- 🛟 **Never breaks** — if the Gemini key is missing or the API is down, a built-in analysis engine completes the same workflow
- 🌑 **Bento Grid + Dark Mode UI** — responsive, mobile-first, no build step

## ⛓ Tamper-evident decision ledger

Every agent step and human decision is appended to a **SHA-256 hash-chained ledger**: each entry contains the hash of the previous one. Change any past entry and verification fails at exactly that point — so the brief's history is provably intact when a client later asks *"who agreed to this?"*

---

## 🧰 Tech stack

### Implemented in this repository

| Layer | Technology | Why |
|---|---|---|
| 🤖 AI agents | **Google Gemini API** (`gemini-2.5-flash`) | Fast, structured JSON output for multi-agent analysis |
| ⚙️ Backend | **Vercel Serverless Functions** (Node.js) | API key stays server-side; zero servers to manage |
| 🎨 Frontend | **HTML5 · CSS3 · Vanilla JavaScript** | No build step, instant load, bento-grid dark UI |
| 🔐 Integrity | **SHA-256** (Web Crypto API) | Hash-chained, tamper-evident decision ledger |
| 💾 Storage | **localStorage** | Saved projects per browser, works offline after load |
| 📄 Export | **Print-to-PDF + Markdown** | Clean brief in one tap |
| 🚀 Hosting | **Vercel** | Git-based deploys with HTTPS |

### Production roadmap (proposed architecture)

| Layer | Technology |
|---|---|
| Frontend | React.js · Vite · Tailwind CSS · shadcn/ui |
| Backend | Python · FastAPI |
| Agent orchestration | LangGraph (supervisory multi-agent graph) |
| AI integration | Google Gemini API |
| Database | MongoDB |
| Caching / task coordination | Redis |
| Real-time communication | WebSockets |
| Integrity verification | SHA-256 hash-chained ledger |
| PDF generation | ReportLab |
| Tooling | Git · GitHub · VS Code |

---

## 🚀 Run it locally

```bash
git clone https://github.com/jeevan0354/BriefBuddy.git
cd BriefBuddy

# With the Gemini agent (recommended):
GEMINI_API_KEY=your_key_here npx vercel dev

# Or without a key — the built-in fallback engine runs the full workflow:
npx serve .
```

Get a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

## ▲ Deploy on Vercel

1. Import this repository at [vercel.com/new](https://vercel.com/new) — root directory = repository root, no build command.
2. In **Settings → Environment Variables**, add:
   - `GEMINI_API_KEY` — your key from Google AI Studio *(never commit this to GitHub)*
   - `GEMINI_MODEL` — optional, defaults to `gemini-2.5-flash`
3. Deploy. Every push to `main` redeploys automatically.

## 📁 Project structure

```
BriefBuddy/
├── index.html          # Bento-grid dark UI shell
├── styles.css          # Dark mode design system + print/PDF styles
├── app.js              # UI logic: analyse, clarify, approve, ledger, export
├── engine.js           # Built-in fallback analysis engine + SHA-256 ledger
├── api/
│   └── analyze.js      # 🤖 Gemini multi-agent serverless function
└── assets/             # README banner, preview & architecture artwork
```

## 🔐 Security notes

- The Gemini API key lives **only** in a server-side environment variable — it is never sent to the browser or committed to this repo.
- All user text is HTML-escaped before rendering.
- Evidence quotes are verified verbatim server-side before results are returned.

---

<div align="center">

### Built for the hackathon — Round 2: from idea to a functional, end-to-end product.

**BriefBuddy** · *Stop guessing what the client wants. Prove it, clarify it, brief it.*

</div>
