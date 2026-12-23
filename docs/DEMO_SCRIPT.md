# BriefBuddy — Demo Script

Canonical walkthrough using a synthetic e-commerce scenario. Safe to run
on any deployment (synthetic data only — ADR-0006). Works with or
without a Gemini key; call out the source label either way. Target:
5–7 minutes.

## Setup

- Open the app (guest mode, no login).
- Have the scenario text ready to paste. Optionally pre-open the
  exported-brief destination (email/doc) for the finale.

## The scenario (paste verbatim)

> Hi, we run a small clothing store and want a modern e-commerce website
> where customers can browse our catalogue, add items to a cart and pay
> online by UPI and cards. Customers should be able to create an account
> and track their orders. We need an admin dashboard to manage products,
> prices and orders. Please make it fast and simple to use, and we want
> to launch soon before the festive season. A mobile app can come later
> in phase 2. WhatsApp ordering is not needed for now.

## Walkthrough

### 1. Intake (30s)
Paste the request. Point out: this is exactly the kind of message that
causes scope disputes — "modern", "fast", "soon", no budget, no delivery
rules. Click analyse.

### 2. Agents at work (30s)
Narrate the six agents as progress streams: Supervisor scopes it,
Requirements extracts confirmed scope, Ambiguity flags vague words,
Missing Info finds undecided items, Tech Advisor recommends a stack,
Evidence Auditor verifies every quote. Note the source label
(Gemini vs built-in engine) — "the app always tells you which engine
ran; it never fakes AI output."

### 3. Five buckets (90s)
- **Confirmed:** catalogue browsing, cart, UPI/card payments, accounts,
  order tracking, admin dashboard — each with a verbatim evidence quote.
  Click one: "that's the client's exact sentence, verified
  character-for-character. Invented quotes are deleted, not shown."
- **Unclear:** "modern" (design style?), "fast" (how fast, which
  devices?), "simple" (for whom?), "soon" (exact deadline?).
- **Missing:** budget, delivery/shipping rules, returns, hosting/domain,
  who updates the catalogue, notifications, maintenance.
- **Assumed/Risky:** refunds/invoices/payment failures behind payments;
  stock and delivery rules behind ordering; password reset/roles behind
  accounts; admin permissions/audit behind the dashboard. "Implied, not
  agreed — BriefBuddy refuses to call these confirmed."
- **Out of Scope:** mobile app (phase 2) and WhatsApp ordering —
  recorded, so re-adding them later is visible scope change.

Exact counts vary by engine (Gemini vs fallback); narrate categories,
not fixed numbers.

### 4. Clarify + approve (60s)
Answer two questions with one tap each — e.g. deadline "Within 1 month"
and budget "₹25,000 – ₹1,00,000" (or type the client's exact words).
Show the answer landing in the brief and the linked item approving.
Approve a confirmed item; edit one inline to show human control;
optionally reject an assumed item.

### 5. Decision tools (90s)
- **Debate Arena:** proposer → challenge → rebuttal → verdict, dissent
  recorded.
- **Dependencies:** payments depend on order state; admin depends on
  roles; orphan flags if any.
- **Risk & Readiness:** score + top risks; read the caveat aloud —
  "indicative only, not a quote."
- **What-If:** toggle "Add Android + iOS mobile app" — scope/complexity
  jump, new dependencies (app-store review, push, API versioning).
  Toggle off.
- **Q&A:** ask "How will customers pay?" — grounded answer with
  evidence citation. Ask something absent, e.g. "What is the returns
  policy?" — honest "brief does not cover" / missing-item response.

### 6. Scope Creep Radar (45s)
Paste a follow-up client message:

> Also, can we add WhatsApp ordering and a loyalty points program before
> launch?

Show WhatsApp ordering flagged **previously-deferred** and loyalty
points **out-of-baseline** — "this is the moment scope creep usually
sneaks in free; here it's priced and approved first."

### 7. Brief + ledger finale (60s)
Open the **Brief** tab: 17 sections, `TBD` where decisions are still
open. Download the **PDF** (and/or copy Markdown). Open the **Ledger**
tab, click **Verify chain** — "every analysis, answer, and approval is
hash-chained; alter history and verification fails at that exact entry."
Close on the exported brief: vague message in, evidence-backed,
client-ready brief out — before a line of code.

## If something goes wrong live

- No AI key / AI failure → built-in engine label; same flow, say so.
- WebSocket blocked → HTTP fallback completes silently; progress may be
  instant rather than streamed.
- Backend unreachable → local engine in the browser still completes the
  workflow; PDF falls back to print dialog.
- Never improvise numbers: counts/scores come from the screen.

## Coming-soon mentions (only if asked)

Guided discovery, Virtual Boardroom stakeholder review, PDF/DOCX
ingestion, accounts/RBAC, 24-section proposal — in progress, not in
this demo. See [MASTER_STATUS.md](MASTER_STATUS.md).
