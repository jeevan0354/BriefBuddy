# ADR-0001 — Modular monolith over microservices

**Status:** Accepted · **Date:** 2026-12-23

## Context
BriefBuddy is one React SPA plus one FastAPI application with distinct
concerns: RIE agents, decision intelligence, ledger, PDF, storage, and
(in progress) auth, ingestion, boardroom, discovery, change
intelligence, traceability, reports. Splitting into services now would
add network contracts, deployment units, and operational load with no
independent scaling or ownership need.

## Decision
Build a **modular monolith**: a single deployable backend with internal
modules (`main`, `agents`, `gemini_client`, `fallback_engine`,
`intelligence`, `ledger`, `pdf`, `store`, `models`) and explicit
contracts between them (see [ARCHITECTURE.md](../ARCHITECTURE.md),
including the RIE↔BRM boundary). New systems land as new modules behind
those contracts. The frontend is one SPA; panels are components, not
separate apps.

## Consequences
- One deployment, one log stream, in-process calls, simple local dev.
- Module boundaries must be respected in code review; shared mutable
  state and cross-module reach-ins are defects.
- A module may be extracted later only with evidence (scaling,
  isolation, ownership) and a superseding ADR.
- Frontend duplication of backend engines (`src/lib/*`) is tolerated
  for offline/local mode but tracked as drift risk with parity tests
  planned.
