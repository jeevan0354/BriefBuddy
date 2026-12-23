"""Canonical end-to-end test: synthetic e-commerce scenario.

Exercises the whole wired product through the real FastAPI app
(backend.main) with TestClient: register -> analyze (deterministic
fallback, no Gemini key) -> save -> ingest txt+pdf -> discovery ->
proposal (24 sections) -> boardroom (7 agents + verdict) -> change
impact -> quality traceability -> requirement review -> ledger verify
-> proposal + boardroom PDF bytes. Plus a guest-mode core flow.

Synthetic data only; no external services (Gemini/Mongo/Redis unset).
"""

import io
import uuid

import pytest
from fastapi.testclient import TestClient

from backend import auth as auth_module
from backend.main import app

client = TestClient(app)

REQUEST = (
    "We need an online store for our bakery with a product catalogue, "
    "online ordering and UPI payments. Customers should login to order "
    "and track their orders. We want guest checkout so customers can buy "
    "without creating an account, but every customer must login before "
    "ordering and login is mandatory. The store is completely free for "
    "users, and users must pay a monthly subscription fee. The owner "
    "needs an admin dashboard to manage products, prices and orders. "
    "Please make it modern and fast and launch soon. A mobile app can "
    "come later in phase 2."
)


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    auth_module.reset_rate_limits()
    yield
    auth_module.reset_rate_limits()


def _register():
    email = f"e2e-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post("/api/auth/register", json={
        "email": email, "password": "correct-horse-9", "name": "E2E Owner"})
    assert response.status_code == 200, response.text
    body = response.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]


def _make_pdf_bytes(text):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    y = 800
    for line in text.split("\n"):
        pdf.drawString(40, y, line)
        y -= 16
    pdf.save()
    return buffer.getvalue()


def test_canonical_ecommerce_end_to_end():
    headers, user = _register()

    # --- analyze (deterministic fallback, honestly labelled) ----------
    response = client.post("/api/analyze", json={"request": REQUEST},
                           headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    result, project = body["result"], body["project"]
    assert result["source_type"] == "deterministic"
    assert "fallback" in result["source"].lower() or \
        "built-in" in result["source"].lower()
    counts = result["counts"]
    for category in ("confirmed", "unclear", "missing", "assumed",
                     "out_of_scope", "contradictory", "suggested"):
        assert counts[category] >= 1, (category, counts)
        assert counts[category] == sum(
            1 for r in result["requirements"] if r["type"] == category)
    # Evidence is verbatim; suggested items carry no fabricated evidence.
    for req in result["requirements"]:
        assert req["review_status"] == "Pending"
        assert req["source"] in ("deterministic", "gemini")
        if req["type"] in ("confirmed", "contradictory"):
            assert req["evidence"] and req["evidence"] in REQUEST
        if req["type"] == "contradictory":
            assert req["conflicts_with_evidence"] in REQUEST
        if req["type"] == "suggested":
            assert req["evidence"] == ""
    assert project["owner_id"] == user["id"]
    project_id = project["id"]

    # --- save / reload -------------------------------------------------
    project["title"] = "Bakery e-commerce store (synthetic)"
    saved = client.put(f"/api/projects/{project_id}", json=project,
                       headers=headers)
    assert saved.status_code == 200, saved.text
    fetched = client.get(f"/api/projects/{project_id}", headers=headers)
    assert fetched.status_code == 200
    project = fetched.json()["project"]
    assert project["title"].endswith("(synthetic)")

    # --- ingest txt + pdf ---------------------------------------------
    txt = client.post(
        "/api/ingest", headers=headers,
        files={"file": ("client-notes.txt",
                        b"Synthetic notes: delivery within the city only.\n"
                        b"Refunds for damaged cakes within 7 days.\n",
                        "text/plain")},
        data={"project_id": project_id})
    assert txt.status_code == 200, txt.text
    assert "delivery within the city" in txt.json()["text"]
    assert txt.json()["chunks"]
    for chunk in txt.json()["chunks"]:
        assert txt.json()["text"][chunk["start"]:chunk["end"]] == chunk["text"]

    pdf_bytes = _make_pdf_bytes(
        "Synthetic client brief\nCatalogue of 40 cakes\nUPI payments required")
    pdf = client.post(
        "/api/ingest", headers=headers,
        files={"file": ("client-brief.pdf", pdf_bytes, "application/pdf")},
        data={"project_id": project_id})
    assert pdf.status_code == 200, pdf.text
    assert "Catalogue of 40 cakes" in pdf.json()["text"]
    assert pdf.json()["format"] == "pdf"

    project = client.get(f"/api/projects/{project_id}",
                         headers=headers).json()["project"]
    assert len(project.get("source_ids") or []) == 2

    # --- discovery session + answers ----------------------------------
    created = client.post("/api/discovery/sessions", headers=headers, json={
        "domain": "E-commerce", "project_id": project_id,
        "analysis": project, "project": project})
    assert created.status_code == 200, created.text
    session = created.json()["session"]
    assert session["source"] == "deterministic"
    assert session["next_question"]["question"]
    assert session["progress"]["answered"] == 0
    for _ in range(3):
        question = session["next_question"]
        assert question
        answer = (question["options"][0] if question.get("options")
                  else "Synthetic answer for the canonical test")
        replied = client.post(
            f"/api/discovery/sessions/{session['id']}/answer",
            headers=headers,
            json={"question_id": question["id"], "answer": answer})
        assert replied.status_code == 200, replied.text
        assert replied.json()["provenance"]["who"] == user["email"]
        session = replied.json()["session"]
    assert session["progress"]["answered"] == 3
    assert len(session["answered"]) == 3

    # --- proposal: 24 sections, approval never auto-granted ------------
    proposal_response = client.post(
        "/api/proposal/generate", headers=headers, json={"project": project})
    assert proposal_response.status_code == 200, proposal_response.text
    proposal = proposal_response.json()["proposal"]
    assert proposal["section_count"] == 24
    assert len(proposal["sections"]) == 24
    assert proposal["approval_status"] == "Pending"
    assert proposal["approved_by"] is None
    assert proposal["source"] == "deterministic"
    assert proposal["persisted"] is True
    by_key = {s["key"]: s for s in proposal["sections"]}
    assert "Pending/TBD" in by_key["timeline"]["content"]
    assert "Contradiction" in by_key["contradictions"]["content"] or \
        "guest checkout" in by_key["contradictions"]["content"].lower()
    assert "Suggested" in by_key["functional_scope"]["content"]
    fetched_proposal = client.get(f"/api/proposal/{project_id}",
                                  headers=headers)
    assert fetched_proposal.status_code == 200
    assert fetched_proposal.json()["proposal"]["version"] == proposal["version"]
    project = {**project, "proposal": proposal}

    # --- boardroom: 7 agents + supervisor verdict ----------------------
    boardroom_response = client.post(
        "/api/boardroom/sessions", headers=headers, json={"project": project})
    assert boardroom_response.status_code == 200, boardroom_response.text
    boardroom = boardroom_response.json()["session"]
    assert boardroom["agent_count"] == 7
    assert len(boardroom["agents"]) == 7
    assert boardroom["verdict"] in (
        "Approved", "Approved with conditions", "Needs revision", "Not ready")
    assert boardroom["verdict"] != "Approved"  # open gaps/contradictions
    assert boardroom["human_approval_status"] == "Pending"
    assert boardroom["source"] == "deterministic"
    assert all(a["source"] == "deterministic" for a in boardroom["agents"])
    real_ids = {r["id"] for r in project["requirements"]}
    for agent in boardroom["agents"]:
        for ref in agent["evidence_refs"]:
            assert ref["requirement_id"] in real_ids
    fetched_session = client.get(
        f"/api/boardroom/sessions/{boardroom['id']}", headers=headers)
    assert fetched_session.status_code == 200
    project = {**project, "boardroom": boardroom}

    # --- scope change impact -------------------------------------------
    confirmed = next(r for r in project["requirements"]
                     if r["type"] == "confirmed")
    impact_response = client.post("/api/change/impact", headers=headers, json={
        "project": project,
        "change": {"type": "modify", "requirement_id": confirmed["id"],
                   "description": "Add UPI refunds before launch"}})
    assert impact_response.status_code == 200, impact_response.text
    impact = impact_response.json()["impact"]
    assert impact["seed_requirement_ids"] == [confirmed["id"]]
    assert impact["estimates"]["cost_impact"]["currency_amount"] is None
    assert "Estimate" in impact["estimates"]["label"]
    assert impact["source"] == "deterministic"

    # --- quality: traceability -----------------------------------------
    quality_response = client.post(
        "/api/quality/generate", headers=headers, json={"project": project})
    assert quality_response.status_code == 200, quality_response.text
    quality = quality_response.json()["quality"]
    assert quality["definition_of_done"]
    assert quality["acceptance_criteria"] and quality["test_cases"]
    rows = {r["requirement_id"]: r for r in quality["traceability_matrix"]}
    assert set(rows) == real_ids
    eligible = [r for r in project["requirements"]
                if r["type"] == "confirmed" and r["status"] != "rejected"]
    for req in eligible:
        assert rows[req["id"]]["coverage_status"] == "covered"
        assert rows[req["id"]]["criteria"] and rows[req["id"]]["test_ids"]
    assert quality["coverage"]["coverage_percent"] == 100.0
    assert all(item["status"] == "pending_review"
               for item in quality["acceptance_criteria"] + quality["test_cases"])

    # --- requirement review approve + ledger verify --------------------
    review = client.post(
        f"/api/projects/{project_id}/requirements/{confirmed['id']}/review",
        headers=headers, json={"status": "Approved"})
    assert review.status_code == 200, review.text
    assert review.json()["requirement"]["review_status"] == "Approved"
    assert review.json()["requirement"]["version"] >= 2
    ledger = review.json()["project"]["ledger"]
    assert any(e["action"] == "requirement review" for e in ledger)
    verify = client.post("/api/ledger/verify", json={"ledger": ledger},
                         headers=headers)
    assert verify.status_code == 200
    assert verify.json()["valid"] is True
    assert verify.json()["checked"] == len(ledger)
    project = review.json()["project"]
    project = {**project, "proposal": proposal, "boardroom": boardroom}

    # --- PDFs ------------------------------------------------------------
    proposal_pdf = client.post(
        "/api/reports/proposal/pdf", headers=headers,
        json={"project": project, "proposal": proposal,
              "boardroom": boardroom})
    assert proposal_pdf.status_code == 200, proposal_pdf.text[:200]
    assert proposal_pdf.headers["content-type"] == "application/pdf"
    assert proposal_pdf.content.startswith(b"%PDF")
    assert len(proposal_pdf.content) > 2000

    boardroom_pdf = client.post(
        "/api/reports/boardroom/pdf", headers=headers,
        json={"project": project, "boardroom": boardroom})
    assert boardroom_pdf.status_code == 200, boardroom_pdf.text[:200]
    assert boardroom_pdf.headers["content-type"] == "application/pdf"
    assert boardroom_pdf.content.startswith(b"%PDF")
    assert len(boardroom_pdf.content) > 2000

    brief_pdf = client.post("/api/brief/pdf", headers=headers,
                            json={"project": project})
    assert brief_pdf.status_code == 200
    assert brief_pdf.content.startswith(b"%PDF")


def test_guest_mode_core_flow():
    guest = {"X-Guest-Id": f"guest-{uuid.uuid4().hex[:12]}"}
    analyzed = client.post("/api/analyze", json={"request": REQUEST},
                           headers=guest)
    assert analyzed.status_code == 200, analyzed.text
    project = analyzed.json()["project"]
    assert analyzed.json()["result"]["source_type"] == "deterministic"
    assert project["owner_id"] is None

    # Stateless sibling systems work for guests on their own project.
    proposal = client.post("/api/proposal/generate", headers=guest,
                           json={"project": project})
    assert proposal.status_code == 200, proposal.text
    assert len(proposal.json()["proposal"]["sections"]) == 24

    boardroom = client.post("/api/boardroom/sessions", headers=guest,
                            json={"project": project})
    assert boardroom.status_code == 200, boardroom.text
    assert boardroom.json()["session"]["agent_count"] == 7

    quality = client.post("/api/quality/generate", headers=guest,
                          json={"project": project})
    assert quality.status_code == 200, quality.text
    assert quality.json()["quality"]["traceability_matrix"]

    discovery = client.post("/api/discovery/sessions", headers=guest, json={
        "domain": "E-commerce", "project": project, "analysis": project})
    assert discovery.status_code == 200, discovery.text
    assert discovery.json()["session"]["next_question"]

    for path, payload in (
            ("/api/reports/proposal/pdf",
             {"project": project, "proposal": proposal.json()["proposal"]}),
            ("/api/reports/boardroom/pdf",
             {"project": project,
              "boardroom": boardroom.json()["session"]}),
            ("/api/brief/pdf", {"project": project})):
        response = client.post(path, headers=guest, json=payload)
        assert response.status_code == 200, (path, response.text[:200])
        assert response.content.startswith(b"%PDF")

    # A purely stateless project (never stored) also works end to end.
    stateless = {**project, "id": f"local-{uuid.uuid4().hex[:8]}"}
    response = client.post("/api/quality/generate", headers=guest,
                           json={"project": stateless})
    assert response.status_code == 200, response.text
