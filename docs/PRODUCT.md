# BriefBuddy — Product

> Status note: features marked **Exists** are verified in the current tree;
> **In-progress** features are assigned to concurrent engineers and must not
> be marketed as shipped until verified (see [MASTER_STATUS.md](MASTER_STATUS.md)).

## Vision

Every software project starts as a vague message. BriefBuddy turns that
message into a structured, evidence-backed project brief — what is confirmed,
what is unclear, what was never decided, what is merely assumed, and what is
explicitly out of scope — **before** estimation, design, or code, while a
human stays in control of every decision.

The product promise is narrow and defensible: *BriefBuddy never invents
requirements the client didn't state.* Every confirmed item carries a
verbatim evidence quote from the client's own words, checked character-for-
character; everything else is labelled as a question, an assumption, or an
exclusion.

## Problem

Freelancers, developers, startups, and small teams receive requests like
"modern website, online ordering, UPI payments, fast, launch soon." Undefined
scope, deadlines, budgets, and deliverables are a leading cause of scope
creep, delays, and disputes — and they are cheapest to fix before development
starts. Today that clarification happens (or doesn't) over scattered chats,
with no record of who agreed to what.

## PRD summary

### Core workflow (Exists)

1. **Intake** — paste a client request (20–8,000 chars; longer input is
   truncated server-side today), or upload a `.txt`/`.md` file (client-side
   read). PDF/DOCX ingestion is **In-progress**.
2. **Analyse** — six LangGraph agents (Supervisor, Requirements, Ambiguity,
   Missing Info, Tech Advisor, Evidence Auditor) classify the request into
   five buckets: Confirmed, Unclear, Missing, Assumed/Risky, Out of Scope.
   Gemini when configured; deterministic fallback otherwise; the source is
   always labelled honestly.
3. **Clarify** — unclear/missing/assumed items become questions with one-tap
   options or a free-text client answer.
4. **Review** — approve, edit inline, or reject every requirement. Richer
   review statuses are **In-progress**.
5. **Decide** — Debate Arena, dependency graph, Risk & Readiness, What-If
   Simulator, Scope Creep Radar, grounded Q&A.
6. **Export** — 17-section brief via copy, Markdown, or ReportLab PDF.
   A 24-section proposal and reports PDF are **In-progress**.
7. **Record** — every analysis, answer, and approval is appended to a
   SHA-256 hash-chained ledger with one-tap verification.

### Guest-first (Exists) with optional accounts (In-progress)

No login is required to run the full workflow (ADR-0003). Authentication,
RBAC, and per-user project ownership are **In-progress**; until they land,
projects stored server-side are not access-controlled and the product must
be presented as a guest/demo workspace, not a private multi-tenant system.

## Personas

| Persona | Need | Primary journey |
|---|---|---|
| **Freelance developer / small agency** | Convert a vague enquiry into a defensible scope + quote basis | Paste request → clarify → approve → export brief → share with client |
| **Startup founder / product owner** | See undecided items (budget, platform, roles) before committing budget | Analyse → answer missing questions → What-If → readiness score |
| **Client (non-technical)** | Answer plain-language questions with tappable options; see exactly what they asked for | Receive questions → answer → sign off brief |
| **Tech lead / estimator** | Dependencies, risks, tech recommendations tied to evidence | Review confirmed scope → dependency graph → risk panel → proposal |
| **Evaluator / demo user** | Run the whole flow unaided, no login, no setup | Open app → sample/paste → brief in minutes |

## User journeys

### J1 — First brief (guest, happy path)
Paste request → watch agent progress (WebSocket, HTTP fallback, local-engine
fallback) → five buckets render with evidence → answer 3–5 questions →
approve confirmed items → download PDF brief. Success: brief exported with
zero invented requirements.

### J2 — Clarification round with the client
Analyst shares the unclear/missing questions; client answers via options or
free text; answers are written into the brief and ledger; linked requirements
move to approved (current behaviour — see MASTER_STATUS inconsistency #8).

### J3 — Scope-change check
Weeks later the client sends a new message. Scope Creep Radar compares it
against the approved/confirmed baseline and flags out-of-baseline and
previously-deferred additions before they are absorbed silently.

### J4 — What-if negotiation
Client asks "what if we add a mobile app?" What-If Simulator shows scope,
complexity, readiness, and new-dependency deltas to support a priced decision.

### J5 — Boardroom review (In-progress)
The audited brief is reviewed by seven stakeholder agents (client/product,
end user, UX, architecture, security/privacy, QA/delivery, business) plus a
supervisor synthesis. Boardroom output is advisory: it can raise questions
and risks, never silently change confirmed scope.

### J6 — Discovery session (In-progress)
Guided multi-turn discovery when the initial request is too thin: the
discovery engine asks sequenced questions and feeds answers back into the
RIE as new evidence.

## Feature catalogue — the six intelligence systems

BriefBuddy is organised as six cooperating intelligence systems. Each is
listed with its honest status.

### 1. Requirement Intelligence Engine (RIE) — Exists (core), extensions In-progress
Six-agent LangGraph pipeline producing the five requirement buckets with
verbatim evidence, clarification questions, and tech recommendations.
Deterministic fallback per agent; honest source labelling.
*In-progress extensions:* Quality Reviewer agent, contradiction detection,
suggested categories, LLMGateway provider abstraction.

### 2. Discovery Engine — In-progress
Guided, multi-turn requirement discovery for thin or ambiguous inputs:
sequenced questions, answer capture as evidence, re-analysis loop.
Today only single-pass clarification questions exist.

### 3. Virtual Boardroom (Boardroom Review Module, BRM) — In-progress
Seven stakeholder agents + supervisor reviewing the audited brief from
product, user, UX, architecture, security, QA/delivery, and business
viewpoints, producing challenges, risks, and a synthesis. Consumes RIE
output under the contract in [ARCHITECTURE.md](ARCHITECTURE.md); advisory
only. (The existing Debate Arena is a lightweight precursor, not the
boardroom.)

### 4. Change Intelligence — Partial (Exists: Scope Creep Radar, What-If)
Baseline comparison for new client messages, previously-deferred detection,
and what-if scope/complexity/readiness deltas. *In-progress:* fuller
baseline diffing, impact analysis across dependencies, change proposals
with approval workflow.

### 5. Quality & Traceability — Partial (Exists: Evidence Auditor, ledger, dependencies, risk)
Verbatim-evidence auditing, SHA-256 hash-chained decision ledger with
verification, dependency/provenance graph with orphan flags, Risk &
Readiness scoring. *In-progress:* end-to-end trace matrix
(requirement → evidence → decision → acceptance criterion), quality gates.

### 6. Proposal & Reports — Partial (Exists: 17-section brief, Markdown, PDF)
Structured brief assembly with honest `TBD` for unknowns; copy/Markdown/
ReportLab PDF export. *In-progress:* 24-section proposal, additional
reports PDF artefacts.

### Supporting capabilities
- **Persistence:** MongoDB when configured, in-memory + `localStorage`
  otherwise (Exists, Partial — see MASTER_STATUS Phase 3).
- **Realtime:** WebSocket agent progress with HTTP/local fallbacks (Exists).
- **Cache/coordination:** Redis analysis cache + progress pub/sub (Partial;
  live verification outstanding). ARQ background jobs: Blocked.
- **Identity:** guest mode (Exists); auth/RBAC (In-progress).

## Scope and exclusions

**In scope:** requirement discovery and structuring; clarification;
human approval workflow; decision support (debate, dependencies, risk,
what-if, scope-creep, Q&A); brief/proposal generation; decision record.

**Out of scope (explicitly):**
- Code generation or project implementation.
- Fixed-price estimation guarantees — complexity/readiness scores are
  indicative only and labelled as such.
- Legal contract generation or e-signature.
- Client CRM, invoicing, or payments processing.
- Treating assumed/unclear items as agreed scope without human approval.
- Sending real client data to an LLM before billing/privacy approval
  (synthetic data only until then — ADR-0006).

## Success metrics

Product metrics to instrument once analytics/observability exist (none are
collected today — do not report numbers until measured):

| Metric | Definition | Target direction |
|---|---|---|
| Time to first brief | Intake → exported brief | Minutes, unaided |
| Evidence precision | Confirmed items whose quote is verbatim / all confirmed | 100% by construction (auditor) |
| Clarification completion | Answered questions / generated questions | ↑ |
| Assumption conversion | Assumed items explicitly approved/rejected vs left pending | ↑ decided |
| Scope-creep catches | Flagged additions later confirmed as scope changes | ↑ (precision tracked) |
| Fallback rate | Analyses served by deterministic engine vs Gemini | Visible, labelled; not hidden |
| Brief acceptance | Briefs exported/shared after review | ↑ |
| Repeat projects | Users analysing a second request | ↑ |

Quality guardrails: zero invented evidence quotes surviving the auditor;
source label present on every analysis; unknowns rendered as `TBD`/open
questions, never filled with plausible fiction.
