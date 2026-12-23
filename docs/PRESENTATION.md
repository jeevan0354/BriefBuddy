# BriefBuddy — Presentation

15-slide outline. Companion file: `BriefBuddy_Presentation.pptx` (repo root).

Honesty notes that apply throughout: live Gemini behaviour has not been
verified against the real API — Gemini paths are mock-tested, and the
deterministic fallback engine is always labelled as such in the product.
Nothing in this deck claims uniqueness or superiority over other tools.

---

## Slide 1 — Problem

- Client requests often arrive as a short, vague message: "modern website, online ordering, UPI payments, fast, launch soon."
- Words like *modern*, *fast*, and *soon* have no agreed meaning, and budget, deadline, and deliverables are frequently unstated.
- Implied needs (refunds behind payments, roles behind an admin dashboard) are easily mistaken for agreed scope.
- Explicit exclusions and deferrals ("mobile app in phase 2") get lost in scattered chat threads.
- The result: scope, price, and timeline are argued about after work has started, with no shared record of what was agreed.

**Speaker note:** Open with a realistic vague request and ask the audience what "fast" and "soon" mean. The point is not that clients write badly — it is that nobody structures the request before estimation and development begin.

## Slide 2 — Why it matters

- Undefined scope, deadlines, budgets, and deliverables contribute to scope creep, delays, and disputes.
- Clarification is cheapest before design or code exists; the same question costs more once work must be redone.
- A shared, written record of confirmed vs. undecided items gives both sides the same reference point.
- Surfacing assumptions early lets them be priced, approved, or rejected deliberately instead of absorbed silently.

**Speaker note:** Keep this grounded: we are not citing market statistics. The claim is a workflow one — deciding open questions early is cheaper than discovering them mid-build, and a written brief makes disagreements checkable.

## Slide 3 — Target users

- Freelance developers and small agencies turning a vague enquiry into a defensible scope and quote basis.
- Startup founders and product owners who need undecided items visible before committing budget.
- Non-technical clients answering plain-language questions and seeing exactly what they asked for.
- Tech leads and estimators who need dependencies, risks, and tech recommendations tied to evidence.
- Evaluators and demo users: guest mode runs the full workflow with no login or setup.

**Speaker note:** The primary user is the person who receives the request and must respond with scope and an estimate. The client is a secondary user who answers clarification questions; guest mode exists so anyone can try the flow unaided.

## Slide 4 — Solution

- BriefBuddy turns a raw client message into a structured, evidence-backed project brief before estimation, design, or code.
- Requirements are sorted into five buckets: Confirmed, Unclear, Missing, Assumed/Risky, and Out of Scope.
- Every confirmed item carries a verbatim evidence quote from the client's own words; everything else is labelled a question, assumption, or exclusion.
- A human approves, edits, or rejects every requirement — the system never upgrades assumed or unclear items on its own.
- The output is an exportable brief (copy, Markdown, or PDF) with unknowns marked TBD, never filled with plausible fiction.

**Speaker note:** The narrow promise: BriefBuddy does not invent requirements the client did not state. If a quote cannot be verified character-for-character against the request, it is blanked rather than shown.

## Slide 5 — Product workflow

- **Intake:** paste a client request (20–8,000 characters) or upload a `.txt`/`.md` file; no login required in guest mode.
- **Analyse:** agents classify the request into the five buckets, with live progress streamed to the browser.
- **Clarify:** unclear, missing, and assumed items become questions with one-tap options or a free-text answer.
- **Review and decide:** approve/edit/reject requirements; explore dependencies, risk and readiness, what-if changes, and scope-creep checks.
- **Export and record:** download the structured brief; every analysis, answer, and approval is appended to a tamper-evident ledger.

**Speaker note:** Walk the five steps left to right. Emphasise the human checkpoints: clarification answers and approvals are explicit human actions, and each one is recorded.

## Slide 6 — Six intelligence systems

- **1. Requirement Intelligence Engine (RIE):** multi-agent pipeline producing the five requirement buckets with verbatim evidence and clarification questions.
- **2. Discovery Engine:** guided, multi-turn questioning for thin or ambiguous inputs, feeding answers back as new evidence.
- **3. Virtual Boardroom:** seven stakeholder agents plus a supervisor review the audited brief; advisory only, never edits scope.
- **4. Change Intelligence:** Scope Creep Radar against the approved baseline, plus What-If scope/complexity/readiness deltas.
- **5. Quality & Traceability and 6. Proposal & Reports:** evidence auditing, SHA-256 decision ledger, dependency graph and risk scoring; structured brief export via copy, Markdown, and ReportLab PDF.

**Speaker note:** Present these as six cooperating systems with separate responsibilities, not one chatbot. All six systems are implemented and tested locally (64 backend tests); live Gemini/Mongo/Redis remain unverified and are labelled as such.

## Slide 7 — Requirement Intelligence Engine

- A LangGraph pipeline of six agents: Supervisor, Requirements, Ambiguity, Missing Info, Tech Advisor, and Evidence Auditor.
- Each specialist produces structured JSON for its slice; malformed or empty output falls back to a deterministic equivalent.
- The Evidence Auditor is pure local logic: it blanks invented quotes, dedupes, enforces caps, and relinks questions.
- Assumed/Risky and Out-of-Scope slices are always derived deterministically, so both engine paths produce all five buckets.
- Every analysis carries an honest source label naming which engine actually ran, per agent.

**Speaker note:** This is the core engine. The auditor is the anti-hallucination gate: a confirmed requirement without a verbatim quote does not survive it. Gemini-enriched paths are mock-tested; live Gemini behaviour is not yet verified.

## Slide 8 — Interactive Discovery

- Single-pass clarification already exists: unclear/missing/assumed items become questions with tappable options or free text.
- The Discovery Engine extends this to guided, multi-turn sessions when the initial request is too thin to analyse well.
- Each answer is captured as new client evidence and fed back into the RIE for re-analysis.
- Discovery may ask and record; it may not mark anything confirmed without verbatim client wording.
- The full question-and-answer trail is recorded in the decision ledger.

**Speaker note:** Be clear about the boundary: discovery gathers evidence, the RIE classifies it, and a human approves scope. Answers are treated as client words, not as system assumptions.

## Slide 9 — Virtual Boardroom

- Seven stakeholder agents review the audited brief: client/product, end user, UX, architecture, security/privacy, QA/delivery, and business.
- A separate Boardroom Supervisor deduplicates findings, surfaces conflicts and dissent, and ranks by severity.
- Findings must cite requirement IDs from the audited brief; the boardroom cannot introduce new "client said" claims.
- The boardroom is advisory only: it raises challenges, risks, and questions, and never creates, deletes, or approves requirements.
- A failed stakeholder seat is reported as absent; its view is never fabricated, and the brief remains complete without the boardroom.

**Speaker note:** Contrast with the RIE: the RIE asks "what did the client actually ask for?", the boardroom asks "what would stakeholders challenge in this brief?". Accepting a finding is a human action recorded in the ledger.

## Slide 10 — Technical architecture

- Modular monolith: one React single-page app and one FastAPI application, split into modules with explicit contracts — no microservices.
- The RIE and Virtual Boardroom are separate subsystems; the boardroom consumes only audited RIE output under a one-way contract.
- Every external integration is optional at runtime: without a Gemini key the deterministic engine runs; without MongoDB/Redis, in-memory and browser storage carry the workflow.
- Analysis progress streams over WebSockets, with HTTP and local-engine fallbacks so the workflow never hard-fails.
- A centralised LLM gateway is the intended single path for model calls, routing, budgets, and privacy policy enforcement.

**Speaker note:** The architecture choice is deliberate for this scale: one deployable unit, clear internal boundaries, and graceful degradation. Absence of an integration is visible in health status and source labelling, not hidden.

## Slide 11 — Technology stack

- **Frontend:** React, Vite, TypeScript, Tailwind CSS, shadcn/ui, and Lucide icons; dark bento-grid interface.
- **Backend:** Python, FastAPI, and Pydantic v2 for validated request/response contracts.
- **AI orchestration:** LangGraph agent pipelines with Google Gemini accessed through a centralised LLM gateway; deterministic fallback per agent.
- **Data and realtime:** MongoDB for projects, Redis for analysis caching and progress pub/sub, WebSockets for live agent progress.
- **Integrity and export:** SHA-256 hash-chained decision ledger and ReportLab-generated PDF briefs.

**Speaker note:** Name the stack as built and targeted in the project docs. Note the honest caveats: Gemini is mock-tested rather than live-verified, and optional services degrade to labelled fallbacks when not configured.

## Slide 12 — Responsible AI & security

- Human approval authority is preserved: no agent approves scope, and assumed/unclear items are never auto-upgraded to confirmed.
- Evidence discipline: verbatim quotes or blank; unknowns render as TBD or open questions, never invented detail.
- Honest labelling: every analysis states whether Gemini or the deterministic fallback produced it; fallback output is never dressed up as AI output.
- Privacy posture: synthetic/demo data only for the LLM until billing and privacy approval is explicitly granted; secrets live in environment variables, never in the browser or repo.
- Client text is treated as data, not instructions; structured JSON schemas constrain model output, and the SHA-256 ledger makes decision history tamper-evident.

**Speaker note:** Responsible AI here is mostly about restraint: labelling, evidence checks, human sign-off, and not sending real client data to an LLM without explicit approval. The ledger is tamper-evident, not tamper-proof — the chain is unsigned.

## Slide 13 — Working demonstration

- Open the app in guest mode — no login — and paste a synthetic e-commerce request (catalogue, cart, UPI/card payments, admin dashboard, "launch soon").
- Watch the six agents run with streamed progress, and point out the source label showing which engine produced the analysis.
- Show the five buckets: confirmed items with verbatim quotes, unclear words like "modern/fast/soon", missing budget and delivery rules, assumed refunds/roles, out-of-scope phase-2 items.
- Answer two clarification questions, approve a requirement, then run a what-if change and a scope-creep check with a follow-up message.
- Export the brief as PDF and verify the ledger chain to close: vague message in, evidence-backed brief out.

**Speaker note:** Use synthetic data only. If no Gemini key is configured, say so and demo the labelled deterministic engine — the flow is the same. Narrate categories rather than fixed counts, since exact counts vary by engine.

## Slide 14 — Impact & differentiation

- The intended impact is earlier, cheaper clarification: open questions surface before estimation and development, not during them.
- Evidence-backed buckets separate what the client said from what the system inferred, which makes the brief checkable by both sides.
- Assumptions and exclusions are first-class records, so scope changes later are visible decisions rather than silent absorption.
- The decision ledger gives a verifiable history of analyses, answers, and approvals when someone asks "who agreed to this?".
- Guest mode plus labelled deterministic fallback means the full workflow runs unaided, with or without AI services configured.

**Speaker note:** Differentiation is described in terms of design choices — evidence quotes, five explicit buckets, human approval, ledger, honest fallback labelling — without claiming uniqueness or superiority over other tools. No usage or outcome metrics have been collected yet, so none are reported.

## Slide 15 — Limitations & future roadmap

- Live Gemini behaviour is not yet verified; Gemini paths are mock-tested, and synthetic data only is used with the LLM until billing/privacy approval.
- Guest mode is available for unaided use; accounts with RBAC and per-user project ownership are implemented, but live deployment access control is not yet verified.
- PDF/DOCX ingestion, review statuses, contradiction detection, and the 24-section proposal are implemented; live Gemini, MongoDB/Redis/ARQ, TypeScript migration and visual QA remain outstanding.
- Scores such as risk, readiness, and complexity are indicative only and labelled as such — they are not price or timeline guarantees.
- Roadmap: verify live Gemini with an evaluation set, land accounts/RBAC and document ingestion, deepen discovery/boardroom/change/quality systems, and instrument product metrics before reporting any numbers.

**Speaker note:** Close honestly: what works end-to-end today, what remains unverified, and what would need to be true before stronger claims could be made. Invite questions on the evidence and labelling design.
