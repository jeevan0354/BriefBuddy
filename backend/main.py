"""BriefBuddy FastAPI application.

Routes (all under ``/api``)::

    GET    /api/health           service + integration status
    POST   /api/analyze          {request} -> {result, project}
    GET    /api/projects         {projects: [...]}
    GET    /api/projects/{id}    {project}
    PUT    /api/projects/{id}    upsert full project -> {project}
    DELETE /api/projects/{id}    {ok, deleted}
    POST   /api/ledger/verify    {ledger} -> {valid, checked, brokenAt}
    POST   /api/brief/pdf        {project} -> application/pdf
    WS     /api/ws/analyze       stream agent progress, then result

Analysis runs through the LangGraph multi-agent graph
(:mod:`backend.agents`): Gemini when configured, deterministic
fallback otherwise. Projects persist to MongoDB when configured
(in-memory otherwise); analyses are cached in Redis when configured.
Nothing here requires an env var — the workflow never breaks.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from . import __version__, agents, ledger as ledger_module, store
from .models import AnalyzeRequest, LedgerVerifyRequest, PdfRequest
from .pdf import generate_brief_pdf

MIN_REQUEST_CHARS = 20
MAX_REQUEST_CHARS = 8000
SHORT_REQUEST_ERROR = (
    "Please paste a fuller client request (at least a couple of "
    "sentences) so there is something real to analyse."
)

STACK = [
    "Python 3.12",
    "FastAPI",
    "LangGraph multi-agent workflow",
    "Google Gemini (structured JSON)",
    "MongoDB (project storage)",
    "Redis (analysis cache + progress pub/sub)",
    "WebSockets (live agent progress)",
    "SHA-256 hash-chained audit ledger",
    "ReportLab (PDF briefs)",
    "React + Vite + Tailwind CSS + shadcn/ui (frontend)",
]

app = FastAPI(
    title="BriefBuddy API",
    description=(
        "Turns vague client requests into structured project briefs "
        "with a LangGraph multi-agent workflow (Gemini + deterministic "
        "fallback), MongoDB storage, Redis caching, WebSocket progress, "
        "a SHA-256 audit ledger and ReportLab PDF export."
    ),
    version=__version__,
)

# Open CORS: judge/evaluator frontends may run on any origin. No cookies or
# credentials are used by this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _validate_request(raw: Any) -> tuple[str, str]:
    """Return (cleaned_request, error). Error is '' when valid."""
    text = str(raw or "").strip()[:MAX_REQUEST_CHARS]
    if len(text) < MIN_REQUEST_CHARS:
        return text, SHORT_REQUEST_ERROR
    return text, ""


def _build_project(request_text: str, analysis: dict[str, Any]) -> dict[str, Any]:
    """Create + persist a project from an analysis, with genesis ledger."""
    now = _now_iso()
    counts = analysis.get("counts") or {}
    project_ledger: list[dict[str, Any]] = []
    ledger_module.make_entry(
        project_ledger,
        "analysis",
        (
            f"Analysed client request into {counts.get('confirmed', 0)} confirmed, "
            f"{counts.get('unclear', 0)} unclear and {counts.get('missing', 0)} "
            f"missing items via {analysis.get('source') or 'BriefBuddy agents'}."
        ),
    )
    project: dict[str, Any] = {
        "id": uuid.uuid4().hex[:16],
        "title": analysis.get("title") or "Untitled project",
        "request": request_text,
        "summary": analysis.get("summary") or "",
        "features": analysis.get("features") or [],
        "requirements": analysis.get("requirements") or [],
        "questions": analysis.get("questions") or [],
        "tech": analysis.get("tech") or [],
        "counts": counts,
        "source": analysis.get("source") or "",
        "ledger": project_ledger,
        "createdAt": now,
        "updatedAt": now,
    }
    if analysis.get("model"):
        project["model"] = analysis["model"]
    return store.save_project(project)


# --------------------------------------------------------------------- health


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "BriefBuddy API",
        "version": __version__,
        "stack": STACK,
        "integrations": store.status(),
    }


# -------------------------------------------------------------------- analyze


@app.post("/api/analyze")
async def analyze(body: AnalyzeRequest):
    """Analyse a client request.

    Response shape: ``{result: <analysis>, project: <saved project>}``
    where the analysis is ``{title, summary, features, requirements,
    questions, tech, counts, source, model?}`` and the project carries
    the same fields plus ``id``, ``request``, ``ledger`` (genesis
    analysis entry), ``createdAt`` and ``updatedAt``.
    """
    request_text, error = _validate_request(body.request)
    if error:
        return JSONResponse(status_code=400, content={"error": error})

    analysis = store.get_cached_analysis(request_text)
    if analysis is None:
        analysis = await agents.run_analysis(request_text)
        store.cache_analysis(request_text, analysis)
    project = _build_project(request_text, analysis)
    return {"result": analysis, "project": project}


# ------------------------------------------------------------------- projects


@app.get("/api/projects")
async def list_projects() -> dict[str, Any]:
    return {"projects": store.list_projects()}


@app.get("/api/projects/{project_id}")
async def get_project(project_id: str):
    project = store.get_project(project_id)
    if project is None:
        return JSONResponse(status_code=404, content={"error": "Project not found"})
    return {"project": project}


@app.put("/api/projects/{project_id}")
async def upsert_project(project_id: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        return JSONResponse(status_code=400, content={"error": "Project must be a JSON object"})
    # Accept either the project itself or {project: {...}}.
    project = body.get("project") if isinstance(body.get("project"), dict) else body
    project = dict(project)
    existing = store.get_project(project_id) or {}
    project["id"] = project_id
    project.setdefault("createdAt", existing.get("createdAt") or _now_iso())
    project["updatedAt"] = _now_iso()
    saved = store.save_project(project)
    return {"project": saved}


@app.delete("/api/projects/{project_id}")
async def delete_project(project_id: str):
    if not store.delete_project(project_id):
        return JSONResponse(status_code=404, content={"error": "Project not found"})
    return {"ok": True, "deleted": project_id}


# --------------------------------------------------------------------- ledger


@app.post("/api/ledger/verify")
async def verify_ledger(body: LedgerVerifyRequest) -> dict[str, Any]:
    return ledger_module.verify_ledger(body.ledger)


# ------------------------------------------------------------------------ pdf


@app.post("/api/brief/pdf")
async def brief_pdf(body: PdfRequest):
    if not body.project:
        return JSONResponse(status_code=400, content={"error": "A project is required"})
    pdf_bytes = generate_brief_pdf(body.project)
    title = str(body.project.get("title") or "briefbuddy-brief")
    safe_name = "".join(
        ch if ch.isalnum() or ch in "-_" else "-" for ch in title.lower()
    ).strip("-") or "briefbuddy-brief"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}-brief.pdf"'
        },
    )


# ------------------------------------------------------------------ websocket


@app.websocket("/api/ws/analyze")
async def ws_analyze(websocket: WebSocket) -> None:
    """Stream per-agent progress, then the final {result, project}.

    Client sends one message: ``{"request": "<client request>"}``.
    Server sends ``{"type": "progress", "agent": <node>, "message": …}``
    per LangGraph node, then ``{"type": "result", "result": …,
    "project": …}`` — or ``{"type": "error", "error": …}``.
    """
    await websocket.accept()
    try:
        payload = await websocket.receive_json()
        request_text, error = _validate_request(
            payload.get("request") if isinstance(payload, dict) else ""
        )
        if error:
            await websocket.send_json({"type": "error", "error": error})
            await websocket.close()
            return

        cached = store.get_cached_analysis(request_text)
        if cached is not None:
            for node in agents.NODE_MESSAGES:
                event = {
                    "type": "progress",
                    "agent": node,
                    "message": agents.NODE_MESSAGES[node],
                }
                store.publish_progress(event)
                await websocket.send_json(event)
            analysis = cached
        else:
            state: dict[str, Any] = {}
            async for node, update in agents.stream_analysis(request_text):
                state.update(update)
                event = {
                    "type": "progress",
                    "agent": node,
                    "message": agents.NODE_MESSAGES.get(node, f"{node} finished"),
                }
                store.publish_progress(event)
                await websocket.send_json(event)
            analysis = agents.result_from_state(state)
            store.cache_analysis(request_text, analysis)

        project = _build_project(request_text, analysis)
        await websocket.send_json(
            {"type": "result", "result": analysis, "project": project}
        )
        await websocket.close()
    except WebSocketDisconnect:
        return
    except Exception as exc:  # never leave the client hanging
        try:
            await websocket.send_json(
                {"type": "error", "error": f"Analysis failed: {exc.__class__.__name__}"}
            )
            await websocket.close()
        except Exception:
            return
