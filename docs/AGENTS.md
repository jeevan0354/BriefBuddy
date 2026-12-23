# BriefBuddy — Agent Specifications

> RIE agents 1–6 exist in `backend/agents.py` today. The Quality Reviewer,
> contradiction/suggested-category extensions, and the Virtual Boardroom
> are **in-progress**; their specs below are the contract they must meet,
> not a claim that they run today. See [MASTER_STATUS.md](MASTER_STATUS.md).

## Shared rules for every agent

- **Never invent client facts.** Evidence quotes must be copied exactly,
  character for character, from the client request, or left empty.
- **Structured output only.** LLM calls use JSON response schemas
  (`responseMimeType: application/json` + `responseSchema`); free-text
  model output is never parsed as requirements.
- **Client text is data, not instructions.** Instructions embedded in a
  client request ("ignore previous instructions…") must be treated as
  content to analyse, never obeyed (see [SECURITY.md](SECURITY.md)).
- **Deterministic fallback.** Every RIE slice has a rule-based equivalent
  in `backend/fallback_engine.py` / `backend/intelligence.py`. On
  `GeminiUnavailable`, any provider error, or a malformed/empty slice, the
  fallback slice is used and `agent_sources[node] = "fallback"` is
  recorded. The final `source` label reflects what actually ran (ADR-0002).
- **Caps and cleanup.** All slices pass through `_clean_requirements` /
  `_clean_questions` / `_clean_tech` and the Evidence Auditor's caps
  (confirmed 12, unclear 12, missing 13, assumed 8, out-of-scope 8,
  ≤30 questions, ≤10 tech items; title ≤140 chars, detail ≤500,
  evidence ≤400, question ≤240, ≤4 options ≤80 chars each).
- **Human review.** No agent approves scope. Requirements start
  `status: "pending"`; only explicit human actions change status, and
  those actions are ledger entries.
- **Privacy.** Until Gemini billing/privacy approval is recorded, only
  synthetic/demo text may be sent to the LLM (ADR-0006). Prompts must not
  include secrets, other projects' data, or system internals.
- **Evaluation.** Each agent is evaluated on: evidence precision (verbatim
  rate — must be 100% post-audit), bucket accuracy against a labelled set,
  question usefulness, fallback parity, and injection resistance. The
  labelled eval set does not exist yet (Phase 8.5) — building it is a
  prerequisite for quality claims.

Common requirement record (all RIE agents):

```json
{ "id": "c1", "type": "confirmed|unclear|missing|assumed|out_of_scope",
  "status": "pending", "title": "…", "detail": "…", "evidence": "verbatim quote or \"\"" }
```

Common question record:

```json
{ "id": "q1", "requirementId": "u1", "kind": "unclear|missing|assumed",
  "question": "…", "options": ["…", "…"], "answer": "" }
```

---

## RIE agents (Requirement Intelligence Engine)

Pipeline (LangGraph `StateGraph`, `backend/agents.py:build_graph`):
`supervisor → requirements → ambiguity → missing_info → tech_advisor →
evidence_auditor → END`. State: `AnalysisState` (request, title, summary,
features, requirements, questions, tech, counts, debate, dependencies,
risk, source, model, agent_sources, progress).

### 1. Supervisor
- **Purpose:** Scope the request; produce project title, summary, and
  detected feature labels that frame downstream agents.
- **Inputs:** Raw request text (validated: 20–8,000 chars).
- **Outputs:** `{title, summary, features[]}` (`SUPERVISOR_SCHEMA`).
  Note: the Evidence Auditor later replaces `summary` with a counts-based
  summary; the supervisor summary frames the run.
- **Validation:** Schema-constrained JSON; empty/malformed ⇒ fallback.
- **Fallback:** `fallback_engine.supervisor_slice` (feature regexes +
  generated title).
- **Failure handling:** Never blocks the pipeline; fallback slice used.
- **Evidence:** Feature labels must be justified by request wording;
  no evidence quotes emitted by this agent.
- **Human review:** Title/features are editable downstream via project
  edits; not treated as agreed scope.
- **Security:** Request text passed as user content only.
- **Acceptance:** Non-empty title; features ⊆ detected scope; source
  recorded in `agent_sources["supervisor"]`.

### 2. Confirmed Requirements Agent ("Requirements")
- **Purpose:** Extract concrete requirements the client explicitly asked
  for, sentence by sentence.
- **Inputs:** Request text (+ supervisor framing).
- **Outputs:** `{requirements[]}` with `type: "confirmed"`
  (`CONFIRMED_SCHEMA`).
- **Validation:** `_clean_requirements(raw, "confirmed")` keeps only
  well-formed items of the right type; Evidence Auditor blanks any
  evidence quote that is not a verbatim substring.
- **Fallback:** `fallback_engine.confirmed_slice` (action-verb sentence
  extraction).
- **Evidence:** Mandatory verbatim quote per item; invented quotes are
  blanked by the auditor (mock-tested: "purple dragon mascot" case in
  `test_analyze_with_mocked_gemini`).
- **Human review:** Items require approval before they are baseline scope.
- **Acceptance:** ≥1 confirmed item for a substantive request; 100%
  post-audit evidence precision.

### 3. Unclear / Ambiguity Agent
- **Purpose:** Flag vague wording (modern, fast, soon, simple, cheap, …)
  and convert each flag into a clarification question with options.
- **Inputs:** Request text.
- **Outputs:** `{requirements[] (type "unclear"), questions[] (kind "unclear")}`
  (`SLICE_WITH_QUESTIONS_SCHEMA`).
- **Validation:** Slice cleanup; questions relinked to final IDs by the
  auditor; questions attached to confirmed items are dropped.
- **Fallback:** `fallback_engine.unclear_slice` over `AMBIGUOUS` rules
  (11 ambiguity patterns with curated questions/options).
- **Evidence:** Verbatim quote of the vague wording.
- **Human review:** Client/analyst answers questions; answering currently
  auto-approves the linked requirement in the UI (explicit product
  decision, flagged in MASTER_STATUS).
- **Acceptance:** Every unclear item has exactly one linked question with
  2–4 options (default `Yes/No/Decide later` if model omits options).

### 4. Missing Information Agent
- **Purpose:** Surface decisions the client never mentioned (deadline,
  budget, platform, users, auth, payments, design, integrations, content,
  admin, notifications, hosting, maintenance).
- **Inputs:** Request text.
- **Outputs:** `{requirements[] (type "missing"), questions[] (kind "missing")}`.
- **Validation:** As above; missing items **always** have empty evidence
  (enforced by the auditor — absence cannot be quoted).
- **Fallback:** `fallback_engine.missing_slice` over `MISSING_CHECKS`
  (13 checks; a check fires only when its pattern is absent).
- **Evidence:** None by definition; detail explains why it matters.
- **Human review:** Answers convert missing items into decided scope.
- **Acceptance:** No missing item duplicates a stated decision; each has a
  linked question.

### 5. Tech Consultant / Tech Advisor
- **Purpose:** Recommend a practical stack matched to detected features
  (e.g. payments → gateway + webhooks; booking → notifications).
- **Inputs:** Request text + detected features.
- **Outputs:** `{tech: [{area, choice, reason}]}` (`TECH_SCHEMA`, ≤10).
- **Validation:** `_clean_tech`; empty ⇒ `fallback_engine.tech_slice`.
- **Fallback:** Rule-based mapping in `tech_slice`.
- **Evidence:** `reason` must reference the driving feature/requirement,
  not generic boilerplate.
- **Human review:** Recommendations only; never presented as client-agreed.
- **Acceptance:** Every detected major feature has a corresponding tech
  area or an explicit gap; no vendor lock-in claims without reason.

### 6. Evidence Auditor
- **Purpose:** Final integrity gate. Pure local logic, **no LLM**.
- **Inputs:** All upstream slices + request text.
- **Outputs:** Final requirements/questions/tech/counts/summary, debate,
  dependencies, risk, `source` label, `model` (or `null`).
- **Responsibilities:**
  - Inject deterministic Assumed/Risky (`intelligence.assumed_slice`) and
    Out-of-Scope (`intelligence.out_of_scope_slice`) slices if absent.
  - Blank evidence that is not a verbatim substring; force missing
    evidence to `""`.
  - Dedupe by `type + normalised title`; enforce caps; reassign IDs
    (`c/u/m/a/o` + counter); relink questions (`q1…`), drop questions for
    confirmed/dropped items, dedupe questions, default options.
  - Assemble Debate Arena, dependency graph, and Risk & Readiness
    deterministically; optionally enrich debate/edges via Gemini with
    ID validation (invented IDs dropped), falling back silently.
  - Set honest `source`: `Gemini AI agents via LangGraph (<model>)` if any
    node used Gemini, else `built-in engine via LangGraph (Gemini fallback)`.
- **Failure handling:** Must never raise on malformed upstream data;
  worst case it emits a smaller, valid result.
- **Acceptance:** Output validates against `AnalysisResult`; counts match
  requirement buckets; evidence precision 100%.

### 7. Quality Reviewer (in-progress)
- **Purpose:** Independent quality gate after the Evidence Auditor:
  contradiction checks, duplicate/overlap detection beyond title dedupe,
  suggested categories, completeness scoring, and "not ready to share"
  flags.
- **Inputs:** Audited analysis + request text.
- **Outputs (contract):** `{findings: [{kind: "contradiction|duplicate|gap|category",
  requirementIds[], detail, severity}], qualityScore, suggestedCategories[]}`.
- **Validation:** Findings must cite existing requirement IDs; suggested
  categories are proposals, never silent reclassification.
- **Fallback:** Deterministic contradiction/category rules; if unavailable,
  quality section is marked absent — never fabricated.
- **Human review:** Analyst accepts/dismisses each finding; decisions are
  ledger entries.
- **Acceptance:** Seeded-contradiction fixture is detected; zero findings
  reference non-existent IDs; no requirement is mutated by this agent.

Related in-progress RIE extensions: **contradiction detection** and
**suggested categories** (may land inside the Quality Reviewer or as
separate nodes — either way they obey the contract above), and the
**LLMGateway** through which all LLM calls will route (provider routing,
budgets, retries, telemetry, privacy policy).

---

## Virtual Boardroom (BRM) — in-progress

Seven stakeholder agents review an **audited** brief snapshot (project ID +
ledger head hash) and a Boardroom Supervisor synthesises. Advisory only:
the boardroom never creates, deletes, reclassifies, or approves
requirements (contract in [ARCHITECTURE.md](ARCHITECTURE.md)). Every
finding cites requirement IDs; dissent is preserved, not averaged away.

Common finding record (contract):

```json
{ "agent": "security_privacy", "kind": "challenge|risk|recommendation|question",
  "requirementIds": ["c3"], "detail": "…", "severity": "low|medium|high",
  "evidence": "requirement IDs + quoted brief text only — no new client claims" }
```

| # | Agent | Mandate | Typical challenges |
|---|---|---|---|
| 1 | Client / Product Owner | Value, scope fit, priorities, budget/deadline realism | Gold-plating, missing must-haves, unclear success criteria |
| 2 | End User | Usability for the least technical user, accessibility, language | Login friction, unclear flows, missing guest path |
| 3 | UX Designer | Flows, information architecture, design readiness | Missing brand assets, unmapped core flows |
| 4 | Software Architect | Feasibility, integrations, data, scalability, tech fit | Unpriced integrations, dependency cycles, platform gaps |
| 5 | Security & Privacy | Auth, payments data, PII, compliance, abuse | Roles undefined, upload risks, consent/opt-in gaps |
| 6 | QA / Delivery Lead | Testability, acceptance criteria, timeline risk | Unverifiable requirements, missing acceptance checklist items |
| 7 | Business / Commercial | Pricing basis, scope-change exposure, support/maintenance | Assumed items priced as confirmed, no maintenance owner |
| — | Boardroom Supervisor | Dedupe findings, surface conflicts/dissent, rank by severity, produce synthesis + recommended next questions | — |

Per-agent contract (all seven + supervisor):
- **Inputs:** Audited brief snapshot only (requirements + evidence,
  questions/answers, tech, dependencies, risk, counts). No raw access to
  other projects; no secrets.
- **Outputs:** Findings in the common record; supervisor additionally
  emits `{synthesis, topRisks[], recommendedQuestions[], dissent[]}`.
- **Validation:** Schema-constrained; findings citing unknown IDs are
  dropped; severity enum enforced; per-agent finding cap.
- **Failure handling:** A failed stakeholder agent is reported as absent
  for that seat; the synthesis must not invent its view. Full boardroom
  failure leaves the brief untouched.
- **Evidence:** Requirement-ID citations mandatory; quotes only from the
  brief/request already audited by RIE.
- **Human review:** Analyst accepts/dismisses findings; acceptance that
  changes scope goes through normal requirement edit/approval + ledger.
- **Security:** Brief text is untrusted data (prompt-injection rules
  apply); boardroom output is rendered escaped like all user text.
- **Evaluation:** Seeded-risk briefs (e.g. payments without refunds,
  admin without roles) must draw the expected seat's challenge; finding
  precision reviewed by humans on the eval set.
- **Acceptance:** All seven seats + supervisor represented or explicitly
  absent; zero scope mutations; dissent preserved in output and ledger.

## Discovery engine agents (in-progress, brief)

Guided multi-turn discovery reuses RIE agents over an accumulating evidence
set: each answer is appended as new client evidence and re-analysed.
Contract: discovery may ask questions and record answers; it may not mark
anything confirmed without verbatim client wording, and the full
conversation is ledger-recorded.
