"""Virtual Boardroom (Phase 5) — seven stakeholders + Supervisor.

A bounded LangGraph StateGraph in its own module:
  review (7 agents, independent) -> challenge/response (1 round)
  -> re-evaluation (revised assessments) -> supervisor consolidation.
No unbounded loops. Each stakeholder is Gemini-powered via
backend.intelligence.llm_structured (LLMGateway -> gemini_client)
when a key is configured, with a deterministic rule-based review
from the analysis data otherwise; every agent and the session are
labelled source="gemini"|"deterministic". Evidence refs are
validated — an agent citing only fabricated ids/quotes is rejected
and replaced by its deterministic review. Structured arguments only,
no chain-of-thought. The verdict is advisory; human approval is
never granted here.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from typing import Any, Optional, TypedDict

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from . import access, intelligence as intel

router = APIRouter(prefix="/api", tags=["boardroom"])

AGENTS: list[dict[str, str]] = [
    {"key": "project_manager", "name": "Project Manager",
     "focus": "scope clarity, timeline, budget, outstanding decisions"},
    {"key": "technical_architect", "name": "Technical Architect",
     "focus": "architecture, dependencies, technical feasibility, integrations"},
    {"key": "business_financial", "name": "Business/Financial Analyst",
     "focus": "business value, budget, cost assumptions, scope vs value"},
    {"key": "security_privacy", "name": "Security/Privacy",
     "focus": "authentication, data protection, payments, privacy obligations"},
    {"key": "qa", "name": "QA",
     "focus": "testability, acceptance criteria, measurable requirements"},
    {"key": "ux_end_user", "name": "UX/End-User",
     "focus": "target users, user flows, usability, unclear experience decisions"},
    {"key": "client_representative", "name": "Client Representative",
     "focus": "whether confirmed scope matches the client's stated request and answers"},
]
VERDICTS = ("Approved", "Approved with conditions", "Needs revision", "Not ready")
DISCLAIMER = ("Advisory only: the Virtual Boardroom reviews evidence and "
              "raises concerns; it does not grant human approval, promise "
              "dates, or quote costs. A human must approve before build.")
MAX_TIMELINE_EVENTS = 40

_sessions: dict[str, dict[str, Any]] = {}


class SessionRequest(BaseModel):
    project: dict[str, Any] = Field(default_factory=dict)
    use_gemini: bool = True


class _AgentReview(BaseModel):
    strengths: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    missing_decisions: list[str] = Field(default_factory=list)
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    score: int = 50


class _SupervisorOut(BaseModel):
    verdict: str
    summary: str
    conditions: list[str] = Field(default_factory=list)
    unresolved_issues: list[str] = Field(default_factory=list)


class BoardroomState(TypedDict, total=False):
    project: dict[str, Any]
    use_gemini: bool
    reviews: list[dict[str, Any]]
    challenges: list[dict[str, Any]]
    revised: list[dict[str, Any]]
    supervisor: dict[str, Any]
    timeline: list[dict[str, Any]]
    llm: list[dict[str, Any]]


def _signals(project: dict[str, Any]) -> dict[str, Any]:
    data = intel.normalize_project(project)
    reqs = intel.requirements_of(data)
    questions = intel.questions_of(data)
    blob = " ".join(f"{r.get('title', '')} {r.get('detail', '')}" for r in reqs).lower()
    return {
        "data": data, "reqs": reqs, "questions": questions,
        "counts": intel.counts_of(reqs),
        "confirmed": intel.by_type(reqs, "confirmed"),
        "unclear": intel.by_type(reqs, "unclear"),
        "missing": intel.by_type(reqs, "missing"),
        "assumed": intel.by_type(reqs, "assumed"),
        "contradictory": intel.by_type(reqs, "contradictory"),
        "suggested": intel.by_type(reqs, "suggested"),
        "unanswered": [q for q in questions if not str(q.get("answer") or "").strip()],
        "tech": intel.tech_of(data), "features": intel.features_of(data),
        "blob": blob,
        "has_deadline": bool(re.search(r"deadline|timeline", blob)) and
                        not any("deadline" in r.get("title", "").lower()
                                for r in intel.by_type(reqs, "missing")),
        "has_budget": not any("budget" in r.get("title", "").lower()
                              for r in intel.by_type(reqs, "missing")),
        "sensitive": bool(re.search(r"login|account|payment|upi|password|personal data", blob)),
    }


def _refs(reqs: list[dict[str, Any]], limit: int = 4) -> list[dict[str, Any]]:
    return [{"requirement_id": str(r["id"]), "quote": str(r.get("evidence") or "")}
            for r in reqs[:limit]]


def _clamp(score: float) -> int:
    return max(0, min(100, round(score)))


def deterministic_review(agent: dict[str, str], sig: dict[str, Any]) -> dict[str, Any]:
    """Rule-based stakeholder review from the analysis data only."""
    c, key = sig["counts"], agent["key"]
    strengths: list[str] = []
    concerns: list[str] = []
    missing_decisions: list[str] = []
    evidence: list[dict[str, Any]] = []
    score = 70.0

    if c["confirmed"]:
        strengths.append(f"{c['confirmed']} confirmed requirement(s) backed by client evidence.")
        evidence += _refs(sig["confirmed"], 3)
    else:
        concerns.append("No confirmed requirements — there is no evidence-backed baseline.")
        score -= 35

    if key == "project_manager":
        score -= c["unclear"] * 4 + c["missing"] * 2 + len(sig["unanswered"]) * 2
        if not sig["has_deadline"]:
            concerns.append("No confirmed deadline/milestones — no delivery date can be promised.")
            missing_decisions.append("Deadline and milestone dates (Pending/TBD).")
        if not sig["has_budget"]:
            missing_decisions.append("Budget (Pending/TBD).")
        if c["assumed"]:
            concerns.append(f"{c['assumed']} assumed item(s) could creep into scope unapproved.")
            evidence += _refs(sig["assumed"], 2)
        if c.get("contradictory"):
            concerns.append(f"{c['contradictory']} contradictory item(s) must be resolved before a baseline exists.")
            missing_decisions.append("Resolve contradictory requirements (Pending/TBD).")
            evidence += _refs(sig["contradictory"], 2)
            score -= c["contradictory"] * 5
    elif key == "technical_architect":
        if sig["tech"]:
            strengths.append("Technical recommendations recorded: "
                             + "; ".join(t.get("choice", "") for t in sig["tech"][:3]) + ".")
            score += 8
        else:
            concerns.append("No technical recommendations recorded yet.")
            score -= 12
        score -= c["assumed"] * 3 + c["unclear"] * 2
        if re.search(r"whatsapp|integration|third-party|api|maps", sig["blob"]):
            concerns.append("Third-party integrations depend on external approval, keys and costs.")
            missing_decisions.append("Integration accounts/keys and per-use cost ownership.")
    elif key == "business_financial":
        score -= c["missing"] * 2 + c["assumed"] * 3
        if not sig["has_budget"]:
            concerns.append("Budget is undecided — value vs cost cannot be judged; no figure is quoted.")
            missing_decisions.append("Budget and cost assumptions (Pending/TBD).")
            score -= 15
        if sig["features"]:
            strengths.append(f"Detected value scope: {', '.join(sig['features'][:4])}.")
    elif key == "security_privacy":
        if sig["sensitive"]:
            concerns.append("Accounts/payments/personal data are in scope; auth, "
                            "authorisation, webhook verification and retention rules "
                            "must be confirmed before build.")
            missing_decisions.append("Security/privacy requirements and data-retention policy.")
            score -= 14
            evidence += _refs([r for r in sig["confirmed"] if re.search(
                r"login|account|payment|upi", r.get("title", ""), re.I)], 2)
        else:
            strengths.append("No account/payment/personal-data scope detected in confirmed items.")
            score += 5
        score -= c["missing"]
    elif key == "qa":
        score -= c["unclear"] * 6 + c["missing"] * 2
        if c["unclear"]:
            concerns.append(f"{c['unclear']} unclear item(s) are unmeasurable — they cannot "
                            "become acceptance criteria or test cases yet.")
            evidence += _refs(sig["unclear"], 3)
        if c.get("contradictory"):
            concerns.append("Contradictory items cannot become test cases until one side is chosen.")
            evidence += _refs(sig["contradictory"], 2)
        if c["confirmed"]:
            strengths.append("Confirmed items can generate acceptance criteria and "
                             "traceable test cases (Quality system).")
    elif key == "ux_end_user":
        score -= c["unclear"] * 4 + len(sig["unanswered"]) * 2
        if not re.search(r"user|customer|visitor|guest", sig["blob"]):
            concerns.append("Target users are not identified — flows cannot be validated.")
            missing_decisions.append("Target users/personas (Pending/TBD).")
            score -= 12
        else:
            strengths.append("End users are referenced in the brief.")
    elif key == "client_representative":
        score -= len(sig["unanswered"]) * 4 + c["assumed"] * 3
        if sig["unanswered"]:
            concerns.append(f"{len(sig['unanswered'])} client question(s) unanswered — "
                            "the brief does not yet reflect client decisions.")
            missing_decisions += [str(q.get("question", "")) for q in sig["unanswered"][:3]]
        answered = len(sig["questions"]) - len(sig["unanswered"])
        if answered:
            strengths.append(f"{answered} clarification answer(s) recorded from the client.")
            score += min(10, answered * 2)

    seen: set[str] = set()
    unique_refs = []
    for ref in evidence:
        if ref["requirement_id"] not in seen:
            seen.add(ref["requirement_id"])
            unique_refs.append(ref)
    return {"agent_key": key, "agent": agent["name"], "focus": agent["focus"],
            "strengths": strengths or ["No strengths evidenced yet."],
            "concerns": concerns, "missing_decisions": missing_decisions,
            "evidence_refs": unique_refs, "score": _clamp(score),
            "source": "deterministic"}


async def _gemini_review(agent: dict[str, str], project: dict[str, Any],
                         fallback: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    obj, meta = await intel.llm_structured(
        intel.LLM_GROUNDING_RULES + f" You are the {agent['name']} stakeholder "
        f"in a Virtual Boardroom reviewing this project proposal. Focus: "
        f"{agent['focus']}. Give strengths, concerns, missing_decisions, "
        "evidence_refs (real requirement ids, verbatim quotes) and a score "
        "0-100 for readiness from your perspective. Do not approve the "
        "project; that is a human decision.",
        intel.project_context(project), _AgentReview,
        purpose=f"boardroom:{agent['key']}")
    if obj is None:
        return fallback, meta
    valid, rejected = intel.validate_evidence_refs(obj.evidence_refs, project)
    if obj.evidence_refs and not valid:
        return fallback, {**meta, "rejected": "fabricated evidence only"}
    return {**fallback, "strengths": obj.strengths or fallback["strengths"],
            "concerns": obj.concerns, "missing_decisions": obj.missing_decisions,
            "evidence_refs": valid, "score": _clamp(obj.score),
            "source": "gemini", "rejected_evidence_refs": len(rejected)}, meta


def _event(timeline: list[dict[str, Any]], phase: str, agent: str, event: str) -> None:
    if len(timeline) < MAX_TIMELINE_EVENTS:
        timeline.append({"seq": len(timeline) + 1, "phase": phase, "agent": agent,
                         "event": event, "ts": intel.now_iso()})


async def _review_node(state: BoardroomState) -> dict[str, Any]:
    project, sig = state["project"], _signals(state["project"])
    timeline: list[dict[str, Any]] = []
    _event(timeline, "opening", "Supervisor",
           "Boardroom opened: 7 stakeholders, 1 review round, 1 challenge "
           "round, 1 re-evaluation. Advisory only.")
    fallbacks = [deterministic_review(agent, sig) for agent in AGENTS]
    llm: list[dict[str, Any]] = []
    if state.get("use_gemini", True):
        results = await asyncio.gather(
            *[_gemini_review(agent, project, fb) for agent, fb in zip(AGENTS, fallbacks)])
        reviews = [r for r, _ in results]
        llm = [{"agent": agent["name"], **meta} for agent, (_, meta) in zip(AGENTS, results)]
    else:
        reviews = fallbacks
    for review in reviews:
        _event(timeline, "review", review["agent"],
               f"Independent review complete (score {review['score']}/100, "
               f"source: {review['source']}).")
    return {"reviews": reviews, "timeline": timeline, "llm": llm}


# Challenge pairings: (challenger, target, trigger on signals)
_CHALLENGE_RULES = [
    ("security_privacy", "technical_architect", "sensitive",
     "Your architecture must state how accounts/payments/personal data are protected before build."),
    ("qa", "project_manager", "unclear",
     "Unclear items are unmeasurable; scheduling them as scope invites rework."),
    ("business_financial", "project_manager", "no_budget",
     "Without a budget, scope and stack choices cannot be locked or priced."),
    ("client_representative", "project_manager", "unanswered",
     "Unanswered client questions mean the baseline does not yet reflect client decisions."),
    ("technical_architect", "business_financial", "assumed",
     "Assumed items carry hidden build cost; they need approval or removal, not silent inclusion."),
    ("ux_end_user", "client_representative", "unclear",
     "Unclear experience decisions will surface as user-facing rework if not answered."),
    ("project_manager", "technical_architect", "missing",
     "Missing decisions block credible estimates; which are on the critical path?"),
]


def _challenge_node(state: BoardroomState) -> dict[str, Any]:
    sig = _signals(state["project"])
    reviews = {r["agent_key"]: r for r in state["reviews"]}
    timeline = list(state.get("timeline") or [])
    triggers = {"sensitive": sig["sensitive"], "unclear": sig["counts"]["unclear"] > 0,
                "no_budget": not sig["has_budget"], "unanswered": bool(sig["unanswered"]),
                "assumed": sig["counts"]["assumed"] > 0, "missing": sig["counts"]["missing"] > 0}
    challenges: list[dict[str, Any]] = []
    for challenger_key, target_key, trigger, text in _CHALLENGE_RULES:
        if not triggers.get(trigger) or len(challenges) >= 7:
            continue
        challenger, target = reviews[challenger_key], reviews[target_key]
        evidence = challenger["evidence_refs"][:2]
        concern = challenger["concerns"][0] if challenger["concerns"] else text
        challenges.append({
            "from_agent": challenger["agent"], "to_agent": target["agent"],
            "challenge": text, "basis": concern, "evidence_refs": evidence,
            "response": (f"Accepted as an open decision: {concern} It stays "
                         "Pending/TBD until the client/human decides; it is not "
                         "assumed into the baseline."),
            "response_evidence_refs": target["evidence_refs"][:2],
            "source": "deterministic",
        })
        _event(timeline, "challenge", challenger["agent"],
               f"Challenged {target['agent']}; evidence-based response recorded.")
    if not challenges:
        _event(timeline, "challenge", "Supervisor",
               "No evidence-backed challenges raised this round.")
    return {"challenges": challenges, "timeline": timeline}


def _reevaluate_node(state: BoardroomState) -> dict[str, Any]:
    timeline = list(state.get("timeline") or [])
    challenged = {c["to_agent"] for c in state.get("challenges") or []}
    revised = []
    for review in state["reviews"]:
        delta = -3 if review["agent"] in challenged and review["concerns"] else 0
        revised.append({**review, "initial_score": review["score"],
                        "score": _clamp(review["score"] + delta),
                        "revision_note": ("Score revised after challenge round: open "
                                          "decisions acknowledged, not resolved."
                                          if delta else
                                          "Assessment unchanged after challenge round.")})
        _event(timeline, "re_evaluation", review["agent"],
               f"Revised assessment: {revised[-1]['score']}/100.")
    return {"revised": revised, "timeline": timeline}


def _deterministic_verdict(revised: list[dict[str, Any]], sig: dict[str, Any]) -> dict[str, Any]:
    avg = sum(r["score"] for r in revised) / max(1, len(revised))
    unresolved = sorted({d for r in revised for d in r["missing_decisions"]})
    blockers = sig["counts"]["confirmed"] == 0
    if blockers or avg < 55:
        verdict = "Not ready"
    elif avg < 70 or sig["counts"]["missing"] >= 6:
        verdict = "Needs revision"
    elif avg >= 85 and not sig["counts"]["unclear"] and not sig["counts"]["missing"] \
            and not sig["counts"].get("contradictory") and not sig["unanswered"]:
        verdict = "Approved"
    else:
        verdict = "Approved with conditions"
    conditions = unresolved[:6] if verdict == "Approved with conditions" else []
    return {"verdict": verdict, "average_score": round(avg, 1),
            "summary": (f"Supervisor consolidation of 7 stakeholder reviews "
                        f"(average {avg:.0f}/100): {sig['counts']['confirmed']} confirmed, "
                        f"{sig['counts']['unclear']} unclear, {sig['counts']['missing']} "
                        f"missing, {len(sig['unanswered'])} unanswered question(s)."),
            "conditions": conditions, "unresolved_issues": unresolved,
            "source": "deterministic"}


async def _supervisor_node(state: BoardroomState) -> dict[str, Any]:
    sig = _signals(state["project"])
    revised = state["revised"]
    supervisor = _deterministic_verdict(revised, sig)
    llm = list(state.get("llm") or [])
    if state.get("use_gemini", True):
        digest = "\n".join(
            f"{r['agent']} ({r['score']}/100, {r['source']}): concerns="
            f"{'; '.join(r['concerns'][:3]) or 'none'}; missing="
            f"{'; '.join(r['missing_decisions'][:3]) or 'none'}"
            for r in revised)
        obj, meta = await intel.llm_structured(
            intel.LLM_GROUNDING_RULES + " You are the Boardroom Supervisor. "
            "Consolidate the seven stakeholder reviews into a verdict, one of: "
            + ", ".join(VERDICTS) + ". 'Approved' is only allowed when nothing "
            "is unclear/missing/unanswered. List conditions and unresolved "
            "issues from the reviews only; invent nothing.",
            intel.project_context(state["project"]) + "\n\nStakeholder reviews:\n" + digest,
            _SupervisorOut, purpose="boardroom:supervisor")
        llm.append({"agent": "Supervisor", **meta})
        if obj is not None and obj.verdict in VERDICTS:
            # Guardrail: Gemini cannot approve over open evidence gaps.
            if obj.verdict == "Approved" and (sig["counts"]["unclear"]
                                              or sig["counts"]["missing"]
                                              or sig["counts"].get("contradictory")
                                              or sig["unanswered"]
                                              or not sig["counts"]["confirmed"]):
                obj.verdict = "Approved with conditions"
            supervisor = {**supervisor, "verdict": obj.verdict,
                          "summary": obj.summary or supervisor["summary"],
                          "conditions": obj.conditions or supervisor["conditions"],
                          "unresolved_issues": obj.unresolved_issues
                          or supervisor["unresolved_issues"],
                          "source": "gemini"}
    timeline = list(state.get("timeline") or [])
    _event(timeline, "verdict", "Supervisor",
           f"Verdict: {supervisor['verdict']} (advisory; human approval still required).")
    return {"supervisor": supervisor, "timeline": timeline, "llm": llm}


def build_boardroom_graph():
    graph = StateGraph(BoardroomState)
    graph.add_node("review", _review_node)
    graph.add_node("challenge", _challenge_node)
    graph.add_node("re_evaluate", _reevaluate_node)
    graph.add_node("supervisor", _supervisor_node)
    graph.set_entry_point("review")
    graph.add_edge("review", "challenge")
    graph.add_edge("challenge", "re_evaluate")
    graph.add_edge("re_evaluate", "supervisor")
    graph.add_edge("supervisor", END)
    return graph.compile()


_GRAPH = None


def _graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_boardroom_graph()
    return _GRAPH


def _session_from_state(project: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    supervisor = state.get("supervisor") or {}
    revised = state.get("revised") or []
    source = "gemini" if (supervisor.get("source") == "gemini"
                          or any(r.get("source") == "gemini" for r in revised)) \
        else "deterministic"
    return {
        "id": str(uuid.uuid4()),
        "project_id": str(intel.normalize_project(project).get("id") or "") or None,
        "created_at": intel.now_iso(),
        "agents": revised, "agent_count": len(revised),
        "supervisor": supervisor,
        "challenges": state.get("challenges") or [],
        "verdict": supervisor.get("verdict", "Not ready"),
        "conditions": supervisor.get("conditions") or [],
        "unresolved_issues": supervisor.get("unresolved_issues") or [],
        "average_score": supervisor.get("average_score"),
        "timeline": state.get("timeline") or [],
        "rounds": {"review": 1, "challenge_response": 1, "re_evaluation": 1},
        "source": source, "llm": state.get("llm") or [],
        "disclaimer": DISCLAIMER, "human_approval_status": "Pending",
    }


def _persist(project: dict[str, Any], session: dict[str, Any],
             principal: Optional[dict[str, Any]] = None,
             persist: bool = True) -> bool:
    principal = principal or {"kind": "guest", "guest_id": None}
    session["owner_id"] = (principal.get("user_id")
                           if principal.get("kind") == "user" else None)
    session["guest_id"] = (principal.get("guest_id")
                           if principal.get("kind") == "guest" else None)
    _sessions[session["id"]] = session
    if not session["project_id"] or not persist:
        return False
    try:
        from . import store

        stored = store.get_project(session["project_id"])
        if stored is None:
            stored = access.stamp_ownership(
                dict(intel.normalize_project(project)), principal)
        sessions = [s for s in stored.get("boardroom_sessions") or []
                    if isinstance(s, dict)]
        stored["boardroom_sessions"] = sessions + [session]
        stored["boardroom"] = session
        store.save_project(stored)
        return True
    except Exception:
        return False


async def run_boardroom(project: dict[str, Any], use_gemini: bool = True,
                        principal: Optional[dict[str, Any]] = None,
                        persist: bool = True) -> dict[str, Any]:
    state = await _graph().ainvoke({"project": project, "use_gemini": use_gemini})
    session = _session_from_state(project, state)
    session["persisted"] = _persist(project, session, principal, persist)
    return session


@router.post("/boardroom/sessions")
async def boardroom_create(body: SessionRequest, request: Request) -> dict[str, Any]:
    principal, _stored, role = access.guard_project(request.headers, body.project)
    return {"session": await run_boardroom(
        body.project, body.use_gemini, principal, access.can_persist(role))}


@router.get("/boardroom/sessions/{session_id}")
async def boardroom_get(session_id: str, request: Request,
                        project_id: Optional[str] = None) -> dict[str, Any]:
    principal = access.principal_from_headers(request.headers)
    if project_id:
        access.guard_project(request.headers, project_id=project_id)
    session = _sessions.get(session_id)
    if session is None and project_id:
        try:
            from . import store

            stored = store.get_project(project_id) or {}
            session = next((s for s in stored.get("boardroom_sessions") or []
                            if isinstance(s, dict) and s.get("id") == session_id), None)
        except Exception:
            session = None
    if session is None:
        raise HTTPException(status_code=404, detail="Boardroom session not found")
    # BOLA: a session owned by a user/guest is only visible to them;
    # sessions tied to a stored project follow that project's ACL.
    owner_id, guest_id = session.get("owner_id"), session.get("guest_id")
    if owner_id and principal.get("user_id") != owner_id:
        raise HTTPException(status_code=404, detail="Boardroom session not found")
    if guest_id and principal.get("guest_id") != guest_id:
        raise HTTPException(status_code=404, detail="Boardroom session not found")
    if session.get("project_id"):
        access.guard_project(request.headers,
                             project_id=str(session["project_id"]))
    return {"session": session}


@router.websocket("/ws/boardroom")
async def boardroom_ws(websocket: WebSocket) -> None:
    """Stream agent progress events, then the final session.

    Client sends {"project": {...}, "use_gemini": true}; server sends
    {"type": "progress", ...timeline event} per phase, then
    {"type": "final", "session": {...}}.
    """
    await websocket.accept()
    try:
        payload = await websocket.receive_json()
        if not isinstance(payload, dict):
            payload = {}
        project = payload.get("project") or {}
        use_gemini = bool(payload.get("use_gemini", True))
        headers = dict(websocket.headers)
        if payload.get("guest_id") and "x-guest-id" not in headers:
            headers["x-guest-id"] = str(payload["guest_id"])
        if payload.get("access_token") and "authorization" not in headers:
            headers["authorization"] = f"Bearer {payload['access_token']}"
        try:
            principal, _stored, role = access.guard_project(headers, project)
        except HTTPException as exc:
            await websocket.send_json(
                {"type": "error", "error": exc.detail, "code": exc.status_code})
            await websocket.close(code=4401 if exc.status_code == 401 else 4404)
            return
        state: dict[str, Any] = {}
        sent = 0
        async for update in _graph().astream(
                {"project": project, "use_gemini": use_gemini},
                stream_mode="updates"):
            for node, delta in update.items():
                state.update(delta)
                for event in (delta.get("timeline") or [])[sent:]:
                    await websocket.send_json({"type": "progress", "node": node, **event})
                sent = len(state.get("timeline") or [])
        session = _session_from_state(project, state)
        session["persisted"] = _persist(project, session, principal, access.can_persist(role))
        await websocket.send_json({"type": "final", "session": session})
    except WebSocketDisconnect:
        return
    except Exception as exc:  # never leak internals/secrets
        try:
            await websocket.send_json({"type": "error",
                                       "error": f"Boardroom failed: {exc.__class__.__name__}"})
        except Exception:
            pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
