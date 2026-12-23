# ADR-0006 — Synthetic data only until Gemini billing/privacy approval

**Status:** Accepted (gate open) · **Date:** 2026-12-23

## Context
When `GEMINI_API_KEY` is configured, client request text, brief
findings, and Q&A context are sent to Google Gemini. Real client text
may contain commercially sensitive or personal data. Billing ownership,
provider data-retention/training terms, regional/privacy compliance,
and cost controls for a public deployment have not been approved or
recorded. The live Gemini path is also only mock-tested so far.

## Decision
**Until billing and privacy approval are explicitly recorded, only
synthetic/demo data may be sent to Gemini** — in demos, tests,
evaluation sets, screenshots, and any shared deployment. Real client
requests run on the deterministic fallback engine (no external call) or
not at all. Approval, when granted, must name: billing owner and budget
caps, provider terms reviewed (retention/training), data categories
allowed, and required controls (auth/RBAC, rate limiting, LLMGateway
budgets, PII-safe logging). This ADR is then superseded with the
approval record.

## Consequences
- Demos and evals use canonical synthetic scenarios
  ([DEMO_SCRIPT.md](../DEMO_SCRIPT.md)); fixtures stay synthetic.
- Marketing/README must not imply real client data is processed by AI
  today.
- The gate is listed as outstanding in MASTER_STATUS and DEPLOYMENT;
  closing it is an owner decision, not an engineering assumption.
- Deterministic fallback quality matters commercially, not just as a
  demo path (ADR-0002).
