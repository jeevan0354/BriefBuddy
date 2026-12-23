"""Tests for Proposal / Boardroom / Change / Quality / Reports.

Builds a local FastAPI app including only the new routers (main.py is
owned/wired by another engineer). No GEMINI_API_KEY is needed:
deterministic paths run directly and Gemini paths are mocked at
backend.intelligence.llm_structured (the single routing point:
LLMGateway -> gemini_client -> deterministic). Live Gemini is NOT
verified here — that needs a real key in the environment.
"""

import asyncio
import copy
import sys
import types

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import boardroom, change, intelligence, pdf, proposal, quality, store

app = FastAPI()
for module in (proposal, boardroom, change, quality, pdf):
    app.include_router(module.router)
client = TestClient(app)

PROJECT = {
    "id": "test-project-1",
    "title": "Bakery ordering website",
    "summary": "Online ordering site for a bakery with UPI payments.",
    "request": "We need a website for our bakery with online ordering and "
               "UPI payments. Customers should login to order.",
    "features": ["Online ordering", "UPI payments", "Customer accounts"],
    "requirements": [
        {"id": "c1", "type": "confirmed", "status": "approved",
         "title": "Customer accounts with login", "detail": "Customers login to order",
         "evidence": "Customers should login to order."},
        {"id": "c2", "type": "confirmed", "status": "pending",
         "title": "Online ordering", "detail": "Order cakes online",
         "evidence": "online ordering and UPI payments"},
        {"id": "c3", "type": "confirmed", "status": "pending",
         "title": "Admin dashboard to manage orders", "detail": "Owner manages orders",
         "evidence": "online ordering and UPI payments"},
        {"id": "u1", "type": "unclear", "status": "pending",
         "title": "Fast and simple", "detail": "Unmeasurable quality claim",
         "evidence": "Customers should login to order."},
        {"id": "m1", "type": "missing", "status": "pending",
         "title": "Budget not specified", "detail": "No budget stated", "evidence": ""},
        {"id": "m2", "type": "missing", "status": "pending",
         "title": "Deadline not specified", "detail": "No deadline stated", "evidence": ""},
        {"id": "a1", "type": "assumed", "status": "pending",
         "title": "Assumed: refunds and invoices", "detail": "Implied by payments",
         "evidence": "UPI payments"},
    ],
    "questions": [
        {"id": "q1", "requirementId": "m1", "kind": "missing",
         "question": "What is the budget?", "options": [], "answer": ""},
        {"id": "q2", "requirementId": "u1", "kind": "unclear",
         "question": "What does fast mean?", "options": [], "answer": "Loads in 2s"},
    ],
    "tech": [{"area": "Frontend", "choice": "React + Vite", "reason": "Fast SPA"}],
    "counts": {"confirmed": 3, "unclear": 1, "missing": 2, "assumed": 1, "out_of_scope": 0},
    "dependencies": {"nodes": [], "orphans": [], "edges": [
        # c3 depends on c2; c2 depends on c1 => changing c1 hits c2 direct, c3 indirect
        {"fromId": "c3", "toId": "c2", "kind": "depends-on", "reason": "Admin manages orders"},
        {"fromId": "c2", "toId": "c1", "kind": "depends-on", "reason": "Ordering needs accounts"},
    ]},
    "ledger": [{"index": 0, "ts": "2026-12-23T00:00:00+00:00", "action": "analysis",
                "detail": "Initial analysis", "prevHash": "GENESIS", "hash": "abc"}],
}
REAL_IDS = {r["id"] for r in PROJECT["requirements"]}


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)


def project():
    return copy.deepcopy(PROJECT)


# ------------------------------------------------------------------ proposal

def test_proposal_24_sections_tbd_honesty_and_pending_approval():
    body = client.post("/api/proposal/generate", json={"project": project()}).json()
    prop = body["proposal"]
    assert prop["section_count"] == 24
    assert len(prop["sections"]) == 24
    assert [s["key"] for s in prop["sections"]] == proposal.SECTION_KEYS
    assert prop["approval_status"] == "Pending"
    assert prop["approved_by"] is None
    by_key = {s["key"]: s for s in prop["sections"]}
    # Unknowns are Pending/TBD, never invented figures/dates.
    assert "Pending/TBD" in by_key["timeline"]["content"]
    assert "Pending/TBD" in by_key["budget_cost_assumptions"]["content"]
    assert "₹" not in by_key["budget_cost_assumptions"]["content"]
    assert "Pending" in by_key["human_approval_status"]["content"]
    assert all(s["source"] == "deterministic" for s in prop["sections"])
    assert prop["source"] == "deterministic"
    # Evidence refs only cite real ids.
    for section in prop["sections"]:
        assert all(ref["requirement_id"] in REAL_IDS for ref in section["evidence_refs"])


def test_proposal_version_history_and_edit_persistence():
    store.save_project(project())
    first = client.post("/api/proposal/generate",
                        json={"project": project()}).json()["proposal"]
    assert first["version"] == 1 and first["persisted"] is True
    second_project = project()
    second_project["proposal_versions"] = first["history"]
    second = client.post("/api/proposal/generate",
                         json={"project": second_project}).json()["proposal"]
    assert second["version"] == 2
    assert [v["version"] for v in second["history"]] == [1, 2]

    edited = client.put("/api/proposal", json={
        "project_id": "test-project-1",
        "sections": [{"key": "objectives", "content": "Human-written objective."}],
    }).json()["proposal"]
    assert edited["persisted"] is True
    assert edited["approval_status"] == "Pending"  # edit never auto-approves
    objectives = next(s for s in edited["sections"] if s["key"] == "objectives")
    assert objectives["content"] == "Human-written objective."
    assert objectives["source"] == "human_edit"
    fetched = client.get("/api/proposal/test-project-1").json()["proposal"]
    assert fetched["version"] == edited["version"]

    # Approval requires a named human.
    bad = client.put("/api/proposal", json={
        "project_id": "test-project-1", "sections": [],
        "human_approval": {"status": "Approved"}})
    assert bad.status_code == 400
    approved = client.put("/api/proposal", json={
        "project_id": "test-project-1", "sections": [],
        "human_approval": {"status": "Approved", "approved_by": "Jeevan (client)"},
    }).json()["proposal"]
    assert approved["approval_status"] == "Approved"
    assert approved["approved_by"] == "Jeevan (client)"


def test_proposal_section_regenerate_and_unknown_section():
    body = client.post("/api/proposal/section/regenerate",
                       json={"project": project(), "section": "risks"}).json()
    assert body["section"]["key"] == "risks"
    assert body["section"]["source"] == "deterministic"
    bad = client.post("/api/proposal/section/regenerate",
                      json={"project": project(), "section": "nope"})
    assert bad.status_code == 400


# ----------------------------------------------------------------- boardroom

def test_boardroom_seven_agents_verdict_bounded_timeline_valid_evidence():
    body = client.post("/api/boardroom/sessions", json={"project": project()}).json()
    session = body["session"]
    assert session["agent_count"] == 7
    assert [a["agent"] for a in session["agents"]] == [a["name"] for a in boardroom.AGENTS]
    assert session["supervisor"]["verdict"] in boardroom.VERDICTS
    assert session["verdict"] == session["supervisor"]["verdict"]
    # Open missing/unclear/unanswered items => never plain Approved.
    assert session["verdict"] != "Approved"
    assert session["human_approval_status"] == "Pending"
    assert "Advisory" in session["disclaimer"]
    assert session["source"] == "deterministic"
    assert session["rounds"] == {"review": 1, "challenge_response": 1, "re_evaluation": 1}
    assert 0 < len(session["timeline"]) <= boardroom.MAX_TIMELINE_EVENTS
    for agent in session["agents"]:
        assert 0 <= agent["score"] <= 100
        assert agent["strengths"] and "concerns" in agent and "missing_decisions" in agent
        for ref in agent["evidence_refs"]:
            assert ref["requirement_id"] in REAL_IDS
    for challenge in session["challenges"]:
        assert challenge["response"]
        for ref in challenge["evidence_refs"] + challenge["response_evidence_refs"]:
            assert ref["requirement_id"] in REAL_IDS
    fetched = client.get(f"/api/boardroom/sessions/{session['id']}").json()["session"]
    assert fetched["id"] == session["id"]


def test_boardroom_websocket_streams_progress_then_final():
    with client.websocket_connect("/api/ws/boardroom") as ws:
        ws.send_json({"project": project()})
        messages = []
        while True:
            message = ws.receive_json()
            messages.append(message)
            if message["type"] == "final":
                break
    assert messages[-1]["session"]["agent_count"] == 7
    progress = [m for m in messages if m["type"] == "progress"]
    assert progress and all("phase" in m and "agent" in m for m in progress)


# -------------------------------------------------------------------- change

def test_change_impact_transitive_closure_and_estimates():
    body = client.post("/api/change/impact", json={
        "project": project(),
        "change": {"type": "modify", "requirement_id": "c1",
                   "description": "Switch login to OTP only"},
    }).json()["impact"]
    assert [d["requirement_id"] for d in body["directly_affected"]] == ["c2"]
    assert [d["requirement_id"] for d in body["indirectly_affected"]] == ["c3"]
    assert body["indirectly_affected"][0]["path"] == ["c1", "c2", "c3"]
    assert body["estimates"]["cost_impact"]["currency_amount"] is None
    assert "Estimate" in body["estimates"]["label"]
    assert body["estimates"]["assumptions"]
    assert body["source"] == "deterministic"
    bad = client.post("/api/change/impact", json={
        "project": project(),
        "change": {"type": "modify", "requirement_id": "ghost", "description": "x"}})
    assert bad.status_code == 400


def test_change_compare_and_drift():
    after = project()
    after["requirements"] = [r for r in after["requirements"] if r["id"] != "a1"] + [
        {"id": "c9", "type": "confirmed", "status": "pending",
         "title": "Loyalty points", "detail": "", "evidence": "loyalty"}]
    after["requirements"][0]["status"] = "approved"
    diff = client.post("/api/change/compare",
                       json={"before": project(), "after": after}).json()["diff"]
    assert [r["id"] for r in diff["requirements"]["added"]] == ["c9"]
    assert [r["id"] for r in diff["requirements"]["removed"]] == ["a1"]
    assert diff["counts"]["delta"]["confirmed"] == 1

    drift = client.post("/api/change/drift", json={"project": project()}).json()["drift"]
    assert drift["event_count"] >= 1
    assert drift["baseline"]["confirmed_or_approved"] == 3
    assert drift["drift_indicators"]


# ------------------------------------------------------------------- quality

def test_quality_traceability_coverage_math():
    quality_body = client.post("/api/quality/generate",
                               json={"project": project()}).json()["quality"]
    # Eligible = confirmed/approved: c1, c2, c3. All covered.
    assert quality_body["coverage"]["eligible_requirements"] == 3
    assert quality_body["coverage"]["covered_requirements"] == 3
    assert quality_body["coverage"]["coverage_percent"] == 100.0
    assert quality_body["coverage"]["overall_coverage_percent"] == round(3 / 7 * 100, 1)
    rows = {r["requirement_id"]: r for r in quality_body["traceability_matrix"]}
    assert len(rows) == 7
    for rid in ("c1", "c2", "c3"):
        assert rows[rid]["coverage_status"] == "covered"
        assert rows[rid]["criteria"] and rows[rid]["test_ids"]
    for rid in ("u1", "m1", "m2", "a1"):
        assert rows[rid]["coverage_status"] == "not_eligible"
    assert {u["requirement_id"] for u in quality_body["uncovered_requirements"]} == \
        {"u1", "m1", "m2", "a1"}
    for item in quality_body["acceptance_criteria"] + quality_body["test_cases"]:
        assert item["requirement_id"] in {"c1", "c2", "c3"}
        assert item["status"] == "pending_review" and item["advisory"] is True
    assert quality_body["definition_of_done"]
    assert quality_body["source"] == "deterministic"


# ----------------------------------------------------------------------- pdf

def test_proposal_pdf_bytes_and_brief_pdf_unchanged():
    response = client.post("/api/reports/proposal/pdf", json={"project": project()})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert len(response.content) > 2000
    # Existing brief PDF function keeps its signature/behaviour.
    assert pdf.generate_brief_pdf(project()).startswith(b"%PDF")
    assert pdf.generate_proposal_pdf(project()).startswith(b"%PDF")


# ------------------------------------------------------- mocked Gemini paths

def _mock_llm(monkeypatch, handler):
    async def fake(system, user, schema_model, **kwargs):
        obj = handler(system, user, schema_model)
        if obj is None:
            return None, {"source": "deterministic"}
        return obj, {"source": "gemini", "provider": "mock", "model": "mock-gemini",
                     "tokens": 123, "input_tokens": 100, "output_tokens": 23,
                     "cost": None}
    monkeypatch.setattr(intelligence, "llm_structured", fake)


def test_gemini_proposal_sections_labelled_and_fabricated_evidence_rejected(monkeypatch):
    def handler(system, user, schema_model):
        return schema_model(sections=[
            {"key": "executive_summary", "content": "Gemini summary grounded in c2.",
             "evidence_refs": [{"requirement_id": "c2",
                                "quote": "online ordering and UPI payments"}]},
            {"key": "timeline", "content": "Invented launch next Friday!",
             "evidence_refs": [{"requirement_id": "ghost", "quote": "made up"}]},
        ])
    _mock_llm(monkeypatch, handler)
    prop = client.post("/api/proposal/generate",
                       json={"project": project()}).json()["proposal"]
    by_key = {s["key"]: s for s in prop["sections"]}
    assert by_key["executive_summary"]["source"] == "gemini"
    # Fabricated-evidence section rejected -> deterministic TBD stands.
    assert by_key["timeline"]["source"] == "deterministic"
    assert "Pending/TBD" in by_key["timeline"]["content"]
    assert prop["source"] == "gemini"
    assert prop["llm"]["tokens"] == 123  # token metadata surfaced
    assert prop["approval_status"] == "Pending"


def test_gemini_boardroom_agents_and_supervisor_guardrail(monkeypatch):
    def handler(system, user, schema_model):
        if schema_model.__name__ == "_SupervisorOut":
            # Tries to approve over open gaps; guardrail must downgrade.
            return schema_model(verdict="Approved", summary="Ship it.",
                                conditions=[], unresolved_issues=[])
        return schema_model(
            strengths=["Evidence-backed scope."], concerns=["Budget open."],
            missing_decisions=["Budget (Pending/TBD)."],
            evidence_refs=[{"requirement_id": "c2",
                            "quote": "online ordering and UPI payments"}],
            score=80)
    _mock_llm(monkeypatch, handler)
    session = client.post("/api/boardroom/sessions",
                          json={"project": project()}).json()["session"]
    assert all(a["source"] == "gemini" for a in session["agents"])
    assert session["supervisor"]["source"] == "gemini"
    assert session["verdict"] == "Approved with conditions"  # not plain Approved
    assert session["source"] == "gemini"
    assert any(entry.get("tokens") == 123 for entry in session["llm"])


def test_gemini_boardroom_fabricated_agent_falls_back(monkeypatch):
    def handler(system, user, schema_model):
        if schema_model.__name__ == "_SupervisorOut":
            return None
        return schema_model(strengths=["x"], concerns=[], missing_decisions=[],
                            evidence_refs=[{"requirement_id": "ghost", "quote": "fake"}],
                            score=99)
    _mock_llm(monkeypatch, handler)
    session = client.post("/api/boardroom/sessions",
                          json={"project": project()}).json()["session"]
    assert all(a["source"] == "deterministic" for a in session["agents"])
    assert all(a["score"] != 99 for a in session["agents"])


def test_gemini_change_and_quality_validated(monkeypatch):
    def handler(system, user, schema_model):
        if schema_model.__name__ == "_GeminiImpact":
            return schema_model(summary="OTP switch ripples to ordering and admin.",
                                risks=["Session migration."], recommendations=["Phase it."],
                                affected_requirement_ids=["c2", "ghost"])
        return schema_model(
            acceptance_criteria=[{"requirement_id": "c1", "criterion": "Login works."},
                                 {"requirement_id": "ghost", "criterion": "Fake."}],
            test_cases=[{"requirement_id": "c1", "type": "functional",
                         "steps": ["Login"], "expected": "Dashboard shown"}],
            definition_of_done=["Human sign-off recorded."])
    _mock_llm(monkeypatch, handler)
    impact = client.post("/api/change/impact", json={
        "project": project(),
        "change": {"type": "modify", "requirement_id": "c1", "description": "OTP"},
    }).json()["impact"]
    assert impact["source"] == "gemini"
    assert impact["narrative"]["rejected_citations"] == 1
    assert [d["requirement_id"] for d in impact["indirectly_affected"]] == ["c3"]

    quality_body = client.post("/api/quality/generate",
                               json={"project": project()}).json()["quality"]
    assert quality_body["source"] == "gemini"
    assert quality_body["rejected_gemini_items"] == 1
    assert quality_body["coverage"]["coverage_percent"] == 100.0
    gemini_criteria = [c for c in quality_body["acceptance_criteria"]
                       if c["source"] == "gemini"]
    assert [c["requirement_id"] for c in gemini_criteria] == ["c1"]


def test_llm_routing_gateway_then_gemini_client_then_deterministic(monkeypatch):
    from pydantic import BaseModel

    class Out(BaseModel):
        text: str

    # 1) Fake centralised gateway with the documented interface.
    gateway_module = types.ModuleType("backend.llm_gateway")

    class FakeGateway:
        def generate_structured(self, system, user, schema_model):
            return {"text": "from gateway"}, {"model": "fake", "tokens": 7, "cost": 0.001}

    gateway_module.LLMGateway = FakeGateway
    monkeypatch.setitem(sys.modules, "backend.llm_gateway", gateway_module)
    obj, meta = asyncio.run(intelligence.llm_structured("s", "u", Out))
    assert obj.text == "from gateway"
    assert meta["source"] == "gemini" and meta["tokens"] == 7 and meta["cost"] == 0.001

    # 2) No gateway, no key -> deterministic (None), honestly labelled.
    monkeypatch.delitem(sys.modules, "backend.llm_gateway", raising=False)
    monkeypatch.setitem(sys.modules, "backend.llm_gateway", None)
    obj, meta = asyncio.run(intelligence.llm_structured("s", "u", Out))
    assert obj is None and meta["source"] == "deterministic"

    # 3) Evidence validation rejects fabricated ids/quotes.
    valid, rejected = intelligence.validate_evidence_refs(
        [{"requirement_id": "c2", "quote": "online ordering and UPI payments"},
         {"requirement_id": "c2", "quote": "never said this"},
         {"requirement_id": "ghost", "quote": "x"}], project())
    assert len(valid) == 1 and len(rejected) == 2
