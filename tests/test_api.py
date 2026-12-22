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
    assert integrations["redis"] == {"configured": False, "connected": False}


def test_analyze_fallback_without_gemini_key():
    response = client.post("/api/analyze", json={"request": REQUEST})
    assert response.status_code == 200
    body = response.json()
    result, project = body["result"], body["project"]

    types = {req["type"] for req in result["requirements"]}
    assert types == {"confirmed", "unclear", "missing"}
    assert result["counts"]["confirmed"] >= 1
    assert result["counts"]["unclear"] >= 1
    assert result["counts"]["missing"] >= 1
    assert result["questions"], "clarification questions expected"
    assert all(q["answer"] == "" for q in result["questions"])
    assert result["tech"], "tech recommendations expected"
    assert "built-in engine" in result["source"]
    assert "LangGraph" in result["source"]

    # Evidence quotes must be verbatim; missing items have none.
    for req in result["requirements"]:
        if req["type"] == "missing":
            assert req["evidence"] == ""
        elif req["evidence"]:
            assert req["evidence"] in REQUEST

    # Project carries the genesis ledger entry and round-trips.
    assert project["id"]
    assert project["request"] == REQUEST
    assert len(project["ledger"]) == 1
    assert project["ledger"][0]["action"] == "analysis"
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
    assert result["counts"] == {"confirmed": 2, "unclear": 1, "missing": 1}

    by_id = {req["id"]: req for req in result["requirements"]}
    assert by_id["c1"]["evidence"] == "online ordering and UPI payments"
    # Evidence Auditor blanks the invented quote.
    assert by_id["c2"]["evidence"] == ""
    assert by_id["m1"]["evidence"] == ""

    # Questions relinked to final ids.
    assert {q["requirementId"] for q in result["questions"]} == {"u1", "m1"}
    assert [q["id"] for q in result["questions"]] == ["q1", "q2"]
    assert result["tech"][0]["choice"].startswith("React + Vite")


def test_ledger_verify_valid_and_tamper_detected():
    project = client.post("/api/analyze", json={"request": REQUEST}).json()["project"]
    ledger = project["ledger"]

    ok = client.post("/api/ledger/verify", json={"ledger": ledger})
    assert ok.status_code == 200
    assert ok.json() == {"valid": True, "checked": 1, "brokenAt": -1}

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
