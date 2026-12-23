"""Quality system (Phase 7) — DoD, acceptance criteria, test cases,
traceability matrix and coverage.

Criteria/test cases are generated deterministically from confirmed or
human-approved requirements, then enriched by Gemini (via
intelligence.llm_structured: LLMGateway -> gemini_client) when a key
is configured. Gemini items citing non-existent requirement ids are
rejected. Every generated item is advisory and marked
status="pending_review" — a human reviews before it becomes a real
test obligation. Coverage math is deterministic and auditable.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from . import access, intelligence as intel

router = APIRouter(prefix="/api", tags=["quality"])


class QualityRequest(BaseModel):
    project: dict[str, Any] = Field(default_factory=dict)
    use_gemini: bool = True


class _GeminiCriterion(BaseModel):
    requirement_id: str
    criterion: str


class _GeminiTestCase(BaseModel):
    requirement_id: str
    type: str = "functional"
    steps: list[str] = Field(default_factory=list)
    expected: str = ""


class _GeminiQuality(BaseModel):
    acceptance_criteria: list[_GeminiCriterion] = Field(default_factory=list)
    test_cases: list[_GeminiTestCase] = Field(default_factory=list)
    definition_of_done: list[str] = Field(default_factory=list)


def _eligible(reqs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Confirmed or human-approved requirements get criteria/tests."""
    return [r for r in reqs if r.get("status") != "rejected"
            and (r.get("type") == "confirmed" or r.get("status") == "approved")]


def _deterministic_items(eligible: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    criteria, tests = [], []
    for req in eligible:
        rid, title = str(req["id"]), str(req.get("title", ""))
        criteria.append({
            "id": f"AC-{rid}", "requirement_id": rid,
            "criterion": (f"Given the agreed brief, when '{title}' is exercised, "
                          "then it behaves as described"
                          + (f' (evidence: "{req["evidence"]}")' if req.get("evidence") else "")
                          + " and a human reviewer can verify it."),
            "source": "deterministic", "status": "pending_review", "advisory": True,
        })
        tests.append({
            "id": f"TC-{rid}-1", "requirement_id": rid, "type": "functional",
            "steps": [f"Open the delivered feature for: {title}",
                      "Perform the primary user action described in the brief",
                      "Observe the result against the acceptance criterion"],
            "expected": f"'{title}' works as described in the confirmed requirement.",
            "source": "deterministic", "status": "pending_review", "advisory": True,
        })
        tests.append({
            "id": f"TC-{rid}-2", "requirement_id": rid, "type": "negative",
            "steps": [f"Attempt '{title}' with invalid/missing input",
                      "Submit and observe validation/error handling"],
            "expected": "Invalid input is rejected with a clear message; no "
                        "partial or corrupt state is saved.",
            "source": "deterministic", "status": "pending_review", "advisory": True,
        })
    return criteria, tests


DEFINITION_OF_DONE = [
    "All confirmed/approved requirements implemented and verified against acceptance criteria.",
    "Generated test cases reviewed by a human and passing (pending_review items do not count).",
    "Traceability matrix reviewed: every eligible requirement has criteria + tests.",
    "Unclear/missing/assumed items resolved, explicitly deferred, or removed — none silently built.",
    "Human approval recorded; AI/boardroom output alone never marks work done.",
]


async def generate_quality(project: dict[str, Any], use_gemini: bool = True) -> dict[str, Any]:
    data = intel.normalize_project(project)
    reqs = intel.requirements_of(data)
    eligible = _eligible(reqs)
    eligible_ids = {str(r["id"]) for r in eligible}
    criteria, tests = _deterministic_items(eligible)
    dod = list(DEFINITION_OF_DONE)
    llm_meta: dict[str, Any] = {"source": "deterministic"}
    rejected = 0

    if use_gemini and eligible:
        obj, llm_meta = await intel.llm_structured(
            intel.LLM_GROUNDING_RULES + " Generate acceptance criteria and "
            "test cases ONLY for these requirement ids: "
            + ", ".join(sorted(eligible_ids)) + ". Each test case needs "
            "type (functional/negative/edge), concrete steps and an "
            "expected result grounded in the requirement text. Also "
            "propose Definition-of-Done items. Everything is advisory "
            "and pending human review.",
            intel.project_context(data), _GeminiQuality, purpose="quality")
        if obj is not None:
            gemini_criteria = []
            for item in obj.acceptance_criteria:
                if item.requirement_id in eligible_ids and item.criterion.strip():
                    gemini_criteria.append({
                        "id": f"AC-{item.requirement_id}",
                        "requirement_id": item.requirement_id,
                        "criterion": item.criterion.strip(), "source": "gemini",
                        "status": "pending_review", "advisory": True})
                else:
                    rejected += 1
            counters: dict[str, int] = {}
            gemini_tests = []
            for item in obj.test_cases:
                if item.requirement_id in eligible_ids and item.steps and item.expected.strip():
                    counters[item.requirement_id] = counters.get(item.requirement_id, 0) + 1
                    gemini_tests.append({
                        "id": f"TC-{item.requirement_id}-{counters[item.requirement_id]}",
                        "requirement_id": item.requirement_id,
                        "type": item.type or "functional", "steps": item.steps,
                        "expected": item.expected.strip(), "source": "gemini",
                        "status": "pending_review", "advisory": True})
                else:
                    rejected += 1
            # Gemini replaces per-requirement; deterministic fills gaps so
            # coverage math never depends on model completeness.
            covered_by_gemini = {c["requirement_id"] for c in gemini_criteria}
            criteria = gemini_criteria + [c for c in criteria
                                          if c["requirement_id"] not in covered_by_gemini]
            tested_by_gemini = {t["requirement_id"] for t in gemini_tests}
            tests = gemini_tests + [t for t in tests
                                    if t["requirement_id"] not in tested_by_gemini]
            if obj.definition_of_done:
                dod = obj.definition_of_done + [d for d in dod
                                                if d not in obj.definition_of_done]

    criteria_by_req: dict[str, list[dict[str, Any]]] = {}
    for criterion in criteria:
        criteria_by_req.setdefault(criterion["requirement_id"], []).append(criterion)
    tests_by_req: dict[str, list[dict[str, Any]]] = {}
    for test in tests:
        tests_by_req.setdefault(test["requirement_id"], []).append(test)

    rows, uncovered = [], []
    for req in reqs:
        rid = str(req["id"])
        is_eligible = rid in eligible_ids
        has_criteria = bool(criteria_by_req.get(rid))
        has_tests = bool(tests_by_req.get(rid))
        if not is_eligible:
            coverage = "not_eligible"
            uncovered.append({"requirement_id": rid, "title": req.get("title", ""),
                              "type": req.get("type", ""),
                              "reason": "Not confirmed/approved yet — needs clarification "
                                        "or human approval before criteria/tests."})
        elif has_criteria and has_tests:
            coverage = "covered"
        else:
            coverage = "uncovered"
            uncovered.append({"requirement_id": rid, "title": req.get("title", ""),
                              "type": req.get("type", ""),
                              "reason": "Eligible but missing criteria or tests."})
        rows.append({
            "requirement_id": rid, "description": req.get("title", ""),
            "type": req.get("type", ""), "eligible": is_eligible,
            "criteria": [c["id"] for c in criteria_by_req.get(rid, [])],
            "test_ids": [t["id"] for t in tests_by_req.get(rid, [])],
            "coverage_status": coverage,
            "review_status": "pending_review",
        })

    covered_count = sum(1 for r in rows if r["coverage_status"] == "covered")
    eligible_count = len(eligible)
    coverage_percent = round(covered_count / eligible_count * 100, 1) if eligible_count else 0.0
    overall_percent = round(covered_count / len(reqs) * 100, 1) if reqs else 0.0
    source = "gemini" if any(i["source"] == "gemini" for i in criteria + tests) \
        else "deterministic"
    return {
        "definition_of_done": dod,
        "acceptance_criteria": criteria,
        "test_cases": tests,
        "traceability_matrix": rows,
        "coverage": {
            "eligible_requirements": eligible_count,
            "covered_requirements": covered_count,
            "total_requirements": len(reqs),
            "coverage_percent": coverage_percent,
            "overall_coverage_percent": overall_percent,
            "formula": "coverage_percent = covered eligible / eligible * 100; "
                       "overall = covered / all requirements * 100",
        },
        "uncovered_requirements": uncovered,
        "source": source, "llm": llm_meta,
        "rejected_gemini_items": rejected,
        "advisory": "Generated criteria/tests are advisory drafts pending "
                    "human review; they are not executed test results.",
    }


@router.post("/quality/generate")
async def quality_generate(body: QualityRequest, request: Request) -> dict[str, Any]:
    access.guard_project(request.headers, body.project)
    return {"quality": await generate_quality(body.project, body.use_gemini)}
