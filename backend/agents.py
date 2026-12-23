"""BriefBuddy multi-agent analysis as a real LangGraph StateGraph.

Six specialised agents run in sequence over a shared typed state::

    supervisor → requirements → ambiguity → missing_info
               → tech_advisor → evidence_auditor → END

Each specialist first tries a structured Gemini call for its slice of
the brief (see :mod:`backend.gemini_client`); on
:class:`~backend.gemini_client.GeminiUnavailable` — or any error, or a
malformed/empty Gemini slice — it uses the matching deterministic
slice from :mod:`backend.fallback_engine`. The Evidence Auditor then
verifies every evidence quote is a verbatim substring of the client's
request (invented quotes are blanked), dedupes, reassigns ids
(``c1…/u1…/m1…``), relinks questions (``q1…``), caps counts and
computes the final summary + source label.

Gemini is called through the centralised
:mod:`backend.llm_gateway` (retry/backoff/circuit breaker, injection
safeguards, structured validation, token/cost metadata), which in
turn resolves ``gemini_client.call_json`` at call time so tests can
monkeypatch ``backend.gemini_client.call_json``. Every agent slice is
labelled gemini|deterministic; contradictory/suggested slices are
deterministic rules (see fallback_engine).
"""

from __future__ import annotations

from typing import Any, AsyncIterator, Optional, TypedDict

from langgraph.graph import END, StateGraph

from . import fallback_engine, gemini_client, intelligence, llm_gateway

# --------------------------------------------------------------------- state


class AnalysisState(TypedDict, total=False):
    request: str
    title: str
    summary: str
    features: list[str]
    requirements: list[dict[str, Any]]
    questions: list[dict[str, Any]]
    tech: list[dict[str, Any]]
    counts: dict[str, int]
    debate: dict[str, Any]
    dependencies: dict[str, Any]
    risk: dict[str, Any]
    source: str
    source_type: str
    llm: dict[str, Any]
    model: Optional[str]
    agent_sources: dict[str, str]  # node name -> "gemini" | "fallback"
    llm_calls: list[dict[str, Any]]  # per-agent gateway metadata
    progress: list[str]


NODE_MESSAGES = {
    "supervisor": "Supervisor is scoping the request…",
    "requirements": "Requirements agent is extracting confirmed requirements…",
    "ambiguity": "Ambiguity agent is flagging unclear wording…",
    "missing_info": "Missing Info agent is finding undecided decisions…",
    "tech_advisor": "Tech Advisor is recommending a stack…",
    "evidence_auditor": "Evidence Auditor is verifying every quote…",
}

CAPS = {"confirmed": 12, "unclear": 12, "missing": 13, "assumed": 8, "out_of_scope": 8, "contradictory": 8, "suggested": 6}
MAX_QUESTIONS = 40
MAX_TECH = 10

_BASE_RULES = (
    "You are one specialised agent in BriefBuddy, a hierarchical "
    "multi-agent system that turns vague client project requests into "
    "structured project briefs. Never invent facts the client did not "
    "state. Every evidence quote must be copied EXACTLY, character for "
    "character, from the client request. Return ONLY JSON matching the "
    "requested schema — no markdown, no commentary."
)


def _user_prompt(request: str, task: str) -> str:
    return f"{task}\n\nCLIENT REQUEST:\n\"\"\"\n{request}\n\"\"\""


def _str(value: Any, max_len: int) -> str:
    return str(value if value is not None else "").strip()[:max_len]


def _mark(state: AnalysisState, node: str, used_gemini: bool) -> dict[str, str]:
    sources = dict(state.get("agent_sources") or {})
    sources[node] = "gemini" if used_gemini else "fallback"
    return sources


def _progress(state: AnalysisState, node: str) -> list[str]:
    return list(state.get("progress") or []) + [node]


def _llm_record(state: AnalysisState, meta: dict[str, Any]) -> list[dict[str, Any]]:
    return list(state.get("llm_calls") or []) + [meta]


async def _gemini(system: str, task: str, schema: dict[str, Any],
                  purpose: str, request: str):
    """One gateway call: task = instructions, request = untrusted data."""
    return await llm_gateway.gateway.generate_structured(
        system, task, schema=schema, purpose=purpose,
        untrusted_content=request, evidence_source_text=request,
    )


# ------------------------------------------------------------------- schemas

_REQ_ITEM = {
    "type": "OBJECT",
    "properties": {
        "id": {"type": "STRING"},
        "type": {"type": "STRING", "enum": ["confirmed", "unclear", "missing", "assumed", "out_of_scope", "contradictory", "suggested"]},
        "title": {"type": "STRING"},
        "detail": {"type": "STRING"},
        "evidence": {"type": "STRING"},
    },
    "required": ["id", "type", "title", "detail", "evidence"],
}

_QUESTION_ITEM = {
    "type": "OBJECT",
    "properties": {
        "id": {"type": "STRING"},
        "requirementId": {"type": "STRING"},
        "kind": {"type": "STRING", "enum": ["unclear", "missing", "assumed", "contradictory", "suggested"]},
        "question": {"type": "STRING"},
        "options": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["id", "requirementId", "kind", "question", "options"],
}

SUPERVISOR_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "features": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["title", "summary", "features"],
}

CONFIRMED_SCHEMA = {
    "type": "OBJECT",
    "properties": {"requirements": {"type": "ARRAY", "items": _REQ_ITEM}},
    "required": ["requirements"],
}

SLICE_WITH_QUESTIONS_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "requirements": {"type": "ARRAY", "items": _REQ_ITEM},
        "questions": {"type": "ARRAY", "items": _QUESTION_ITEM},
    },
    "required": ["requirements", "questions"],
}

TECH_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "tech": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "area": {"type": "STRING"},
                    "choice": {"type": "STRING"},
                    "reason": {"type": "STRING"},
                },
                "required": ["area", "choice", "reason"],
            },
        }
    },
    "required": ["tech"],
}


# ------------------------------------------------------------- slice cleanup


def _clean_requirements(raw: Any, kind: str) -> list[dict[str, Any]]:
    """Keep only well-formed requirements of ``kind`` from a Gemini slice."""
    cleaned: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        title = _str(item.get("title"), 140)
        if not title:
            continue
        cleaned.append(
            {
                # Temporary id: the Evidence Auditor reassigns final ids
                # and relinks questions through this mapping.
                "id": _str(item.get("id"), 40) or f"tmp-{kind}-{len(cleaned) + 1}",
                "type": kind,
                "status": "pending",
                "title": title,
                "detail": _str(item.get("detail"), 500) or title,
                "evidence": "" if kind == "missing" else _str(item.get("evidence"), 400),
            }
        )
    return cleaned


def _clean_questions(raw: Any, kind: str) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        question = _str(item.get("question"), 240)
        requirement_id = _str(item.get("requirementId"), 40)
        if not question or not requirement_id:
            continue
        options = [
            _str(option, 80)
            for option in (item.get("options") if isinstance(item.get("options"), list) else [])
        ]
        options = [option for option in options if option][:4]
        cleaned.append(
            {
                "id": _str(item.get("id"), 40) or f"tmp-q-{len(cleaned) + 1}",
                "requirementId": requirement_id,
                "kind": kind,
                "question": question,
                "options": options or ["Yes", "No", "Decide later"],
                "answer": "",
            }
        )
    return cleaned


def _clean_tech(raw: Any) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        area, choice = _str(item.get("area"), 60), _str(item.get("choice"), 120)
        if area and choice:
            cleaned.append(
                {"area": area, "choice": choice, "reason": _str(item.get("reason"), 240)}
            )
    return cleaned[:MAX_TECH]


# --------------------------------------------------------------------- nodes


async def supervisor_node(state: AnalysisState) -> dict[str, Any]:
    """Scope the request: title, provisional summary, feature labels."""
    request = state["request"]
    used_gemini = False
    meta = llm_gateway.deterministic_metadata("supervisor")
    try:
        raw, meta = await _gemini(
            _BASE_RULES
            + " You are the Supervisor agent: coordinate the analysis, name "
            "the project and detect its feature scope.",
            "Give this project a short title, a 1-2 sentence summary of "
            "what the client wants, and the list of detected features "
            "(e.g. 'Online payments', 'Bookings / appointments').",
            SUPERVISOR_SCHEMA, "supervisor", request,
        )
        title = _str(raw.get("title"), 80)
        features = [
            _str(feature, 60)
            for feature in (raw.get("features") if isinstance(raw.get("features"), list) else [])
        ]
        features = [feature for feature in features if feature][:12]
        if not title:
            raise ValueError("empty supervisor slice")
        result = {
            "title": title,
            "summary": _str(raw.get("summary"), 900),
            "features": features,
        }
        used_gemini = True
    except Exception:
        result = fallback_engine.supervisor_slice(request)
    if not used_gemini and meta.get("source") == "gemini":
        meta = llm_gateway.deterministic_metadata(
            "supervisor", "Gemini slice empty/invalid; deterministic fallback")
    return {
        **result,
        "agent_sources": _mark(state, "supervisor", used_gemini),
        "llm_calls": _llm_record(state, meta),
        "progress": _progress(state, "supervisor"),
    }


async def requirements_node(state: AnalysisState) -> dict[str, Any]:
    """Extract CONFIRMED requirements with verbatim evidence quotes."""
    request = state["request"]
    used_gemini = False
    meta = llm_gateway.deterministic_metadata("requirements")
    try:
        raw, meta = await _gemini(
            _BASE_RULES
            + " You are the Requirements agent: extract only CONFIRMED "
            "requirements — concrete things the client explicitly asked for.",
            "List the confirmed requirements (type 'confirmed', ids "
            "c1, c2, …). Each needs a short title, a one-sentence detail "
            "and an evidence quote copied exactly from the request.",
            CONFIRMED_SCHEMA, "requirements", request,
        )
        confirmed = _clean_requirements(raw.get("requirements"), "confirmed")
        if not confirmed:
            raise ValueError("empty confirmed slice")
        used_gemini = True
    except Exception:
        confirmed = fallback_engine.confirmed_slice(request)
    if not used_gemini and meta.get("source") == "gemini":
        meta = llm_gateway.deterministic_metadata(
            "requirements", "Gemini slice empty/invalid; deterministic fallback")
    return {
        "requirements": list(state.get("requirements") or []) + confirmed,
        "agent_sources": _mark(state, "requirements", used_gemini),
        "llm_calls": _llm_record(state, meta),
        "progress": _progress(state, "requirements"),
    }


async def _question_slice_node(
    state: AnalysisState,
    node: str,
    kind: str,
    role: str,
    task: str,
    fallback,
) -> dict[str, Any]:
    request = state["request"]
    used_gemini = False
    meta = llm_gateway.deterministic_metadata(node)
    try:
        raw, meta = await _gemini(
            _BASE_RULES + role, task, SLICE_WITH_QUESTIONS_SCHEMA, node, request,
        )
        requirements = _clean_requirements(raw.get("requirements"), kind)
        questions = _clean_questions(raw.get("questions"), kind)
        if not requirements:
            raise ValueError(f"empty {kind} slice")
        # Questions must reference requirements from this same slice.
        valid_ids = {req["id"] for req in requirements}
        questions = [q for q in questions if q["requirementId"] in valid_ids]
        used_gemini = True
    except Exception:
        slice_result = fallback(request)
        requirements, questions = slice_result["requirements"], slice_result["questions"]
    if not used_gemini and meta.get("source") == "gemini":
        meta = llm_gateway.deterministic_metadata(
            node, "Gemini slice empty/invalid; deterministic fallback")
    return {
        "requirements": list(state.get("requirements") or []) + requirements,
        "questions": list(state.get("questions") or []) + questions,
        "agent_sources": _mark(state, node, used_gemini),
        "llm_calls": _llm_record(state, meta),
        "progress": _progress(state, node),
    }


async def ambiguity_node(state: AnalysisState) -> dict[str, Any]:
    """Find UNCLEAR requirements: vague wording that needs a decision."""
    return await _question_slice_node(
        state,
        node="ambiguity",
        kind="unclear",
        role=(
            " You are the Ambiguity agent: find UNCLEAR requirements — vague "
            "wording (modern, fast, soon, simple, cheap, some, maybe, etc.) "
            "that needs a decision before development."
        ),
        task=(
            "List the unclear requirements (type 'unclear', ids u1, u2, …), "
            "each with a verbatim evidence quote, plus one clarification "
            "question per item with 3-4 short tappable answer options. "
            "Each question's requirementId must match its requirement's id."
        ),
        fallback=fallback_engine.unclear_slice,
    )


async def missing_info_node(state: AnalysisState) -> dict[str, Any]:
    """Find MISSING decisions the client never mentioned."""
    return await _question_slice_node(
        state,
        node="missing_info",
        kind="missing",
        role=(
            " You are the Missing Info agent: find MISSING decisions the "
            "client never mentioned (deadline, budget, platform, target "
            "users, accounts/login, payments, design/branding, integrations, "
            "content readiness, admin, notifications, hosting, maintenance). "
            "Only include ones relevant to this project. Missing items have "
            "empty evidence."
        ),
        task=(
            "List the missing decisions (type 'missing', ids m1, m2, …, "
            "evidence always empty), plus one clarification question per "
            "item with 3-4 short tappable answer options. Each question's "
            "requirementId must match its requirement's id."
        ),
        fallback=fallback_engine.missing_slice,
    )


async def tech_advisor_node(state: AnalysisState) -> dict[str, Any]:
    """Recommend a practical stack matched to the detected features."""
    request = state["request"]
    used_gemini = False
    meta = llm_gateway.deterministic_metadata("tech_advisor")
    try:
        raw, meta = await _gemini(
            _BASE_RULES
            + " You are the Tech Advisor agent: recommend a practical tech "
            "stack matched to the detected features. Prefer this stack where "
            "relevant: React + Vite + Tailwind CSS + shadcn/ui frontend, "
            "Python FastAPI backend, LangGraph + Google Gemini for AI "
            "agents, MongoDB database, Redis cache/pub-sub, WebSockets for "
            "real-time, ReportLab for PDF documents, Vercel hosting.",
            "Detected features: "
            + (", ".join(state.get("features") or []) or "none detected")
            + ". Recommend 4-8 technologies as {area, choice, reason}.",
            TECH_SCHEMA, "tech_advisor", request,
        )
        tech = _clean_tech(raw.get("tech"))
        if not tech:
            raise ValueError("empty tech slice")
        used_gemini = True
    except Exception:
        tech = fallback_engine.tech_slice(request, state.get("features"))
    if not used_gemini and meta.get("source") == "gemini":
        meta = llm_gateway.deterministic_metadata(
            "tech_advisor", "Gemini slice empty/invalid; deterministic fallback")
    return {
        "tech": tech,
        "agent_sources": _mark(state, "tech_advisor", used_gemini),
        "llm_calls": _llm_record(state, meta),
        "progress": _progress(state, "tech_advisor"),
    }


async def evidence_auditor_node(state: AnalysisState) -> dict[str, Any]:
    """Verify evidence, dedupe, reassign ids, relink, count, summarise.

    Pure local logic (no LLM): every confirmed/unclear evidence quote
    must be a verbatim substring of the request or it is blanked;
    missing items always have empty evidence.
    """
    request = state["request"]
    prefix = {"confirmed": "c", "unclear": "u", "missing": "m",
              "assumed": "a", "out_of_scope": "o",
              "contradictory": "x", "suggested": "s"}
    type_source_node = {"confirmed": "requirements", "unclear": "ambiguity",
                        "missing": "missing_info"}
    counters = {kind: 0 for kind in prefix}
    # Assumed/Risky + Out of Scope always run deterministically so both
    # the Gemini and fallback paths produce all five categories.
    input_requirements = list(state.get("requirements") or [])
    input_questions = list(state.get("questions") or [])
    if not any(r.get("type") == "assumed" for r in input_requirements):
        assumed = intelligence.assumed_slice(request)
        input_requirements += assumed["requirements"]
        input_questions += assumed["questions"]
    if not any(r.get("type") == "out_of_scope" for r in input_requirements):
        input_requirements += intelligence.out_of_scope_slice(request)
    # Contradictory (both sides stated) + Suggested (from missing/
    # assumed) always run deterministically and are labelled as such.
    if not any(r.get("type") == "contradictory" for r in input_requirements):
        contradictory = fallback_engine.contradictory_slice(request)
        input_requirements += contradictory["requirements"]
        input_questions += contradictory["questions"]
    if not any(r.get("type") == "suggested" for r in input_requirements):
        suggested = fallback_engine.suggested_slice(input_requirements)
        input_requirements += suggested["requirements"]
        input_questions += suggested["questions"]
    id_map: dict[str, str] = {}
    seen_titles: set[str] = set()
    requirements: list[dict[str, Any]] = []

    for item in input_requirements:
        kind = item.get("type")
        if kind not in counters or counters[kind] >= CAPS[kind]:
            continue
        title = _str(item.get("title"), 140)
        if not title:
            continue
        dedupe_key = f"{kind}:{title.lower()[:100]}"
        if dedupe_key in seen_titles:
            continue
        seen_titles.add(dedupe_key)
        counters[kind] += 1
        new_id = f"{prefix[kind]}{counters[kind]}"
        if item.get("id"):
            id_map[str(item["id"])] = new_id
        evidence = _str(item.get("evidence"), 400)
        if kind in ("missing", "suggested") or (evidence and evidence not in request):
            evidence = ""  # invented / ungrounded quote — blank it
        node_for_type = type_source_node.get(kind)
        req_source = (
            "gemini"
            if node_for_type
            and (state.get("agent_sources") or {}).get(node_for_type) == "gemini"
            else "deterministic"
        )
        requirement = fallback_engine.normalize_requirement(
            {
                "id": new_id,
                "type": kind,
                "status": "pending",
                "title": title,
                "detail": _str(item.get("detail"), 500) or title,
                "evidence": evidence,
            },
            source=req_source,
        )
        # Preserve contradiction/suggestion provenance fields verbatim.
        for extra in ("conflicts_with_evidence", "derived_from"):
            if item.get(extra):
                value = _str(item.get(extra), 400)
                if extra == "conflicts_with_evidence" and value not in request:
                    value = ""
                if value:
                    requirement[extra] = value
        requirements.append(requirement)

    by_id = {req["id"]: req for req in requirements}
    questions: list[dict[str, Any]] = []
    seen_questions: set[str] = set()
    for item in input_questions:
        if len(questions) >= MAX_QUESTIONS:
            break
        requirement_id = id_map.get(str(item.get("requirementId", "")), "")
        req = by_id.get(requirement_id)
        if not req or req["type"] == "confirmed":
            continue
        question = _str(item.get("question"), 240)
        if not question or question.lower() in seen_questions:
            continue
        seen_questions.add(question.lower())
        options = [
            _str(option, 80)
            for option in (item.get("options") if isinstance(item.get("options"), list) else [])
        ]
        options = [option for option in options if option][:4]
        questions.append(
            {
                "id": f"q{len(questions) + 1}",
                "requirementId": requirement_id,
                "kind": req["type"],
                "question": question,
                "options": options or ["Yes", "No", "Decide later"],
                "answer": _str(item.get("answer"), 500),
            }
        )

    features = state.get("features") or []
    counts = dict(counters)
    summary = (
        f"Client request analysed into {counts['confirmed']} confirmed, "
        f"{counts['unclear']} unclear, {counts['missing']} missing, "
        f"{counts['assumed']} assumed/risky, {counts['out_of_scope']} out-of-scope, "
        f"{counts['contradictory']} contradictory and {counts['suggested']} suggested items."
        + (f" Detected scope: {', '.join(features)}." if features else "")
        + " Answer the clarification questions and approve requirements to "
        "lock the brief before development."
    )

    tech = _clean_tech(state.get("tech")) or fallback_engine.tech_slice(request, features)
    debate = intelligence.build_debate(requirements, questions, tech, features)
    dependencies = intelligence.build_dependencies(requirements)
    risk = intelligence.risk_assessment(requirements, questions, features)
    # Gemini enrichment of debate + dependency edges when available;
    # deterministic versions above remain the guaranteed fallback.
    if any(src == "gemini" for src in (state.get("agent_sources") or {}).values()):
        try:
            debate, dependencies = await _gemini_debate_dependencies(
                requirements, questions, tech, features, debate, dependencies
            )
        except Exception:
            pass

    agent_sources = _mark(state, "evidence_auditor", False)
    gemini_nodes = [n for n, src in agent_sources.items() if src == "gemini"]
    any_gemini = bool(gemini_nodes)
    all_gemini = len(gemini_nodes) >= 5  # every LLM node used Gemini
    if any_gemini:
        model: Optional[str] = gemini_client.last_model_used()
        source = f"Gemini AI agents via LangGraph ({model})"
    else:
        model = None
        source = "built-in engine via LangGraph (Gemini fallback)"
    source_type = "gemini" if all_gemini else ("mixed" if any_gemini else "deterministic")
    llm_calls = list(state.get("llm_calls") or [])
    costs = [c["cost_usd"] for c in llm_calls if c.get("cost_usd") is not None]
    llm_summary = {
        "source": source_type,
        "provider": "llm_gateway" if any_gemini else None,
        "model": model,
        "agent_sources": {
            node: ("gemini" if src == "gemini" else "deterministic")
            for node, src in agent_sources.items()
        },
        "calls": llm_calls,
        "total_cost_usd": round(sum(costs), 8) if costs else None,
        "input_tokens": sum(c["input_tokens"] for c in llm_calls
                            if c.get("input_tokens") is not None) or None,
        "output_tokens": sum(c["output_tokens"] for c in llm_calls
                             if c.get("output_tokens") is not None) or None,
    }

    return {
        "title": state.get("title") or "Untitled project",
        "summary": summary,
        "features": features,
        "requirements": requirements,
        "questions": questions,
        "tech": tech,
        "counts": counts,
        "debate": debate,
        "dependencies": dependencies,
        "risk": risk,
        "source": source,
        "source_type": source_type,
        "model": model,
        "agent_sources": agent_sources,
        "llm_calls": llm_calls,
        "llm": llm_summary,
        "progress": _progress(state, "evidence_auditor"),
    }



DEBATE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "transcript": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "stage": {"type": "STRING",
                              "enum": ["proposer", "challenge", "rebuttal", "verdict"]},
                    "agent": {"type": "STRING"},
                    "message": {"type": "STRING"},
                },
                "required": ["stage", "agent", "message"],
            },
        },
        "edges": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "fromId": {"type": "STRING"},
                    "toId": {"type": "STRING"},
                    "kind": {"type": "STRING",
                             "enum": ["depends-on", "conflicts-with", "derived-from"]},
                    "reason": {"type": "STRING"},
                },
                "required": ["fromId", "toId", "kind", "reason"],
            },
        },
    },
    "required": ["transcript", "edges"],
}


async def _gemini_debate_dependencies(requirements, questions, tech, features,
                                      debate, dependencies):
    """Enrich debate transcript + dependency edges via Gemini (validated)."""
    import json as _json

    context = _json.dumps({
        "features": features,
        "requirements": [
            {k: r.get(k, "") for k in ("id", "type", "title", "evidence")}
            for r in requirements
        ],
        "tech": tech,
    })[:12000]
    raw, _debate_meta = await llm_gateway.gateway.generate_structured(
        _BASE_RULES
        + " You are the Evidence Auditor running the Agent Debate Arena: "
        "agents challenge each other's findings before the human sees them. "
        "Use ONLY the requirement ids given; invent no new requirements.",
        "From these analysis findings, produce (1) a debate transcript with "
        "stages proposer → challenge → rebuttal → verdict, naming the agent "
        "speaking (Supervisor, Requirements, Ambiguity, Missing Info, Tech "
        "Advisor, Evidence Auditor), grounded in the actual findings; and "
        "(2) dependency edges between requirement ids (depends-on / "
        "conflicts-with / derived-from) with a short reason each, from "
        "the findings provided as untrusted data.",
        schema=DEBATE_SCHEMA, purpose="debate", untrusted_content=context,
    )
    transcript = []
    for item in raw.get("transcript") or []:
        if not isinstance(item, dict):
            continue
        stage = _str(item.get("stage"), 20)
        message = _str(item.get("message"), 600)
        if stage in ("proposer", "challenge", "rebuttal", "verdict") and message:
            transcript.append({"stage": stage,
                               "agent": _str(item.get("agent"), 40) or "Agent",
                               "message": message, "requirementIds": []})
    valid_ids = {str(r["id"]) for r in requirements}
    edges = list(dependencies.get("edges") or [])
    seen = {(e["fromId"], e["toId"], e["kind"]) for e in edges}
    for item in raw.get("edges") or []:
        if not isinstance(item, dict):
            continue
        frm, to = _str(item.get("fromId"), 20), _str(item.get("toId"), 20)
        kind = _str(item.get("kind"), 20)
        if frm in valid_ids and to in valid_ids and frm != to \
                and kind in ("depends-on", "conflicts-with", "derived-from") \
                and (frm, to, kind) not in seen and len(edges) < 40:
            seen.add((frm, to, kind))
            edges.append({"fromId": frm, "toId": to, "kind": kind,
                          "reason": _str(item.get("reason"), 240)})
    if len(transcript) >= 4:
        debate = {**debate, "transcript": transcript,
                  "source": "Gemini debate arena (validated against findings)"}
    dependencies = {**dependencies, "edges": edges}
    return debate, dependencies


# --------------------------------------------------------------------- graph


def build_graph():
    """Compile the six-agent LangGraph StateGraph."""
    graph = StateGraph(AnalysisState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("requirements", requirements_node)
    graph.add_node("ambiguity", ambiguity_node)
    graph.add_node("missing_info", missing_info_node)
    graph.add_node("tech_advisor", tech_advisor_node)
    graph.add_node("evidence_auditor", evidence_auditor_node)
    graph.set_entry_point("supervisor")
    graph.add_edge("supervisor", "requirements")
    graph.add_edge("requirements", "ambiguity")
    graph.add_edge("ambiguity", "missing_info")
    graph.add_edge("missing_info", "tech_advisor")
    graph.add_edge("tech_advisor", "evidence_auditor")
    graph.add_edge("evidence_auditor", END)
    return graph.compile()


_GRAPH = None


def _graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def _initial_state(request: str) -> AnalysisState:
    return {
        "request": request,
        "title": "",
        "summary": "",
        "features": [],
        "requirements": [],
        "questions": [],
        "tech": [],
        "counts": {kind: 0 for kind in (*intelligence.CATEGORIES, "contradictory", "suggested")},
        "debate": {},
        "dependencies": {},
        "risk": {},
        "source": "",
        "model": None,
        "agent_sources": {},
        "llm_calls": [],
        "progress": [],
    }


def result_from_state(state: dict[str, Any]) -> dict[str, Any]:
    """Project a final graph state onto the analysis-result contract."""
    result: dict[str, Any] = {
        "title": state.get("title") or "Untitled project",
        "summary": state.get("summary") or "",
        "features": state.get("features") or [],
        "requirements": state.get("requirements") or [],
        "questions": state.get("questions") or [],
        "tech": state.get("tech") or [],
        "counts": state.get("counts")
        or {kind: 0 for kind in (*intelligence.CATEGORIES, "contradictory", "suggested")},
        "debate": state.get("debate") or {},
        "dependencies": state.get("dependencies") or {},
        "risk": state.get("risk") or {},
        "source": state.get("source") or "",
        "source_type": state.get("source_type") or "deterministic",
        "agent_sources": (state.get("llm") or {}).get("agent_sources") or {},
        "llm": state.get("llm") or {},
    }
    if state.get("model"):
        result["model"] = state["model"]
    return result


async def run_analysis(request: str) -> dict[str, Any]:
    """Run the full graph and return the analysis-result contract dict."""
    final_state = await _graph().ainvoke(_initial_state(request))
    return result_from_state(final_state)


async def stream_analysis(
    request: str,
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Yield ``(node_name, state_update)`` as each agent finishes."""
    async for update in _graph().astream(
        _initial_state(request), stream_mode="updates"
    ):
        for node_name, state_update in update.items():
            yield node_name, state_update or {}
