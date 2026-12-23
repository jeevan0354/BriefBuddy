"""Proposal generation (Phase 4) — 24-section, evidence-backed.

Sections are built deterministically from the real analysis data
(unknowns stay "Pending/TBD", never invented), then enriched by
Gemini via backend.intelligence.llm_structured (LLMGateway ->
gemini_client -> deterministic) when a key is configured. Each
section is labelled source="gemini"|"deterministic"; Gemini sections
citing only fabricated evidence are rejected in favour of the
deterministic text. Human approval starts "Pending" and is never
auto-granted — it changes only via an explicit human_approval payload
on PUT /api/proposal.

Version history travels in the proposal payload (stateless for
guests) and is persisted into the stored project when a project id
is present (backend.store).
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import access, intelligence as intel

router = APIRouter(prefix="/api", tags=["proposal"])

SECTION_TITLES: list[tuple[str, str]] = [
    ("executive_summary", "Executive Summary"),
    ("project_overview", "Project Overview"),
    ("objectives", "Objectives"),
    ("target_users", "Target Users"),
    ("confirmed_requirements", "Confirmed Requirements"),
    ("unclear_items", "Unclear Items"),
    ("missing_information", "Missing Information"),
    ("contradictions", "Contradictions"),
    ("technical_recommendations", "Technical Recommendations"),
    ("functional_scope", "Functional Scope"),
    ("non_functional_requirements", "Non-functional Requirements"),
    ("architecture", "Architecture"),
    ("dependencies", "Dependencies"),
    ("risks", "Risks"),
    ("security_privacy", "Security/Privacy"),
    ("client_responsibilities", "Client Responsibilities"),
    ("deliverables_checklist", "Deliverables Checklist"),
    ("timeline", "Timeline"),
    ("budget_cost_assumptions", "Budget/Cost Assumptions"),
    ("acceptance_criteria", "Acceptance Criteria"),
    ("definition_of_done", "Definition of Done"),
    ("outstanding_decisions", "Outstanding Decisions"),
    ("boardroom_results", "Boardroom Results"),
    ("human_approval_status", "Human Approval Status"),
]
SECTION_KEYS = [key for key, _ in SECTION_TITLES]
TBD = "Pending/TBD"


class GenerateRequest(BaseModel):
    project: dict[str, Any] = Field(default_factory=dict)
    use_gemini: bool = True


class RegenerateRequest(BaseModel):
    project: dict[str, Any] = Field(default_factory=dict)
    section: str
    proposal: Optional[dict[str, Any]] = None
    use_gemini: bool = True


class UpdateRequest(BaseModel):
    project_id: Optional[str] = None
    project: Optional[dict[str, Any]] = None
    sections: list[dict[str, Any]] = Field(default_factory=list)
    # Explicit human action only: {status, approved_by}. Never inferred.
    human_approval: Optional[dict[str, Any]] = None
    note: str = "Edited sections"


class _GeminiSection(BaseModel):
    key: str
    content: str
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)


class _GeminiProposal(BaseModel):
    sections: list[_GeminiSection]


def _req_lines(reqs: list[dict[str, Any]], answers: dict[str, str]) -> str:
    if not reqs:
        return "None recorded."
    lines = []
    for req in reqs:
        line = f"- [{req.get('id')}] {req.get('title', '')}"
        if req.get("status") not in (None, "", "pending"):
            line += f" ({req['status']})"
        if req.get("detail"):
            line += f" — {req['detail']}"
        if answers.get(str(req.get("id"))):
            line += f" Client answer: {answers[str(req['id'])]}"
        if req.get("evidence"):
            line += f'\n  Evidence: "{req["evidence"]}"'
        lines.append(line)
    return "\n".join(lines)


def _find_stated(project: dict[str, Any], pattern: str) -> str:
    """A stated deadline/budget/etc. from answers or evidence, else ''."""
    data = intel.normalize_project(project)
    for q in intel.questions_of(data):
        answer = str(q.get("answer") or "").strip()
        if answer and re.search(pattern, f"{q.get('question', '')} {answer}", re.I):
            return answer
    for req in intel.requirements_of(data):
        if req.get("type") == "confirmed" and re.search(
                pattern, f"{req.get('title', '')} {req.get('evidence', '')}", re.I):
            return str(req.get("evidence") or req.get("title") or "")
    return ""


def build_sections_deterministic(project: dict[str, Any]) -> list[dict[str, Any]]:
    """All 24 sections from real analysis data; unknowns are TBD."""
    data = intel.normalize_project(project)
    reqs = intel.requirements_of(data)
    questions = intel.questions_of(data)
    tech = intel.tech_of(data)
    features = intel.features_of(data)
    answers = {str(q.get("requirementId")): str(q.get("answer")).strip()
               for q in questions if str(q.get("answer") or "").strip()}
    confirmed = [r for r in intel.by_type(reqs, "confirmed") if r.get("status") != "rejected"]
    unclear, missing = intel.by_type(reqs, "unclear"), intel.by_type(reqs, "missing")
    assumed, out = intel.by_type(reqs, "assumed"), intel.by_type(reqs, "out_of_scope")
    contradictory = intel.by_type(reqs, "contradictory")
    suggested = intel.by_type(reqs, "suggested")
    counts = intel.counts_of(reqs)
    risk = data.get("risk") if isinstance(data.get("risk"), dict) else \
        intel.risk_assessment(reqs, questions, features)
    deps = data.get("dependencies") if isinstance(data.get("dependencies"), dict) \
        and data["dependencies"].get("edges") is not None else intel.build_dependencies(reqs)
    by_id = {str(r.get("id")): r for r in reqs}
    summary = str(data.get("summary") or "").strip()
    title = str(data.get("title") or "Untitled project")
    unanswered = [q for q in questions if not str(q.get("answer") or "").strip()]

    contradictions = [
        f"- [{r.get('id')}] {r.get('title', '')}"
        + (f' Evidence: "{r["evidence"]}"' if r.get("evidence") else "")
        + (f' Conflicting evidence: "{r["conflicts_with_evidence"]}"'
           if r.get("conflicts_with_evidence") else "")
        for r in contradictory]
    for edge in deps.get("edges") or []:
        if edge.get("kind") == "conflicts-with":
            contradictions.append(
                f"- [{edge.get('fromId')}] {by_id.get(str(edge.get('fromId')), {}).get('title', '')} "
                f"conflicts with [{edge.get('toId')}] "
                f"{by_id.get(str(edge.get('toId')), {}).get('title', '')}: {edge.get('reason', '')}")

    boardroom = data.get("boardroom") or (
        (data.get("boardroom_sessions") or [None])[-1]
        if isinstance(data.get("boardroom_sessions"), list) else None)
    if isinstance(boardroom, dict) and boardroom.get("verdict"):
        boardroom_text = (
            f"Virtual Boardroom verdict: {boardroom['verdict']} "
            f"(source: {boardroom.get('source', 'deterministic')}). "
            f"Unresolved issues: {len(boardroom.get('unresolved_issues') or [])}. "
            "Advisory only — it does not grant human approval.")
    else:
        boardroom_text = f"{TBD} — Virtual Boardroom review not run yet."

    deadline = _find_stated(data, r"deadline|timeline|launch|by when|delivery date")
    budget = _find_stated(data, r"budget|cost|price|₹|\brs\b|inr|usd|\$")
    users = _find_stated(data, r"target user|who (will|are)|audience|persona|customer")
    nfr = [r for r in confirmed if re.search(
        r"fast|performance|secure|security|scale|uptime|mobile|responsive|accessib",
        f"{r.get('title', '')} {r.get('detail', '')}", re.I)]

    content: dict[str, str] = {
        "executive_summary": (
            f"{summary or TBD + ' — summary pending analysis.'}\n"
            f"Evidence base: {counts['confirmed']} confirmed, {counts['unclear']} unclear, "
            f"{counts['missing']} missing, {counts['assumed']} assumed, "
            f"{counts['out_of_scope']} out of scope, "
            f"{counts.get('contradictory', 0)} contradictory, "
            f"{counts.get('suggested', 0)} suggested. Readiness score "
            f"{risk.get('readinessScore')}/100 ({risk.get('complexity')} complexity) — "
            "indicative only, not a delivery guarantee."),
        "project_overview": (
            f"{title}. {summary or TBD}\n"
            + (f'Detected scope: {", ".join(features)}.\n' if features else "")
            + (f'Original client request: "{data["request"]}"' if data.get("request")
               else f"Original request: {TBD}")),
        "objectives": ("\n".join(f"- Deliver: {f}" for f in features)
                       or f"{TBD} — objectives to confirm with the client."),
        "target_users": users or f"{TBD} — target users/personas not yet confirmed.",
        "confirmed_requirements": _req_lines(confirmed, answers),
        "unclear_items": _req_lines(unclear, answers),
        "missing_information": _req_lines(missing, answers),
        "contradictions": ("\n".join(contradictions) if contradictions
                           else "None detected in the current analysis."),
        "technical_recommendations": (
            "\n".join(f"- {t.get('area', '')}: {t.get('choice', '')} — {t.get('reason', '')}"
                      for t in tech) or f"{TBD} — no technical recommendations recorded yet."),
        "functional_scope": (
            "\n".join([f"- Must: [{r.get('id')}] {r.get('title', '')}" for r in confirmed]
                      + [f"- Assumed, needs approval: [{r.get('id')}] {r.get('title', '')}"
                         for r in assumed]
                      + [f"- Out of scope: [{r.get('id')}] {r.get('title', '')}" for r in out]
                      + [f"- Suggested by BriefBuddy (not client scope): [{r.get('id')}] {r.get('title', '')}" for r in suggested]
                      + [f"- Blocked (contradictory): [{r.get('id')}] {r.get('title', '')}" for r in contradictory])
            or f"{TBD} — no confirmed functional scope yet."),
        "non_functional_requirements": (
            _req_lines(nfr, answers) if nfr else
            f"{TBD} — performance, security, scalability and accessibility targets "
            "have not been specified or measured yet."),
        "architecture": (
            "BriefBuddy reference architecture: React + Vite + Tailwind frontend; "
            "Python FastAPI backend; LangGraph multi-agent workflow with Google "
            "Gemini intelligence and deterministic fallbacks; MongoDB project "
            "storage; Redis caching/coordination; WebSockets for live progress; "
            "SHA-256 hash-chained decision ledger; ReportLab PDF reports."
            + (f"\nProject-specific choices: {'; '.join(t.get('choice', '') for t in tech[:4])}"
               if tech else f"\nProject-specific architecture: {TBD}")),
        "dependencies": (
            "\n".join(
                f"- [{e.get('fromId')}] {by_id.get(str(e.get('fromId')), {}).get('title', '')} "
                f"—{e.get('kind')}→ [{e.get('toId')}] "
                f"{by_id.get(str(e.get('toId')), {}).get('title', '')}: {e.get('reason', '')}"
                for e in deps.get("edges") or [])
            or "No dependencies detected yet."),
        "risks": (
            f"Readiness {risk.get('readinessScore')}/100 · Complexity {risk.get('complexity')}.\n"
            + "\n".join(f"- [{r.get('area')} · {r.get('level')}] {r.get('detail')}"
                        for r in risk.get("risks") or [])
            + f"\n{risk.get('caveat', '')}"),
        "security_privacy": (
            "Secrets are environment-only (never in code or chat); synthetic/demo "
            "data only until the client supplies real data under agreed handling. "
            + ("Account/payment data is in scope, so authentication, authorisation, "
               "payment-webhook verification and data-retention rules must be "
               "confirmed before build."
               if re.search(r"login|account|payment|upi|password",
                            " ".join(r.get("title", "") for r in reqs), re.I)
               else f"Project-specific security/privacy requirements: {TBD}")),
        "client_responsibilities": (
            "- Answer the outstanding clarification questions.\n"
            "- Approve or reject assumed/risky items explicitly.\n"
            "- Provide content, branding assets and third-party account access "
            "when needed.\n- Give final human approval (never auto-granted)."
            + (f"\n- {len(unanswered)} question(s) currently unanswered." if unanswered else "")),
        "deliverables_checklist": (
            "\n".join([f"- [ ] [{r.get('id')}] {r.get('title', '')}" for r in confirmed]
                      + ["- [ ] This proposal approved by a human",
                         "- [ ] Acceptance criteria verified (see Quality)"])
            if confirmed else f"{TBD} — no confirmed deliverables yet."),
        "timeline": (f"Stated by client: {deadline}" if deadline else
                     f"{TBD} — no deadline or milestone dates have been stated; "
                     "none are promised here."),
        "budget_cost_assumptions": (
            f"Stated by client: {budget}" if budget else
            f"{TBD} — no budget has been stated. No cost figure is quoted or "
            "implied; third-party costs (hosting, messaging, payment fees) are "
            "unconfirmed assumptions until priced."),
        "acceptance_criteria": (
            "\n".join(f"- [{r.get('id')}] {r.get('title', '')} works as described "
                      "and is verified against its evidence/answer."
                      for r in confirmed)
            or f"{TBD} — acceptance criteria need confirmed requirements first."),
        "definition_of_done": (
            "- All confirmed requirements implemented and verified.\n"
            "- Outstanding decisions resolved or explicitly deferred.\n"
            "- Acceptance criteria pass; traceability coverage reviewed.\n"
            "- Human approval recorded (status below)."),
        "outstanding_decisions": (
            "\n".join([f"- [{q.get('id')}] {q.get('question', '')}" for q in unanswered]
                      + [f"- Approve/reject assumed: [{r.get('id')}] {r.get('title', '')}"
                         for r in assumed]
                      + [f"- Resolve contradiction: [{r.get('id')}] {r.get('title', '')}"
                         for r in contradictory]
                      + [f"- Adopt/reject suggested: [{r.get('id')}] {r.get('title', '')}"
                         for r in suggested])
            or "None — all recorded questions are answered."),
        "boardroom_results": boardroom_text,
        "human_approval_status": (
            "Pending — awaiting explicit human approval. AI/boardroom output is "
            "advisory and never grants approval."),
    }
    refs: dict[str, list[dict[str, Any]]] = {
        "confirmed_requirements": [{"requirement_id": str(r["id"]),
                                    "quote": str(r.get("evidence") or "")} for r in confirmed],
        "unclear_items": [{"requirement_id": str(r["id"]),
                           "quote": str(r.get("evidence") or "")} for r in unclear],
        "missing_information": [{"requirement_id": str(r["id"]), "quote": ""} for r in missing],
        "functional_scope": [{"requirement_id": str(r["id"]),
                              "quote": str(r.get("evidence") or "")} for r in confirmed],
    }
    return [{"number": i + 1, "key": key, "title": title_text,
             "content": content[key], "source": "deterministic",
             "evidence_refs": refs.get(key, [])}
            for i, (key, title_text) in enumerate(SECTION_TITLES)]


async def _gemini_sections(project: dict[str, Any], keys: list[str]) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Gemini-written sections for `keys`, evidence-validated.

    A section citing only fabricated evidence is rejected (caller
    keeps the deterministic text). Returns ({key: section}, llm_meta).
    """
    wanted = [t for k, t in SECTION_TITLES if k in keys]
    obj, meta = await intel.llm_structured(
        intel.LLM_GROUNDING_RULES + " Write proposal section(s) for this "
        "project. Return one entry per requested section key: "
        + ", ".join(keys) + " (" + "; ".join(wanted) + "). Ground every "
        "claim in the supplied data, cite evidence_refs with real "
        "requirement ids and verbatim quotes, and write 'Pending/TBD' "
        "for anything unknown — especially timeline and budget.",
        intel.project_context(project), _GeminiProposal, purpose="proposal")
    if obj is None:
        return {}, meta
    accepted: dict[str, dict[str, Any]] = {}
    for section in obj.sections:
        if section.key not in keys or not section.content.strip():
            continue
        valid, rejected = intel.validate_evidence_refs(section.evidence_refs, project)
        if section.evidence_refs and not valid:
            continue  # fabricated evidence only — reject the section
        accepted[section.key] = {"content": section.content.strip(),
                                 "source": "gemini", "evidence_refs": valid,
                                 "rejected_evidence_refs": len(rejected)}
    return accepted, meta


def _prior_versions(project: dict[str, Any]) -> list[dict[str, Any]]:
    data = intel.normalize_project(project)
    versions = data.get("proposal_versions")
    if isinstance(versions, list):
        return [v for v in versions if isinstance(v, dict)]
    proposal = data.get("proposal")
    if isinstance(proposal, dict) and isinstance(proposal.get("history"), list):
        return [v for v in proposal["history"] if isinstance(v, dict)]
    return []


def _persist(project: dict[str, Any], proposal: dict[str, Any],
             principal: Optional[dict[str, Any]] = None,
             persist: bool = True) -> bool:
    """Persist proposal+history into the stored project when possible.

    Callers guard access first (backend.access); viewers pass
    persist=False. A newly created record is stamped with the
    caller's ownership — payload-supplied ACLs are never trusted.
    """
    project_id = str(intel.normalize_project(project).get("id") or "")
    if not project_id or not persist:
        return False
    try:
        from . import store

        stored = store.get_project(project_id)
        if stored is None:
            stored = access.stamp_ownership(
                dict(intel.normalize_project(project)), principal)
        stored["proposal"] = proposal
        stored["proposal_versions"] = proposal["history"]
        store.save_project(stored)
        return True
    except Exception:
        return False


async def generate_proposal(project: dict[str, Any], use_gemini: bool = True,
                            principal: Optional[dict[str, Any]] = None,
                            persist: bool = True) -> dict[str, Any]:
    sections = build_sections_deterministic(project)
    llm_meta: dict[str, Any] = {"source": "deterministic"}
    if use_gemini:
        gemini, llm_meta = await _gemini_sections(project, SECTION_KEYS)
        # Human-approval section is never LLM-written.
        gemini.pop("human_approval_status", None)
        for section in sections:
            if section["key"] in gemini:
                section.update(gemini[section["key"]])
    history = _prior_versions(project)
    version = (max((int(v.get("version") or 0) for v in history), default=0) + 1)
    entry = {"version": version, "created_at": intel.now_iso(),
             "note": "Generated proposal", "sections": sections,
             "approval_status": "Pending"}
    history = history + [entry]
    proposal = {
        "id": str(uuid.uuid4()),
        "project_id": str(intel.normalize_project(project).get("id") or "") or None,
        "title": str(intel.normalize_project(project).get("title") or "Untitled project"),
        "version": version, "created_at": entry["created_at"],
        "sections": sections, "section_count": len(sections),
        "approval_status": "Pending", "approved_by": None,
        "history": history,
        "source": "gemini" if any(s["source"] == "gemini" for s in sections) else "deterministic",
        "llm": llm_meta,
        "advisory": "AI-generated proposal draft; human approval required and never auto-granted.",
    }
    proposal["persisted"] = _persist(project, proposal, principal, persist)
    return proposal


@router.post("/proposal/generate")
async def proposal_generate(body: GenerateRequest, request: Request) -> dict[str, Any]:
    principal, _stored, role = access.guard_project(request.headers, body.project)
    return {"proposal": await generate_proposal(
        body.project, body.use_gemini, principal, access.can_persist(role))}


@router.post("/proposal/section/regenerate")
async def proposal_regenerate_section(body: RegenerateRequest, request: Request) -> dict[str, Any]:
    access.guard_project(request.headers, body.project)
    if body.section not in SECTION_KEYS:
        raise HTTPException(status_code=400,
                            detail=f"Unknown section '{body.section}'. Valid: {SECTION_KEYS}")
    deterministic = {s["key"]: s for s in build_sections_deterministic(body.project)}
    section = deterministic[body.section]
    llm_meta: dict[str, Any] = {"source": "deterministic"}
    if body.use_gemini and body.section != "human_approval_status":
        gemini, llm_meta = await _gemini_sections(body.project, [body.section])
        if body.section in gemini:
            section = {**section, **gemini[body.section]}
    return {"section": section, "llm": llm_meta}


@router.put("/proposal")
async def proposal_update(body: UpdateRequest, request: Request) -> dict[str, Any]:
    """Edit sections (new version); approval only via explicit human action."""
    principal, _stored, _role = access.guard_project(
        request.headers, body.project, body.project_id, write=True)
    project: dict[str, Any] = dict(body.project or {})
    if body.project_id:
        try:
            from . import store

            stored = store.get_project(body.project_id)
            if stored:
                project = {**stored, **project}
        except Exception:
            pass
        project.setdefault("id", body.project_id)
    history = _prior_versions(project)
    base = {s["key"]: s for s in build_sections_deterministic(project)}
    if history:
        for s in history[-1].get("sections") or []:
            if isinstance(s, dict) and s.get("key") in base:
                base[s["key"]] = s
    for edit in body.sections:
        key = str(edit.get("key") or "")
        if key not in base:
            raise HTTPException(status_code=400, detail=f"Unknown section '{key}'")
        if key == "human_approval_status" and not body.human_approval:
            continue  # approval text is not free-editable into an approval
        base[key] = {**base[key], "content": str(edit.get("content") or ""),
                     "source": "human_edit"}
    approval_status, approved_by = "Pending", None
    if history:
        approval_status = str(history[-1].get("approval_status") or "Pending")
    if body.human_approval:
        status = str(body.human_approval.get("status") or "")
        who = str(body.human_approval.get("approved_by") or "").strip()
        if status not in ("Approved", "Approved with conditions", "Rejected", "Pending") or not who:
            raise HTTPException(status_code=400, detail=(
                "human_approval needs a valid status and approved_by (a named human)"))
        approval_status, approved_by = status, who
        base["human_approval_status"] = {
            **base["human_approval_status"], "source": "human_edit",
            "content": f"{status} — recorded by {who} at {intel.now_iso()}."}
    sections = [base[key] for key in SECTION_KEYS]
    version = (max((int(v.get("version") or 0) for v in history), default=0) + 1)
    entry = {"version": version, "created_at": intel.now_iso(), "note": body.note,
             "sections": sections, "approval_status": approval_status}
    proposal = {
        "id": str(uuid.uuid4()), "project_id": body.project_id,
        "title": str(project.get("title") or "Untitled project"),
        "version": version, "created_at": entry["created_at"],
        "sections": sections, "section_count": len(sections),
        "approval_status": approval_status, "approved_by": approved_by,
        "history": history + [entry], "source": "human_edit",
        "advisory": "Edited proposal; approval is a human action only.",
    }
    proposal["persisted"] = _persist(project, proposal, principal) if body.project_id else False
    return {"proposal": proposal}


@router.get("/proposal/{project_id}")
async def proposal_get(project_id: str, request: Request) -> dict[str, Any]:
    access.guard_project(request.headers, project_id=project_id)
    try:
        from . import store

        stored = store.get_project(project_id)
    except Exception:
        stored = None
    if not stored or not isinstance(stored.get("proposal"), dict):
        raise HTTPException(status_code=404, detail="No stored proposal for this project")
    return {"proposal": stored["proposal"]}
