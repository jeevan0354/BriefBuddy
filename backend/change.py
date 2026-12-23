"""Change Intelligence (Phase 6) — impact, compare, scope drift.

Impact analysis computes direct + indirect (transitive closure)
affected requirements over the dependency graph — that math is
deterministic and auditable. Gemini (via intelligence.llm_structured:
LLMGateway -> gemini_client) enriches the narrative/risks when a key
is configured, validated so it can only cite computed affected ids;
otherwise the deterministic narrative stands. Timeline/cost/risk
impacts are labelled estimates with stated assumptions; no currency
figure is invented when no budget/rate is known.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import access, intelligence as intel

router = APIRouter(prefix="/api", tags=["change"])

CHANGE_TYPES = ("add", "remove", "modify", "defer", "clarify")


class ChangeSpec(BaseModel):
    type: str = "modify"
    requirement_id: Optional[str] = None
    description: str = ""


class ImpactRequest(BaseModel):
    project: dict[str, Any] = Field(default_factory=dict)
    change: ChangeSpec = Field(default_factory=ChangeSpec)
    use_gemini: bool = True


class CompareRequest(BaseModel):
    before: dict[str, Any] = Field(default_factory=dict)
    after: dict[str, Any] = Field(default_factory=dict)


class DriftRequest(BaseModel):
    project: dict[str, Any] = Field(default_factory=dict)


class _GeminiImpact(BaseModel):
    summary: str
    risks: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    affected_requirement_ids: list[str] = Field(default_factory=list)


def _edges(project: dict[str, Any]) -> list[dict[str, Any]]:
    data = intel.normalize_project(project)
    deps = data.get("dependencies")
    if isinstance(deps, dict) and deps.get("edges"):
        return [e for e in deps["edges"] if isinstance(e, dict)]
    return intel.build_dependencies(intel.requirements_of(data))["edges"]


def _seed_ids(project: dict[str, Any], change: ChangeSpec) -> list[str]:
    reqs = intel.requirements_of(project)
    ids = {str(r["id"]) for r in reqs}
    if change.requirement_id:
        if str(change.requirement_id) not in ids:
            raise HTTPException(status_code=400, detail=(
                f"requirement_id '{change.requirement_id}' not in project"))
        return [str(change.requirement_id)]
    # No id: match the description against real requirements by tokens.
    wanted = intel.tokens(change.description)
    scored = sorted(
        ((len(wanted & intel.tokens(f"{r.get('title', '')} {r.get('detail', '')} "
                                    f"{r.get('evidence', '')}")), str(r["id"]))
         for r in reqs), reverse=True)
    return [rid for score, rid in scored if score >= 2][:3]


def impact_graph(project: dict[str, Any], seeds: list[str]) -> dict[str, Any]:
    """Transitive closure over dependency edges.

    Edge fromId --depends-on--> toId means changing toId affects
    fromId (reverse traversal). conflicts-with/derived-from propagate
    both ways. Returns {id: {depth, via, path}} for affected nodes.
    """
    reverse: dict[str, list[tuple[str, str]]] = {}
    for edge in _edges(project):
        frm, to, kind = str(edge.get("fromId")), str(edge.get("toId")), str(edge.get("kind"))
        if kind in ("conflicts-with", "derived-from"):
            reverse.setdefault(frm, []).append((to, kind))
            reverse.setdefault(to, []).append((frm, kind))
        else:  # depends-on and anything else: dependency change hits dependent
            reverse.setdefault(to, []).append((frm, kind))
    affected: dict[str, dict[str, Any]] = {}
    frontier = [(seed, [seed]) for seed in seeds]
    visited = set(seeds)
    depth = 0
    while frontier:
        depth += 1
        next_frontier: list[tuple[str, list[str]]] = []
        for node, path in frontier:
            for neighbour, kind in reverse.get(node, []):
                if neighbour in visited:
                    continue
                visited.add(neighbour)
                affected[neighbour] = {"depth": depth, "via": kind,
                                       "path": path + [neighbour]}
                next_frontier.append((neighbour, path + [neighbour]))
        frontier = next_frontier
    return affected


async def analyse_impact(project: dict[str, Any], change: ChangeSpec,
                         use_gemini: bool = True) -> dict[str, Any]:
    if change.type not in CHANGE_TYPES:
        raise HTTPException(status_code=400,
                            detail=f"change.type must be one of {CHANGE_TYPES}")
    data = intel.normalize_project(project)
    reqs = intel.requirements_of(data)
    by_id = {str(r["id"]): r for r in reqs}
    seeds = _seed_ids(data, change)
    affected_map = impact_graph(data, seeds)
    direct = [rid for rid, info in affected_map.items() if info["depth"] == 1]
    indirect = [rid for rid, info in affected_map.items() if info["depth"] > 1]

    def describe(rid: str) -> dict[str, Any]:
        req = by_id.get(rid, {})
        info = affected_map.get(rid, {"depth": 0, "via": "seed", "path": [rid]})
        return {"requirement_id": rid, "title": req.get("title", ""),
                "type": req.get("type", ""), "status": req.get("status", "pending"),
                "depth": info["depth"], "via": info["via"], "path": info["path"]}

    affected_ids = seeds + direct + indirect
    affected_tokens: set[str] = set()
    for rid in affected_ids:
        req = by_id.get(rid, {})
        affected_tokens |= intel.tokens(f"{req.get('title', '')} {req.get('detail', '')}")
    affected_features = [f for f in intel.features_of(data)
                         if intel.tokens(f) & affected_tokens]
    deliverables = [by_id[rid].get("title", "") for rid in affected_ids
                    if by_id.get(rid, {}).get("type") == "confirmed"]

    # Labelled estimates: relative effort units from affected counts.
    weights = {"confirmed": 3, "assumed": 2, "unclear": 2, "missing": 1,
               "out_of_scope": 1, "contradictory": 2, "suggested": 1}
    effort_units = sum(weights.get(by_id.get(rid, {}).get("type", ""), 1)
                       for rid in affected_ids)
    sign = -1 if change.type in ("remove", "defer") else 1
    baseline_scope = max(1, sum(1 for r in reqs if r.get("type") in ("confirmed", "assumed")))
    scope_delta_percent = round(sign * len(affected_ids) / baseline_scope * 100, 1)
    risk_level = "High" if len(indirect) >= 3 or effort_units >= 15 else \
        "Medium" if direct or effort_units >= 6 else "Low"
    estimates = {
        "label": "Estimate — indicative only, not a quote or delivery promise",
        "assumptions": [
            "Effort units weight confirmed=3, assumed/unclear=2, missing/out-of-scope=1 "
            "per affected requirement (seed + direct + indirect).",
            "Timeline range assumes 1 effort unit ≈ 0.5–1.5 developer-days; "
            "team size, rates and deadline are Pending/TBD unless stated.",
            "Cost is expressed as relative scope change only — no currency "
            "figure is invented without a stated budget/rate.",
        ],
        "effort_units": effort_units,
        "timeline_impact_days": {"min": round(effort_units * 0.5, 1),
                                 "max": round(effort_units * 1.5, 1)},
        "scope_delta_percent": scope_delta_percent,
        "cost_impact": {"level": risk_level,
                        "relative_scope_change_percent": scope_delta_percent,
                        "currency_amount": None,
                        "note": "Pending/TBD — needs stated budget/rate to price."},
        "risk_impact": {"level": risk_level,
                        "reason": f"{len(direct)} direct + {len(indirect)} indirect "
                                  "requirement(s) affected via dependency edges."},
    }

    # What-if cross-check when the change matches a known toggle.
    what_if_note = None
    desc = change.description.lower()
    matched = [o["key"] for o in intel.WHAT_IF_OPTIONS
               if any(word in desc for word in
                      ("payment", "mobile", "language", "chat", "notification",
                       "admin", "account") if word in o["label"].lower())]
    if matched:
        simulation = intel.what_if(reqs, intel.questions_of(data),
                                   intel.features_of(data), matched[:1])
        what_if_note = {"option": matched[0], "deltas": simulation["deltas"],
                        "caveat": simulation["caveat"]}

    narrative = {
        "summary": (f"{change.type.capitalize()} change"
                    + (f" on {', '.join(seeds)}" if seeds else " (new scope, no seed requirement)")
                    + f" affects {len(direct)} requirement(s) directly and "
                      f"{len(indirect)} indirectly through dependencies."),
        "risks": ([f"Indirect impact reaches {len(indirect)} requirement(s) — "
                   "regression/rework risk beyond the edited item."] if indirect else [])
                 + (["Seed is assumed/unclear — change it only after human approval."]
                    if any(by_id.get(s, {}).get("type") in ("assumed", "unclear")
                           for s in seeds) else []),
        "recommendations": ["Re-run clarification/boardroom review for affected items.",
                            "Record the change in the decision ledger before build."],
        "source": "deterministic",
    }
    llm_meta: dict[str, Any] = {"source": "deterministic"}
    if use_gemini:
        obj, llm_meta = await intel.llm_structured(
            intel.LLM_GROUNDING_RULES + " Analyse the impact of this change. "
            "You may cite ONLY these affected requirement ids: "
            + (", ".join(affected_ids) or "none") + ". Do not invent costs "
            "or dates; label estimates as estimates.",
            intel.project_context(data)
            + f"\n\nChange: type={change.type} requirement_id={change.requirement_id} "
              f"description={change.description}\nDirectly affected: {direct}\n"
              f"Indirectly affected: {indirect}",
            _GeminiImpact, purpose="change_impact")
        if obj is not None:
            cited = [rid for rid in obj.affected_requirement_ids if rid in affected_ids]
            if obj.affected_requirement_ids and not cited:
                llm_meta = {**llm_meta, "rejected": "cited only non-affected/fabricated ids"}
            else:
                narrative = {"summary": obj.summary, "risks": obj.risks,
                             "recommendations": obj.recommendations,
                             "source": "gemini",
                             "rejected_citations": len(obj.affected_requirement_ids) - len(cited)}

    return {
        "change": change.model_dump(), "seed_requirement_ids": seeds,
        "directly_affected": [describe(r) for r in direct],
        "indirectly_affected": [describe(r) for r in indirect],
        "affected_requirement_ids": affected_ids,
        "affected_features": affected_features,
        "affected_deliverables": deliverables,
        "estimates": estimates, "what_if": what_if_note,
        "narrative": narrative, "source": narrative["source"], "llm": llm_meta,
        "advisory": "Impact analysis is advisory; approving a scope change is a human decision.",
    }


@router.post("/change/impact")
async def change_impact(body: ImpactRequest, request: Request) -> dict[str, Any]:
    access.guard_project(request.headers, body.project)
    return {"impact": await analyse_impact(body.project, body.change, body.use_gemini)}


def _diff_items(before: list[dict[str, Any]], after: list[dict[str, Any]],
                key: str = "id") -> dict[str, Any]:
    b = {str(i.get(key)): i for i in before if isinstance(i, dict) and i.get(key)}
    a = {str(i.get(key)): i for i in after if isinstance(i, dict) and i.get(key)}
    changed = []
    for item_id in sorted(set(b) & set(a)):
        fields = {}
        for field in sorted(set(b[item_id]) | set(a[item_id])):
            if b[item_id].get(field) != a[item_id].get(field):
                fields[field] = {"before": b[item_id].get(field),
                                 "after": a[item_id].get(field)}
        if fields:
            changed.append({"id": item_id, "fields": fields})
    return {"added": [a[i] for i in sorted(set(a) - set(b))],
            "removed": [b[i] for i in sorted(set(b) - set(a))],
            "changed": changed}


def compare_versions(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    b, a = intel.normalize_project(before), intel.normalize_project(after)
    req_diff = _diff_items(intel.requirements_of(b), intel.requirements_of(a))
    question_diff = _diff_items(intel.questions_of(b), intel.questions_of(a))
    section_diff = _diff_items(
        [s for s in (b.get("proposal") or {}).get("sections") or [] if isinstance(s, dict)]
        or [s for s in b.get("sections") or [] if isinstance(s, dict)],
        [s for s in (a.get("proposal") or {}).get("sections") or [] if isinstance(s, dict)]
        or [s for s in a.get("sections") or [] if isinstance(s, dict)],
        key="key")
    counts_before = intel.counts_of(intel.requirements_of(b))
    counts_after = intel.counts_of(intel.requirements_of(a))
    return {
        "requirements": req_diff, "questions": question_diff,
        "proposal_sections": section_diff,
        "features": {"added": sorted(set(intel.features_of(a)) - set(intel.features_of(b))),
                     "removed": sorted(set(intel.features_of(b)) - set(intel.features_of(a)))},
        "counts": {"before": counts_before, "after": counts_after,
                   "delta": {k: counts_after[k] - counts_before[k] for k in counts_before}},
        "summary": (f"{len(req_diff['added'])} requirement(s) added, "
                    f"{len(req_diff['removed'])} removed, "
                    f"{len(req_diff['changed'])} changed."),
        "source": "deterministic",
    }


@router.post("/change/compare")
async def change_compare(body: CompareRequest, request: Request) -> dict[str, Any]:
    access.guard_payloads(request.headers, [body.before, body.after])
    return {"diff": compare_versions(body.before, body.after)}


def scope_drift(project: dict[str, Any]) -> dict[str, Any]:
    """Drift timeline from ledger + proposal versions + boardroom runs."""
    data = intel.normalize_project(project)
    reqs = intel.requirements_of(data)
    events: list[dict[str, Any]] = []
    for entry in data.get("ledger") or []:
        if isinstance(entry, dict):
            events.append({"ts": entry.get("ts", ""), "kind": "ledger",
                           "action": entry.get("action", ""),
                           "detail": entry.get("detail", "")})
    versions = [v for v in data.get("proposal_versions") or [] if isinstance(v, dict)]
    if not versions and isinstance(data.get("proposal"), dict):
        versions = [v for v in data["proposal"].get("history") or [] if isinstance(v, dict)]
    for version in versions:
        events.append({"ts": version.get("created_at", ""), "kind": "proposal_version",
                       "action": f"Proposal v{version.get('version')}",
                       "detail": version.get("note", ""),
                       "approval_status": version.get("approval_status", "Pending")})
    for session in data.get("boardroom_sessions") or []:
        if isinstance(session, dict):
            events.append({"ts": session.get("created_at", ""), "kind": "boardroom",
                           "action": f"Boardroom verdict: {session.get('verdict', '')}",
                           "detail": session.get("disclaimer", "")})
    events.sort(key=lambda e: str(e.get("ts") or ""))

    baseline = [r for r in reqs if r.get("type") == "confirmed"
                or r.get("status") == "approved"]
    deferred = intel.by_type(reqs, "out_of_scope")
    indicators = []
    if intel.by_type(reqs, "assumed"):
        indicators.append(f"{len(intel.by_type(reqs, 'assumed'))} assumed item(s) are "
                          "drift candidates until approved/rejected.")
    if deferred:
        indicators.append(f"{len(deferred)} deferred/out-of-scope item(s); re-adding "
                          "any is visible scope change, not a fix.")
    approved_after = [r for r in reqs if r.get("status") == "approved"]
    return {
        "timeline": events, "event_count": len(events),
        "baseline": {"confirmed_or_approved": len(baseline),
                     "requirement_ids": [str(r["id"]) for r in baseline]},
        "current_counts": intel.counts_of(reqs),
        "approved_count": len(approved_after),
        "drift_indicators": indicators,
        "note": ("Timeline is built only from recorded ledger entries, proposal "
                 "versions and boardroom sessions in the payload/store; "
                 + ("history is present." if events else
                    "no history recorded yet — single baseline point only.")),
        "source": "deterministic",
    }


@router.post("/change/drift")
async def change_drift_post(body: DriftRequest, request: Request) -> dict[str, Any]:
    access.guard_project(request.headers, body.project)
    return {"drift": scope_drift(body.project)}


@router.get("/change/drift")
async def change_drift_get(request: Request,
                           project_id: Optional[str] = None) -> dict[str, Any]:
    project: dict[str, Any] = {}
    if project_id:
        access.guard_project(request.headers, project_id=project_id)
        try:
            from . import store

            project = store.get_project(project_id) or {}
        except Exception:
            project = {}
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
    return {"drift": scope_drift(project)}
