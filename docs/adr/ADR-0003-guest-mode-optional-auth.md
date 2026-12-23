# ADR-0003 — Guest mode first, optional accounts with RBAC

**Status:** Accepted · **Date:** 2026-12-23

## Context
Evaluators and first-time users must run the full workflow unaided —
no login wall. At the same time, real client briefs are sensitive:
server-stored projects today are readable/writable by anyone who can
reach the API (no auth, CORS `*`), which is unacceptable for private
multi-user use.

## Decision
**Guest mode remains the default**: full analyse → clarify → approve →
export flow with browser-local persistence and no account.
**Accounts are optional and additive** (in progress): JWT auth
(`JWT_SECRET`), per-project RBAC (`owner/editor/viewer`), object-level
authorisation on every project route (404 semantics for inaccessible
IDs), and caller-scoped listing. Guest projects are claimable into an
account only through an explicit user action.

## Consequences
- Demo/evaluation friction stays zero; privacy claims are made only for
  authenticated, authorised projects.
- Until auth/RBAC lands and BOLA tests pass, deployments are public
  guest workspaces — synthetic data only (ADR-0006), stated in README,
  USER_GUIDE, and SECURITY.
- Every new endpoint must declare its auth/role requirement in
  [API.md](../API.md) at design time; "none" requires justification.
- CORS moves to an allowlist (`CORS_ORIGINS`) before credentialed
  requests exist.
