# BriefBuddy — User Guide

BriefBuddy turns a vague client request into a structured project brief:
what's **confirmed**, what's **unclear**, what's **missing**, what's
**assumed/risky**, and what's **out of scope** — with the client's exact
words quoted as evidence. No login or setup is needed for the core
workflow.

> Features marked *(coming soon)* are in progress and may not appear in
> your deployment yet.

## 1. Start an analysis

- Paste the client's message into the intake box — a few sentences is
  enough (minimum ~20 characters; very long text is trimmed to 8,000
  characters). Chat exports and voice-note transcripts work well.
- Or upload a `.txt` / `.md` file. *(PDF/DOCX upload — coming soon.)*
- Click analyse. You'll see each agent work in turn: Supervisor →
  Requirements → Ambiguity → Missing Info → Tech Advisor → Evidence
  Auditor. If live progress can't connect, the analysis still completes
  automatically.

**Which engine ran?** Every result is labelled. "Gemini AI agents via
LangGraph" means the AI path ran; "built-in engine (Gemini fallback)"
means the deterministic engine produced the brief (no AI key configured,
or the AI call failed). Both produce the full workflow — the label tells
you which one you're looking at.

## 2. Read the five buckets

| Bucket | Meaning | What to do |
|---|---|---|
| ✅ Confirmed | Explicitly asked for; evidence quote shown verbatim | Approve, edit, or reject |
| ⚠️ Unclear | Vague wording ("modern", "fast", "soon") | Answer the clarification question |
| 🔍 Missing | Never mentioned (budget, deadline, platform…) | Get a decision from the client |
| 🟣 Assumed / Risky | Implied but unverified (refunds behind payments) | Confirm before treating as scope |
| ⚪ Out of Scope | Explicitly deferred/excluded ("later", "phase 2") | Leave out; re-adding is a scope change |

Evidence quotes are checked character-for-character against the original
message. If a quote couldn't be verified, it's removed rather than
shown — BriefBuddy never invents client wording.

## 3. Answer clarification questions

Unclear, missing, and assumed items come with questions. Tap an answer
option, or type the client's exact answer and save. Answers are written
into the brief and recorded in the decision ledger. Note: saving an
answer also marks the linked requirement approved — reject it afterwards
if that isn't right.

## 4. Approve, edit, reject

Every requirement can be approved, edited inline, or rejected. Rejected
items stay visible (dimmed) and are excluded from confirmed scope in the
brief. Filters let you view one bucket — or approved/rejected — at a
time. *(Richer review statuses — coming soon.)*

## 5. Use the decision tools

- **Debate Arena** — the agents' proposer → challenge → rebuttal →
  verdict transcript, with recorded dissent. Read the challenges before
  quoting.
- **Dependencies** — depends-on / conflicts-with / derived-from graph;
  orphan items (no evidence) are flagged for verification.
- **Risk & Readiness** — readiness score (0–100), complexity, and top
  risks. Indicative only — not a cost or timeline guarantee.
- **What-If Simulator** — toggle changes (add payments, mobile app,
  multi-language, AI chat, notifications, admin; drop admin/accounts)
  and see scope/complexity/readiness deltas plus new dependencies.
- **Scope Creep Radar** — paste a new client message; additions outside
  the approved baseline, and previously-deferred items coming back, are
  flagged.
- **Ask the brief (Q&A)** — ask questions about the project; answers are
  grounded in the requirements with evidence citations, and say so when
  the brief doesn't cover something.

*(Coming soon: guided discovery sessions, Virtual Boardroom stakeholder
review, contradiction checks, quality traceability.)*

## 6. Export the brief

Open the **Brief** tab for the 17-section project brief (overview →
goals → users → confirmed/unclear/missing/out-of-scope → roles → flows →
prioritised features → tech → architecture → dependencies → risks →
assumptions log → acceptance checklist → decision record). Unknowns are
marked `TBD` honestly — fill them by answering more questions.

- **Copy** — clipboard, ready to paste anywhere.
- **Markdown** — download a `.md` brief.
- **PDF** — download a formatted PDF brief.

*(Coming soon: 24-section proposal and reports PDF.)*

## 7. Saved projects & the ledger

Projects are saved in your browser automatically, and on the server when
the deployment has a database configured. Reopen them from the project
list on the home screen.

Every analysis, answer, and approval is appended to a **SHA-256
hash-chained ledger** (Ledger tab). **Verify chain** recomputes the
chain and reports exactly where it breaks if anything was altered. The
ledger proves the record's internal consistency; keep the exported
brief/PDF as your shared copy with the client.

## Privacy note

Guest mode has no accounts: anyone with access to the deployment can see
server-saved projects, so treat shared deployments as public workspaces
and use demo/synthetic requests there. *(Accounts with private projects
and roles — coming soon.)* Your browser copy stays in your browser's
local storage until you clear it.

## Troubleshooting

- **"Paste a fuller client request"** — the text was too short; add a
  couple of sentences.
- **Result says "built-in engine"** — the AI path isn't configured or
  failed; the brief is still complete, just rule-based.
- **PDF download fails** — the app offers the print dialog instead;
  check your connection and retry.
- **Project missing on another device** — browser-saved projects don't
  sync; server saving depends on deployment configuration.
