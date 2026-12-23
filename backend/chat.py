"""AI chatbot — project-aware assistant (POST /api/chat).

The floating chat widget talks to this endpoint. When a project is
open the answer is grounded in that project's requirements, proposal,
boardroom verdict and risks, with evidence citations taken verbatim
from the stored findings (never invented). With no project open it
answers general BriefBuddy/product questions.

Intelligence path: Gemini through the centralised LLMGateway
(structured output, prompt-injection delimiters, token/cost metadata)
when ``GEMINI_API_KEY`` is configured; otherwise — or on any Gemini
failure — a deterministic evidence-retrieval / product-help answer.
Every response is labelled ``source_type: gemini|deterministic``.

Access: guest and logged-in callers both work. If the payload
references a stored project, ``access.guard_project`` enforces
ownership/membership (404 for invisible projects — BOLA-safe) and the
stored project is preferred over the client payload as the grounding
source. A stateless payload with no stored match is caller-supplied
data only; nothing of anyone else's is read.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import access, auth, intelligence, llm_gateway

router = APIRouter(prefix="/api", tags=["chat"])

MAX_HISTORY_TURNS = 12
MAX_MESSAGE_CHARS = 2000
MAX_TURN_CHARS = 1000

#: Views the chatbot may deep-link to (must match the frontend shell).
ALLOWED_VIEWS = {
    "dashboard", "projects", "analysis", "discovery", "proposal",
    "boardroom", "change", "quality", "ledger", "reports", "settings",
}


class ChatTurn(BaseModel):
    role: str = "user"  # "user" | "assistant" (anything else dropped)
    content: str = ""


class ChatRequest(BaseModel):
    """POST /api/chat body.

    ``message`` is the new user turn; ``history`` is the client-held
    conversation (bounded server-side to the last 12 turns).
    ``project`` (full payload) and/or ``project_id`` ground the answer
    in the open project when present.
    """

    message: str = ""
    history: list[ChatTurn] = Field(default_factory=list)
    project: Optional[dict[str, Any]] = None
    project_id: Optional[str] = None
    view: str = ""  # current app view, for context-aware suggestions


class _ChatReply(BaseModel):
    answer: str
    suggested_actions: list[dict[str, Any]] = Field(default_factory=list)


# ------------------------------------------------------------- context


def _truncate(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _requirements(project: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in project.get("requirements") or [] if isinstance(r, dict)]


def _counts(project: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for req in _requirements(project):
        kind = str(req.get("type") or "unknown")
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def _boardroom_summary(project: dict[str, Any]) -> dict[str, Any]:
    boardroom = project.get("boardroom")
    if not isinstance(boardroom, dict) or not boardroom:
        return {}
    verdict = boardroom.get("verdict")
    if isinstance(verdict, dict):
        verdict = verdict.get("verdict") or verdict.get("label") or verdict.get("text")
    unresolved = boardroom.get("unresolved") or []
    return {
        "verdict": _truncate(verdict, 200),
        "unresolved": [_truncate(u if isinstance(u, str) else
                                  (u.get("title") or u.get("text") or u), 200)
                       for u in unresolved[:8] if u],
        "agents": len(boardroom.get("agents") or []),
    }


def _proposal_summary(project: dict[str, Any]) -> dict[str, Any]:
    proposal = project.get("proposal")
    if not isinstance(proposal, dict) or not proposal:
        return {}
    sections = proposal.get("sections") or []
    titles = []
    for section in sections[:24]:
        if isinstance(section, dict):
            titles.append(_truncate(section.get("title") or section.get("key"), 80))
    approval = proposal.get("human_approval") or proposal.get("approval") or {}
    return {
        "section_count": len(sections),
        "section_titles": [t for t in titles if t],
        "approval_status": _truncate(
            approval.get("status") if isinstance(approval, dict) else approval, 80),
    }


def project_context(project: dict[str, Any]) -> dict[str, Any]:
    """Bounded, grounding-only view of a project for the chatbot."""
    requirements = _requirements(project)
    questions = [q for q in project.get("questions") or [] if isinstance(q, dict)]
    risk = project.get("risk") if isinstance(project.get("risk"), dict) else {}
    return {
        "title": _truncate(project.get("title"), 160),
        "summary": _truncate(project.get("summary"), 600),
        "counts": _counts(project),
        "requirements": [
            {
                "id": r.get("id"),
                "type": r.get("type"),
                "review_status": r.get("review_status") or r.get("reviewStatus"),
                "title": _truncate(r.get("title"), 200),
                "detail": _truncate(r.get("detail"), 300),
                "evidence": _truncate(r.get("evidence"), 300),
            }
            for r in requirements[:60]
        ],
        "open_questions": [
            _truncate(q.get("question"), 200)
            for q in questions if not q.get("answer")
        ][:12],
        "tech": [
            {"area": _truncate(t.get("area"), 60),
             "choice": _truncate(t.get("choice"), 120)}
            for t in (project.get("tech") or [])[:10] if isinstance(t, dict)
        ],
        "risk": {
            "readinessScore": risk.get("readinessScore"),
            "complexity": risk.get("complexity"),
            "risks": [
                {"area": _truncate(r.get("area"), 60),
                 "title": _truncate(r.get("title") or r.get("detail"), 200)}
                for r in (risk.get("risks") or [])[:6] if isinstance(r, dict)
            ],
        } if risk else {},
        "proposal": _proposal_summary(project),
        "boardroom": _boardroom_summary(project),
    }


def bounded_history(history: list[ChatTurn]) -> list[dict[str, str]]:
    """Last 12 well-formed turns, each truncated — client cannot flood."""
    turns = [
        {"role": t.role, "content": _truncate(t.content, MAX_TURN_CHARS)}
        for t in history
        if t.role in ("user", "assistant") and str(t.content or "").strip()
    ]
    return turns[-MAX_HISTORY_TURNS:]


# ------------------------------------------------- deterministic answer

_PRODUCT_HELP: list[tuple[tuple[str, ...], str, Optional[dict[str, str]]]] = [
    (("boardroom", "stakeholder", "virtual"),
     "The Virtual Boardroom runs seven stakeholder agents (Project Manager, "
     "Technical Architect, Business/Financial Analyst, Security & Privacy, "
     "QA, UX/End-User, Client Representative) plus a supervisor over your "
     "proposal. They review independently, challenge each other, then "
     "consolidate a verdict: Approved, Approved with conditions, Needs "
     "revision, or Not ready. The verdict is advisory — a human still "
     "approves. Open a project and head to the Boardroom tab to convene it.",
     {"label": "Open Boardroom", "view": "boardroom"}),
    (("discovery", "interview", "clarif", "question"),
     "Discovery turns gaps into a guided client interview: pick the project "
     "domain (e-commerce, booking, SaaS, mobile, portfolio, enterprise) and "
     "BriefBuddy asks prioritised, non-duplicated questions adapted to the "
     "client's literacy level. Answers keep their provenance and update the "
     "requirements.",
     {"label": "Open Discovery", "view": "discovery"}),
    (("proposal", "brief", "export", "pdf", "report"),
     "Once requirements are reviewed, BriefBuddy generates a 24-section "
     "proposal (plus the 17-section brief) from the actual project data — "
     "unknowns stay marked Pending/TBD rather than being invented. You can "
     "edit sections, regenerate one section at a time, and export "
     "ReportLab PDFs from Reports.",
     {"label": "Open Proposal", "view": "proposal"}),
    (("ledger", "hash", "tamper", "audit", "sha"),
     "Every analysis, answer, approval and export is appended to a SHA-256 "
     "hash-chained ledger: each entry contains the previous entry's hash, "
     "so retroactive edits are detectable. Use Verify chain in the Ledger "
     "tab to recompute it.",
     {"label": "Open Ledger", "view": "ledger"}),
    (("scope creep", "scope-creep", "radar", "drift", "change"),
     "Change Intelligence compares new client messages against the approved "
     "baseline (Scope Creep Radar), simulates scope changes with the "
     "What-If Simulator, and maps dependency impact — direct and indirect "
     "— before you agree to anything.",
     {"label": "Open Change", "view": "change"}),
    (("quality", "test case", "acceptance", "definition of done", "traceab"),
     "Quality Intelligence generates a Definition of Done, acceptance "
     "criteria and test cases per requirement, with a traceability matrix "
     "and coverage report showing which approved requirements are not yet "
     "covered. Generated items are advisory until a human reviews them.",
     {"label": "Open Quality", "view": "quality"}),
    (("gemini", "fallback", "deterministic", "ai model", "api key"),
     "Gemini is BriefBuddy's intelligence layer, routed through a central "
     "LLM gateway with structured outputs and evidence validation. When no "
     "GEMINI_API_KEY is configured (or Gemini fails), a deterministic "
     "engine completes the same workflow — and every output is labelled "
     "with which source produced it, so fallback is never passed off as AI.",
     {"label": "Check Settings", "view": "settings"}),
    (("guest", "sign in", "account", "login", "register"),
     "No account is needed: guest mode runs the full flow. Signing in adds "
     "project ownership, memberships/invitations and role-based access "
     "(owner/editor/viewer) across devices.",
     {"label": "Open Dashboard", "view": "dashboard"}),
    (("analys", "analyze", "start", "how do i", "how to", "upload", "paste"),
     "Paste a real client request (or upload a .txt/.md/.pdf/.docx) in "
     "Analysis and run it. Six LangGraph agents split it into confirmed, "
     "unclear, missing, assumed, out-of-scope, contradictory and suggested "
     "requirements — each evidence-backed item quotes the client's exact "
     "words. Then answer clarifications, approve what you agree with, and "
     "generate the proposal.",
     {"label": "Go to Analysis", "view": "analysis"}),
]


def _product_help(message: str) -> tuple[str, list[dict[str, str]]]:
    lowered = message.lower()
    for keywords, answer, action in _PRODUCT_HELP:
        if any(k in lowered for k in keywords):
            return answer, [action] if action else []
    return (
        "I'm the BriefBuddy assistant. I can explain how BriefBuddy works "
        "(analysis, discovery, proposal, Virtual Boardroom, change and "
        "quality intelligence, the SHA-256 ledger), and once a project is "
        "open I answer from that project's actual requirements, proposal, "
        "boardroom verdict and risks — with evidence citations. Try asking "
        "about the boardroom, or open a project and ask what's missing.",
        [{"label": "Go to Analysis", "view": "analysis"}],
    )


def _suggested_actions(project: Optional[dict[str, Any]],
                       message: str) -> list[dict[str, str]]:
    if not project:
        return _product_help(message)[1]
    counts = _counts(project)
    actions: list[dict[str, str]] = []
    if counts.get("missing") or counts.get("unclear"):
        actions.append({"label": "Show missing items", "view": "analysis"})
        actions.append({"label": "Start discovery", "view": "discovery"})
    if not _boardroom_summary(project):
        actions.append({"label": "Run boardroom", "view": "boardroom"})
    if not _proposal_summary(project):
        actions.append({"label": "Generate proposal", "view": "proposal"})
    actions.append({"label": "Check quality coverage", "view": "quality"})
    return actions[:3]


def deterministic_answer(
    project: Optional[dict[str, Any]], message: str
) -> dict[str, Any]:
    """Evidence-retrieval / product-help answer. Never invents quotes."""
    if not project:
        answer, actions = _product_help(message)
        return {"answer": answer, "citations": [], "suggested_actions": actions}

    lowered = message.lower()
    counts = _counts(project)
    boardroom = _boardroom_summary(project)
    proposal = _proposal_summary(project)
    risk = project.get("risk") if isinstance(project.get("risk"), dict) else {}

    if any(k in lowered for k in ("boardroom", "verdict", "stakeholder")):
        if boardroom.get("verdict"):
            answer = f"The Virtual Boardroom verdict for this project is: {boardroom['verdict']}."
            if boardroom.get("unresolved"):
                answer += (" Unresolved issues: "
                           + "; ".join(boardroom["unresolved"][:5]) + ".")
            answer += " The verdict is advisory — human approval is still required."
        else:
            answer = ("No Virtual Boardroom review has been run for this "
                      "project yet. Convene it from the Boardroom tab to get "
                      "seven stakeholder reviews and a consolidated verdict.")
        return {"answer": answer, "citations": [],
                "suggested_actions": _suggested_actions(project, message)}

    if any(k in lowered for k in ("risk", "readiness", "ready", "complex")):
        if risk:
            risks = risk.get("risks") or []
            lines = [f"Readiness score: {risk.get('readinessScore')}/100, "
                     f"complexity: {risk.get('complexity')} (indicative only)."]
            for item in risks[:5]:
                if isinstance(item, dict):
                    lines.append(f"• [{item.get('area')}] "
                                 f"{item.get('title') or item.get('detail') or ''}")
            answer = "\n".join(lines)
        else:
            answer = ("No risk assessment is stored for this project yet — "
                      "run the analysis to generate readiness and risk data.")
        return {"answer": answer, "citations": [],
                "suggested_actions": _suggested_actions(project, message)}

    if any(k in lowered for k in ("proposal", "brief")) and proposal:
        answer = (f"The proposal has {proposal['section_count']} sections"
                  + (f" ({', '.join(proposal['section_titles'][:6])}…)"
                     if proposal["section_titles"] else "")
                  + (f". Approval status: {proposal['approval_status']}."
                     if proposal.get("approval_status") else
                     ". It has not been human-approved yet."))
        return {"answer": answer, "citations": [],
                "suggested_actions": _suggested_actions(project, message)}

    if any(k in lowered for k in ("missing", "unclear", "open", "next",
                                   "summary", "status", "overview")):
        parts = [f"{kind}: {count}" for kind, count in sorted(counts.items())]
        answer = ("Current project status — " + (", ".join(parts) or "no requirements yet")
                  + ".")
        missing = [r for r in _requirements(project) if r.get("type") == "missing"][:5]
        if missing:
            answer += " Top missing items: " + "; ".join(
                _truncate(r.get("title"), 100) for r in missing) + "."
        open_qs = [q for q in project.get("questions") or []
                   if isinstance(q, dict) and not q.get("answer")]
        if open_qs:
            answer += (f" {len(open_qs)} clarification question(s) are still "
                       "unanswered — Discovery walks the client through them.")
        grounded = intelligence.answer_question(project, message)
        return {"answer": answer, "citations": grounded.get("citations", []),
                "suggested_actions": _suggested_actions(project, message)}

    grounded = intelligence.answer_question(project, message)
    return {
        "answer": grounded["answer"],
        "citations": grounded.get("citations", []),
        "suggested_actions": _suggested_actions(project, message),
    }


def _clean_actions(raw: Any, fallback: list[dict[str, str]]) -> list[dict[str, str]]:
    actions: list[dict[str, str]] = []
    if isinstance(raw, list):
        for item in raw[:3]:
            if not isinstance(item, dict):
                continue
            view = str(item.get("view") or "").strip().lower()
            label = _truncate(item.get("label"), 60)
            if view in ALLOWED_VIEWS and label:
                actions.append({"label": label, "view": view})
    return actions or fallback


# ------------------------------------------------------------------ route


@router.post("/chat")
async def chat(body: ChatRequest, request: Request) -> dict[str, Any]:
    """Project-aware chatbot turn (Gemini via LLMGateway + fallback)."""
    principal = access.principal_from_headers(request.headers)
    try:
        auth.check_rate_limit(
            "analyze",
            f"chat:{principal.get('user_id') or principal.get('guest_id') or 'anonymous'}",
        )
    except auth.AuthError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message)

    message = str(body.message or "").strip()[:MAX_MESSAGE_CHARS]
    if not message:
        raise HTTPException(status_code=400, detail="A message is required")

    # BOLA: a referenced stored project must be accessible (404 if not);
    # the stored record is the grounding source when it exists.
    _, stored, _role = access.guard_project(
        request.headers, body.project, body.project_id)
    project: Optional[dict[str, Any]] = stored or (
        body.project if isinstance(body.project, dict) and body.project else None)
    if body.project_id and stored is None and not project:
        raise HTTPException(status_code=404, detail="Project not found")

    history = bounded_history(body.history)
    fallback = deterministic_answer(project, message)

    context = {
        "current_view": body.view if body.view in ALLOWED_VIEWS else "",
        "history": history,
        "message": message,
        "project": project_context(project) if project else None,
    }
    try:
        obj, meta = await llm_gateway.gateway.generate_structured(
            "You are the BriefBuddy assistant, a helpful product guide and "
            "project analyst. Answer the user's latest message. When project "
            "data is provided, ground every project claim ONLY in that data: "
            "quote evidence verbatim when you cite it, mark unclear/missing/"
            "assumed/contradictory/suggested items as not yet agreed, and say "
            "plainly when the project data does not cover something — never "
            "invent requirements, verdicts, scores or quotes. When no project "
            "is provided, answer general BriefBuddy product questions "
            "(analysis, discovery, proposal, Virtual Boardroom, change/"
            "quality intelligence, ledger, exports, guest mode). AI output is "
            "advisory; humans approve. You may suggest up to 3 actions as "
            "{label, view} where view is one of: "
            + ", ".join(sorted(ALLOWED_VIEWS)) + ".",
            "Reply to the 'message' field, using 'history' for continuity "
            "and 'project' (when present) as the only project source.",
            _ChatReply,
            purpose="chat",
            untrusted_content=json.dumps(context)[:24000],
        )
        answer = obj.answer.strip()
        if answer:
            return {
                "answer": answer,
                "citations": fallback["citations"],
                "suggested_actions": _clean_actions(
                    obj.suggested_actions, fallback["suggested_actions"]),
                "source": f"Gemini chatbot ({meta.get('model')})",
                "source_type": "gemini",
                "model": meta.get("model"),
                "llm_metadata": meta,
                "history_turns_used": len(history),
                "project_grounded": bool(project),
            }
    except Exception as exc:  # gateway unavailable -> deterministic
        meta = getattr(exc, "metadata", None) or llm_gateway.deterministic_metadata("chat")
        return {
            **fallback,
            "source": "deterministic chatbot (evidence retrieval + product help)",
            "source_type": "deterministic",
            "model": None,
            "llm_metadata": meta,
            "history_turns_used": len(history),
            "project_grounded": bool(project),
        }
    return {
        **fallback,
        "source": "deterministic chatbot (evidence retrieval + product help)",
        "source_type": "deterministic",
        "model": None,
        "llm_metadata": llm_gateway.deterministic_metadata(
            "chat", "Gemini returned an empty answer"),
        "history_turns_used": len(history),
        "project_grounded": bool(project),
    }
