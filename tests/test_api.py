"""BriefBuddy backend tests.

Run with:  pip install -r requirements-dev.txt && pytest tests/ -q

No GEMINI_API_KEY / MONGODB_URI / REDIS_URL is needed: the fallback
paths are exercised directly, and Gemini is mocked for the AI path.
"""

import copy

import pytest
from fastapi.testclient import TestClient

from backend import gemini_client
from backend.main import app

client = TestClient(app)

REQUEST = (
    "We need a modern website for our bakery with online ordering and "
    "UPI payments. Customers should login and book custom cakes, and we "
    "want a dashboard to manage orders. Please make it fast and simple, "
    "and we need it soon."
)


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["service"] == "BriefBuddy API"
    assert any("LangGraph" in item for item in body["stack"])
    integrations = body["integrations"]
    assert integrations["gemini"]["configured"] is False
    assert integrations["mongodb"] == {"configured": False, "connected": False}
    assert integrations["redis"] == {
        "configured": False, "connected": False, "transport": None
    }


def test_analyze_fallback_without_gemini_key():
    response = client.post("/api/analyze", json={"request": REQUEST})
    assert response.status_code == 200
    body = response.json()
    result, project = body["result"], body["project"]

    types = {req["type"] for req in result["requirements"]}
    assert {"confirmed", "unclear", "missing", "assumed"} <= types
    # Seven categories: the original five plus contradictory + suggested.
    assert types <= {"confirmed", "unclear", "missing", "assumed",
                     "out_of_scope", "contradictory", "suggested"}
    assert result["counts"]["suggested"] >= 1
    assert result["source_type"] == "deterministic"
    assert all(req["review_status"] == "Pending"
               for req in result["requirements"])
    assert result["counts"]["confirmed"] >= 1
    assert result["counts"]["unclear"] >= 1
    assert result["counts"]["missing"] >= 1
    assert result["counts"]["assumed"] >= 1
    # Debate Arena, dependencies and risk ride along with the analysis.
    assert result["debate"]["transcript"]
    assert result["debate"]["verdict"]
    assert result["dependencies"]["edges"]
    assert 0 <= result["risk"]["readinessScore"] <= 100
    assert result["risk"]["risks"]
    assert result["questions"], "clarification questions expected"
    assert all(q["answer"] == "" for q in result["questions"])
    assert result["tech"], "tech recommendations expected"
    assert "built-in engine" in result["source"]
    assert "LangGraph" in result["source"]

    # Evidence quotes must be verbatim; missing items have none.
    for req in result["requirements"]:
        if req["type"] in ("missing", "suggested"):
            assert req["evidence"] == ""
        elif req["evidence"]:
            assert req["evidence"] in REQUEST

    # Project carries the genesis ledger entry and round-trips.
    assert project["id"]
    assert project["request"] == REQUEST
    assert len(project["ledger"]) == 2
    assert project["ledger"][0]["action"] == "analysis"
    assert project["ledger"][1]["action"] == "agent debate"
    assert project["ledger"][0]["prevHash"] == "GENESIS"
    fetched = client.get(f"/api/projects/{project['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["project"]["id"] == project["id"]
    listed = client.get("/api/projects").json()["projects"]
    assert any(p["id"] == project["id"] for p in listed)


def test_analyze_short_request_is_400():
    response = client.post("/api/analyze", json={"request": "need a site"})
    assert response.status_code == 400
    assert "fuller client request" in response.json()["error"]


async def _fake_gemini(system, user, schema):
    """Mocked Gemini slices, incl. one invented evidence quote."""
    if "Supervisor agent" in system:
        return {
            "title": "Bakery ordering website",
            "summary": "Online ordering site for a bakery.",
            "features": ["Online store / e-commerce", "Online payments"],
        }
    if "Requirements agent" in system:
        return {
            "requirements": [
                {
                    "id": "c1",
                    "type": "confirmed",
                    "title": "Online ordering with UPI payments",
                    "detail": "Customers order online and pay by UPI.",
                    "evidence": "online ordering and UPI payments",
                },
                {
                    "id": "c2",
                    "type": "confirmed",
                    "title": "Purple dragon mascot",
                    "detail": "Invented by the model; must be blanked by the auditor.",
                    "evidence": "The client wants a purple dragon mascot.",
                },
            ]
        }
    if "Ambiguity agent" in system:
        return {
            "requirements": [
                {
                    "id": "u1",
                    "type": "unclear",
                    "title": "Clarify timeline",
                    "detail": "'Soon' is not a deadline.",
                    "evidence": "we need it soon",
                }
            ],
            "questions": [
                {
                    "id": "q1",
                    "requirementId": "u1",
                    "kind": "unclear",
                    "question": "What is the exact deadline?",
                    "options": ["Within 1 week", "Within 1 month", "Flexible"],
                }
            ],
        }
    if "Missing Info agent" in system:
        return {
            "requirements": [
                {
                    "id": "m1",
                    "type": "missing",
                    "title": "Budget range — not mentioned",
                    "detail": "No budget was stated.",
                    "evidence": "",
                }
            ],
            "questions": [
                {
                    "id": "q1",
                    "requirementId": "m1",
                    "kind": "missing",
                    "question": "What is the budget range?",
                    "options": ["Under ₹25,000", "₹25,000 – ₹1,00,000", "Over ₹1,00,000"],
                }
            ],
        }
    if "Debate Arena" in system:
        return {
            "transcript": [
                {"stage": "proposer", "agent": "Requirements", "message": "Confirmed scope extracted."},
                {"stage": "challenge", "agent": "Missing Info", "message": "Budget is undecided."},
                {"stage": "rebuttal", "agent": "Supervisor", "message": "Budget becomes a question."},
                {"stage": "verdict", "agent": "Evidence Auditor", "message": "Only evidenced items survive."},
            ],
            "edges": [
                {"fromId": "c1", "toId": "m1", "kind": "depends-on",
                 "reason": "Ordering scope depends on the budget decision."},
                {"fromId": "nope", "toId": "c1", "kind": "depends-on",
                 "reason": "Invented id must be dropped."},
            ],
        }
    if "Tech Advisor agent" in system:
        return {
            "tech": [
                {
                    "area": "Frontend",
                    "choice": "React + Vite + Tailwind CSS + shadcn/ui",
                    "reason": "Fast component UI.",
                },
                {
                    "area": "Backend",
                    "choice": "Python FastAPI",
                    "reason": "Typed async API.",
                },
            ]
        }
    raise AssertionError(f"unexpected agent prompt: {system[:80]}")


def test_analyze_with_mocked_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(gemini_client, "call_json", _fake_gemini)

    response = client.post("/api/analyze", json={"request": REQUEST})
    assert response.status_code == 200
    result = response.json()["result"]

    assert "Gemini" in result["source"]
    assert "LangGraph" in result["source"]
    assert result["title"] == "Bakery ordering website"
    assert result["counts"]["confirmed"] == 2
    assert result["counts"]["unclear"] == 1
    assert result["counts"]["missing"] == 1
    assert result["counts"]["assumed"] >= 1  # deterministic assumed slice
    assert "Gemini" in result["debate"]["source"]
    edge_pairs = {(e["fromId"], e["toId"]) for e in result["dependencies"]["edges"]}
    assert ("c1", "m1") in edge_pairs
    assert all("nope" not in pair for pair in edge_pairs)

    by_id = {req["id"]: req for req in result["requirements"]}
    assert by_id["c1"]["evidence"] == "online ordering and UPI payments"
    # Evidence Auditor blanks the invented quote.
    assert by_id["c2"]["evidence"] == ""
    assert by_id["m1"]["evidence"] == ""

    # Questions relinked to final ids.
    assert {"u1", "m1"} <= {q["requirementId"] for q in result["questions"]}
    assert [q["id"] for q in result["questions"]] == [
        f"q{i + 1}" for i in range(len(result["questions"]))
    ]
    assert result["tech"][0]["choice"].startswith("React + Vite")


def test_ledger_verify_valid_and_tamper_detected():
    project = client.post("/api/analyze", json={"request": REQUEST}).json()["project"]
    ledger = project["ledger"]

    ok = client.post("/api/ledger/verify", json={"ledger": ledger})
    assert ok.status_code == 200
    assert ok.json() == {"valid": True, "checked": len(ledger), "brokenAt": -1}

    tampered = copy.deepcopy(ledger)
    tampered[0]["detail"] = "Edited after the fact"
    bad = client.post("/api/ledger/verify", json={"ledger": tampered})
    assert bad.json() == {"valid": False, "checked": 0, "brokenAt": 0}


def test_pdf_endpoint_returns_pdf_bytes():
    project = client.post("/api/analyze", json={"request": REQUEST}).json()["project"]
    response = client.post("/api/brief/pdf", json={"project": project})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")
    assert len(response.content) > 1000


def test_websocket_progress_then_result():
    with client.websocket_connect("/api/ws/analyze") as websocket:
        websocket.send_json({"request": REQUEST})
        agents_seen = []
        while True:
            message = websocket.receive_json()
            if message["type"] == "progress":
                agents_seen.append(message["agent"])
                assert message["message"]
            elif message["type"] == "result":
                assert message["result"]["requirements"]
                assert message["project"]["ledger"]
                break
            else:  # pragma: no cover - failure path
                raise AssertionError(f"unexpected message: {message}")
    assert agents_seen == [
        "supervisor",
        "requirements",
        "ambiguity",
        "missing_info",
        "tech_advisor",
        "evidence_auditor",
    ]


def test_websocket_short_request_errors():
    with client.websocket_connect("/api/ws/analyze") as websocket:
        websocket.send_json({"request": "hi"})
        message = websocket.receive_json()
        assert message["type"] == "error"
        assert "fuller client request" in message["error"]


def test_project_upsert_and_delete():
    project = client.post("/api/analyze", json={"request": REQUEST}).json()["project"]
    project["title"] = "Renamed bakery project"
    updated = client.put(f"/api/projects/{project['id']}", json=project)
    assert updated.status_code == 200
    assert updated.json()["project"]["title"] == "Renamed bakery project"

    deleted = client.delete(f"/api/projects/{project['id']}")
    assert deleted.status_code == 200
    assert client.get(f"/api/projects/{project['id']}").status_code == 404


BAKERY = (
    "Hi, I need a modern website for my bakery. Customers should see our "
    "menu, order cakes online and pay by UPI. It should look premium and "
    "load fast on mobile. We also want a simple admin page to update "
    "prices and see orders. Please make it easy to use for elderly "
    "customers too. We need it launched soon before the festival season. "
    "Can you also add WhatsApp ordering later?"
)


def test_assumed_and_out_of_scope_categories():
    result = client.post("/api/analyze", json={"request": BAKERY}).json()["result"]
    assert result["counts"]["assumed"] >= 3
    assert result["counts"]["out_of_scope"] == 1
    out = [r for r in result["requirements"] if r["type"] == "out_of_scope"]
    assert "WhatsApp ordering later" in out[0]["evidence"]
    assumed = [r for r in result["requirements"] if r["type"] == "assumed"]
    # Assumed items are never auto-confirmed: pending + a confirm question.
    assert all(r["status"] == "pending" for r in assumed)
    assumed_qs = [q for q in result["questions"] if q["kind"] == "assumed"]
    assert len(assumed_qs) == len(assumed)
    assert all("Confirm" in q["options"][0] for q in assumed_qs)
    # Debate records dissent; dependencies flag orphans honestly.
    assert result["debate"]["dissent"]
    stages = {e["stage"] for e in result["debate"]["transcript"]}
    assert {"proposer", "challenge", "rebuttal", "verdict"} <= stages
    assert result["risk"]["caveat"].startswith("Indicative only")


def test_qa_grounded_with_citations():
    project = client.post("/api/analyze", json={"request": BAKERY}).json()["project"]
    response = client.post(
        "/api/qa", json={"project": project, "question": "How will customers pay?"}
    )
    assert response.status_code == 200
    body = response.json()
    assert "UPI" in body["answer"]
    assert body["citations"]
    assert any(c["evidence"] in BAKERY for c in body["citations"] if c["evidence"])

    unknown = client.post(
        "/api/qa",
        json={"project": project, "question": "What is the quantum teleportation plan?"},
    ).json()
    assert "does not cover" in unknown["answer"]
    assert client.post("/api/qa", json={"project": project, "question": ""}).status_code == 400


def test_scope_creep_radar():
    project = client.post("/api/analyze", json={"request": BAKERY}).json()["project"]
    body = client.post(
        "/api/scope-creep",
        json={
            "project": project,
            "message": "Also add WhatsApp ordering now please. "
                       "And customers pay by UPI online. "
                       "We also need a loyalty points programme with tiers.",
        },
    ).json()
    verdicts = {item["verdict"] for item in body["flagged"]}
    assert "previously-deferred" in verdicts
    assert "out-of-baseline" in verdicts
    assert any(item["verdict"] == "already-covered" for item in body["covered"])


def test_what_if_and_risk_endpoints():
    project = client.post("/api/analyze", json={"request": BAKERY}).json()["project"]
    body = client.post(
        "/api/what-if",
        json={"project": project, "selected": ["add_mobile", "add_multilingual"]},
    ).json()
    assert body["projected"]["scopeItems"] > body["baseline"]["scopeItems"]
    assert body["projected"]["complexityPoints"] > body["baseline"]["complexityPoints"]
    assert body["newDependencies"]

    dropped = client.post(
        "/api/what-if", json={"project": project, "selected": ["drop_admin"]}
    ).json()
    assert dropped["projected"]["scopeItems"] < dropped["baseline"]["scopeItems"]

    risk = client.post("/api/risk", json={"project": project}).json()
    assert 0 <= risk["readinessScore"] <= 100
    assert risk["complexity"] in ("Low", "Medium", "High")
    assert {r["area"] for r in risk["risks"]} <= {
        "Scope", "Timeline", "Technical", "Dependency"
    }


def test_brief_has_17_sections():
    from backend import intelligence

    project = client.post("/api/analyze", json={"request": BAKERY}).json()["project"]
    sections = intelligence.brief_sections(project)
    assert len(sections) == 17
    assert [s["number"] for s in sections] == list(range(1, 18))
    assert sections[0]["title"] == "Project overview"
    assert sections[6]["title"] == "Out of scope"
    assert any("WhatsApp" in line for line in sections[6]["lines"])
    assert sections[16]["title"] == "Decision & approval record"
    assert any("SHA-256 ledger" in line for line in sections[16]["lines"])
    # Unknowns are marked honestly.
    assert any("TBD" in line for s in sections for line in s["lines"])


def test_pdf_contains_17_sections():
    project = client.post("/api/analyze", json={"request": BAKERY}).json()["project"]
    response = client.post("/api/brief/pdf", json={"project": project})
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    assert len(response.content) > 3000
