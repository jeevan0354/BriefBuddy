/**
 * BriefBuddy API client.
 *
 * Analysis tries, in order:
 *   1. WebSocket  ws(s)://<host>/api/ws/analyze  — live per-agent progress
 *      from the FastAPI + LangGraph/Gemini backend.
 *   2. REST       POST /api/analyze              — same result, no progress.
 *   3. Built-in deterministic engine             — offline fallback so the
 *      workflow always completes (source: "built-in engine (offline fallback)").
 *
 * Wire contract (analysis result):
 * { title, summary, features: [string],
 *   requirements: [{ id, type: "confirmed|unclear|missing", status: "pending",
 *                    title, detail, evidence }],
 *   questions: [{ id, requirementId, kind, question, options: [string], answer: "" }],
 *   tech: [{ area, choice, reason }],
 *   counts: { confirmed, unclear, missing }, source: string, model?: string }
 */

import { analyzeRequest as analyzeLocally } from "@/lib/fallbackEngine";

const ANALYZE_TIMEOUT_MS = 50_000;

function normalizeResult(result, fallbackSource) {
  if (!result || !Array.isArray(result.requirements) || result.requirements.length === 0) {
    throw new Error("Analysis returned no requirements");
  }
  const requirements = result.requirements.map((r, i) => ({
    id: String(r.id || `r${i + 1}`),
    type: ["confirmed", "unclear", "missing"].includes(r.type) ? r.type : "confirmed",
    status: r.status || "pending",
    title: String(r.title || "Untitled requirement"),
    detail: String(r.detail || ""),
    evidence: String(r.evidence || ""),
  }));
  const counts = {
    confirmed: requirements.filter((r) => r.type === "confirmed").length,
    unclear: requirements.filter((r) => r.type === "unclear").length,
    missing: requirements.filter((r) => r.type === "missing").length,
  };
  return {
    title: String(result.title || "Untitled project"),
    summary: String(result.summary || ""),
    features: Array.isArray(result.features) ? result.features.map(String) : [],
    requirements,
    questions: (Array.isArray(result.questions) ? result.questions : []).map((q, i) => ({
      id: String(q.id || `q${i + 1}`),
      requirementId: String(q.requirementId || ""),
      kind: q.kind || "unclear",
      question: String(q.question || ""),
      options: Array.isArray(q.options) ? q.options.map(String) : [],
      answer: String(q.answer || ""),
    })),
    tech: (Array.isArray(result.tech) ? result.tech : []).map((t) => ({
      area: String(t.area || ""),
      choice: String(t.choice || ""),
      reason: String(t.reason || ""),
    })),
    counts: result.counts || counts,
    source: String(result.source || fallbackSource),
    ...(result.model ? { model: String(result.model) } : {}),
  };
}

function analyzeViaWebSocket(text, onProgress) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    let socket;
    try {
      socket = new WebSocket(`${protocol}//${window.location.host}/api/ws/analyze`);
    } catch (err) {
      reject(err);
      return;
    }

    const finish = (fn, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      try {
        socket.close();
      } catch {
        /* already closed */
      }
      fn(value);
    };

    const timer = setTimeout(
      () => finish(reject, new Error("WebSocket analysis timed out")),
      ANALYZE_TIMEOUT_MS
    );

    socket.onopen = () => {
      socket.send(JSON.stringify({ request: text }));
    };
    socket.onmessage = (event) => {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return; // ignore non-JSON frames
      }
      if (msg.type === "progress") {
        if (onProgress) {
          onProgress({ agent: String(msg.agent || ""), message: String(msg.message || "") });
        }
      } else if (msg.type === "result") {
        try {
          finish(resolve, normalizeResult(msg.result, "Gemini agents (LangGraph)"));
        } catch (err) {
          finish(reject, err);
        }
      } else if (msg.type === "error") {
        finish(reject, new Error(String(msg.error || "Analysis failed")));
      }
    };
    socket.onerror = () => finish(reject, new Error("WebSocket connection failed"));
    socket.onclose = () => finish(reject, new Error("WebSocket closed before a result arrived"));
  });
}

async function analyzeViaHttp(text) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ANALYZE_TIMEOUT_MS);
  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request: text }),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(`Analysis API unavailable (${res.status})`);
    const data = await res.json();
    // Backend returns { result, project }; tolerate a bare result too.
    return normalizeResult(data && data.result ? data.result : data, "Gemini agents (LangGraph)");
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Analyse a client request. `onProgress({ agent, message })` fires for each
 * agent progress event streamed over the WebSocket (when available).
 */
export async function analyzeRequest(text, onProgress) {
  try {
    return await analyzeViaWebSocket(text, onProgress);
  } catch {
    /* fall through to REST */
  }
  try {
    if (onProgress) {
      onProgress({ agent: "Supervisor", message: "Live stream unavailable — analysing via API…" });
    }
    return await analyzeViaHttp(text);
  } catch {
    /* fall through to the built-in engine */
  }
  if (onProgress) {
    onProgress({
      agent: "Supervisor",
      message: "Backend unreachable — running the built-in analysis engine…",
    });
  }
  const result = analyzeLocally(text);
  return { ...result, source: "built-in engine (offline fallback)" };
}

/** Best-effort remote persistence (MongoDB via FastAPI). Never throws. */
export async function saveProjectRemote(project) {
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8_000);
    try {
      await fetch(`/api/projects/${encodeURIComponent(project.id)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(project),
        signal: controller.signal,
      });
    } finally {
      clearTimeout(timer);
    }
  } catch {
    /* localStorage remains the source of truth in the browser */
  }
}

function filenameFromDisposition(header) {
  if (!header) return null;
  const match = header.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
  return match ? decodeURIComponent(match[1]) : null;
}

/**
 * Download the brief as a ReportLab-generated PDF from the backend.
 * Throws on any failure so the UI can fall back to the print dialog.
 */
export async function downloadPdf(project) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30_000);
  let res;
  try {
    res = await fetch("/api/brief/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project }),
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) throw new Error(`PDF service unavailable (${res.status})`);

  const blob = await res.blob();
  if (!blob.size) throw new Error("PDF service returned an empty file");
  const slug =
    String(project.title || "project")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "project";
  const filename =
    filenameFromDisposition(res.headers.get("Content-Disposition")) || `${slug}-brief.pdf`;

  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
