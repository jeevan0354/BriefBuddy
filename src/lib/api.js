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
 *   requirements: [{ id, type: "confirmed|unclear|missing|assumed|out_of_scope", status: "pending",
 *                    title, detail, evidence }],
 *   questions: [{ id, requirementId, kind, question, options: [string], answer: "" }],
 *   tech: [{ area, choice, reason }],
 *   counts: { confirmed, unclear, missing }, source: string, model?: string }
 */

import { analyzeRequest as analyzeLocally } from "@/lib/fallbackEngine";
import { ApiError, apiFetch, authHeaders, downloadBlob, getGuestId, loadAuth, slugify } from "@/lib/http";
import {
  answerQuestion as answerLocally,
  scopeCreep as scopeCreepLocally,
  whatIf as whatIfLocally,
} from "@/lib/intelligence";

const ANALYZE_TIMEOUT_MS = 50_000;

function normalizeResult(result, fallbackSource) {
  if (!result || !Array.isArray(result.requirements) || result.requirements.length === 0) {
    throw new Error("Analysis returned no requirements");
  }
  const requirements = result.requirements.map((r, i) => ({
    id: String(r.id || `r${i + 1}`),
    type: [
      "confirmed", "unclear", "missing", "assumed", "out_of_scope",
      "contradictory", "suggested",
    ].includes(String(r.type || "").toLowerCase())
      ? String(r.type).toLowerCase()
      : "confirmed",
    status: r.status || "pending",
    reviewStatus:
      r.reviewStatus || r.review_status ||
      (r.status === "approved" ? "Approved" : r.status === "rejected" ? "Rejected" : "Pending"),
    title: String(r.title || "Untitled requirement"),
    detail: String(r.detail || ""),
    evidence: String(r.evidence || ""),
    ...(r.conflicts_with_evidence
      ? { conflicts_with_evidence: String(r.conflicts_with_evidence) } : {}),
    ...(r.source ? { source: String(r.source) } : {}),
    ...(r.version != null ? { version: r.version } : {}),
    ...(Array.isArray(r.versions) ? { versions: r.versions } : {}),
  }));
  const counts = {
    confirmed: requirements.filter((r) => r.type === "confirmed").length,
    unclear: requirements.filter((r) => r.type === "unclear").length,
    missing: requirements.filter((r) => r.type === "missing").length,
    assumed: requirements.filter((r) => r.type === "assumed").length,
    out_of_scope: requirements.filter((r) => r.type === "out_of_scope").length,
    contradictory: requirements.filter((r) => r.type === "contradictory").length,
    suggested: requirements.filter((r) => r.type === "suggested").length,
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
    counts: { ...counts, ...(result.counts || {}) },
    debate: result.debate && Array.isArray(result.debate.transcript) ? result.debate : null,
    dependencies:
      result.dependencies && Array.isArray(result.dependencies.edges)
        ? result.dependencies
        : null,
    risk: result.risk && typeof result.risk.readinessScore === "number" ? result.risk : null,
    source: String(result.source || fallbackSource),
    ...(result.source_type ? { source_type: String(result.source_type) } : {}),
    ...(result.llm ? { llm: result.llm } : {}),
    ...(result.model ? { model: String(result.model) } : {}),
    ...(result.fallback != null ? { fallback: Boolean(result.fallback) } : {}),
    ...(result.provider ? { provider: String(result.provider) } : {}),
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
      const auth = loadAuth();
      socket.send(JSON.stringify({
        request: text, guest_id: getGuestId(),
        ...(auth?.accessToken ? { access_token: auth.accessToken } : {}),
      }));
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
      headers: { "Content-Type": "application/json", ...authHeaders() },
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
        headers: { "Content-Type": "application/json", ...authHeaders() },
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
      headers: { "Content-Type": "application/json", ...authHeaders() },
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

async function postJson(path, payload, timeoutMs = 30_000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });
    if (!res.ok) throw new Error(`API unavailable (${res.status})`);
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

/** Conversational Q&A grounded in the brief (Gemini backend, local fallback). */
export async function askBrief(project, question) {
  try {
    const data = await postJson("/api/qa", { project, question });
    if (data && data.answer) return data;
    throw new Error("Empty Q&A response");
  } catch {
    const local = answerLocally(project, question);
    return { ...local, source: local.source || "built-in engine (offline fallback)" };
  }
}

/** Scope Creep Radar (backend, local fallback). */
export async function checkScopeCreep(project, message) {
  try {
    const data = await postJson("/api/scope-creep", { project, message }, 15_000);
    if (data && Array.isArray(data.flagged)) return data;
    throw new Error("Empty scope-creep response");
  } catch {
    const local = scopeCreepLocally(project.requirements, message);
    return { ...local, source: local.source || "built-in engine (offline fallback)" };
  }
}

/** What-If Simulator (backend, local fallback). */
export async function runWhatIf(project, selected) {
  try {
    const data = await postJson("/api/what-if", { project, selected }, 15_000);
    if (data && data.projected) return data;
    throw new Error("Empty what-if response");
  } catch {
    const local = whatIfLocally(project.requirements, project.questions, project.features, selected);
    return { ...local, source: local.source || "built-in engine (offline fallback)" };
  }
}

/* ------------------------------------------------------------------ *
 * Extended platform APIs (auth-adjacent systems built concurrently).
 * These THROW ApiError on failure — panels render a labelled
 * error/fallback state; nothing here fabricates a result. Every
 * payload is passed through untouched so its `source`/`model` fields
 * survive for Gemini-vs-fallback labelling in the UI.
 * ------------------------------------------------------------------ */

export async function getHealth() {
  return apiFetch("/api/health", { timeoutMs: 10_000 });
}

/**
 * AI chatbot turn (POST /api/chat). Throws ApiError on failure so the
 * widget can show an honest error + retry; the backend itself falls
 * back to a labelled deterministic answer when Gemini is unavailable.
 * History is bounded client-side to the last 12 turns (server enforces
 * the same bound). Auth/guest headers ride along via apiFetch.
 */
export async function sendChat({ message, history = [], project = null, view = "" }) {
  const data = await apiFetch("/api/chat", {
    method: "POST",
    body: {
      message,
      history: history.slice(-12).map((t) => ({
        role: t.role === "assistant" ? "assistant" : "user",
        content: String(t.content || "").slice(0, 1000),
      })),
      project: project || null,
      project_id: project?.id || null,
      view,
    },
    timeoutMs: 60_000,
  });
  if (!data || !data.answer) throw new Error("Empty chat response");
  return data;
}

/** Upload .txt/.md/.pdf/.docx for server-side text extraction. */
export async function ingestFile(file) {
  const form = new FormData();
  form.append("file", file);
  const data = await apiFetch("/api/ingest", {
    method: "POST",
    body: form,
    timeoutMs: 60_000,
  });
  const text = data?.text ?? data?.content ?? data?.extracted_text ?? "";
  if (!String(text).trim()) {
    throw new ApiError("The ingest service returned no readable text from that file.", 0, data);
  }
  return { ...data, text: String(text) };
}

/* Discovery — guided interview */
export function createDiscoverySession({ domain, analysis, project }) {
  return apiFetch("/api/discovery/sessions", {
    method: "POST",
    body: { domain, analysis, project },
    timeoutMs: 60_000,
  });
}

export function answerDiscoveryQuestion(sessionId, { question_id, answer }) {
  return apiFetch(`/api/discovery/sessions/${encodeURIComponent(sessionId)}/answer`, {
    method: "POST",
    body: { question_id, answer },
    timeoutMs: 60_000,
  });
}

/* Proposal — 24-section document */
export function generateProposal(project) {
  return apiFetch("/api/proposal/generate", {
    method: "POST",
    body: { project },
    timeoutMs: 90_000,
  });
}

export function saveProposal(proposal, project, humanApproval) {
  return apiFetch("/api/proposal", {
    method: "PUT",
    body: {
      project_id: project?.id,
      project,
      proposal,
      sections: (proposal?.sections || []).map((s) => ({
        key: s.key, title: s.title, content: s.content ?? s.body ?? "",
      })),
      ...(humanApproval ? { human_approval: humanApproval } : {}),
    },
    timeoutMs: 30_000,
  });
}

export function regenerateProposalSection({ project, proposal, section_key, section }) {
  return apiFetch("/api/proposal/section/regenerate", {
    method: "POST",
    body: {
      project, proposal,
      section: section_key || (typeof section === "string" ? section : section?.key),
      section_key: section_key || section?.key,
    },
    timeoutMs: 90_000,
  });
}

/* Boardroom — 7-agent review. REST is authoritative; the WebSocket is
 * attempted first for live progress with a short no-frame timeout so an
 * absent/different WS contract degrades to REST quickly. */
function boardroomViaWebSocket(project, onProgress) {
  return new Promise((resolve, reject) => {
    let settled = false;
    let sawFrame = false;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    let socket;
    try {
      socket = new WebSocket(`${protocol}//${window.location.host}/api/ws/boardroom`);
    } catch (err) {
      reject(err);
      return;
    }
    const finish = (fn, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(noFrameTimer);
      clearTimeout(hardTimer);
      try { socket.close(); } catch { /* already closed */ }
      fn(value);
    };
    const noFrameTimer = setTimeout(
      () => finish(reject, new Error("Boardroom stream sent no frames")),
      8_000
    );
    const hardTimer = setTimeout(
      () => finish(reject, new Error("Boardroom stream timed out")),
      90_000
    );
    socket.onopen = () => {
      const auth = loadAuth();
      socket.send(JSON.stringify({
        project, guest_id: getGuestId(),
        ...(auth?.accessToken ? { access_token: auth.accessToken } : {}),
      }));
    };
    socket.onmessage = (event) => {
      let msg;
      try { msg = JSON.parse(event.data); } catch { return; }
      sawFrame = true;
      clearTimeout(noFrameTimer);
      if (msg.type === "progress") {
        onProgress?.({
          agent: String(msg.agent || msg.node || ""),
          message: String(msg.message || msg.detail || msg.action || msg.phase || "Working…"),
        });
      } else if (msg.type === "result" && msg.result) {
        finish(resolve, msg.result);
      } else if (msg.type === "final" && msg.session) {
        finish(resolve, msg.session);
      } else if (msg.type === "error") {
        finish(reject, new Error(String(msg.error || "Boardroom failed")));
      } else if (Array.isArray(msg.agents)) {
        finish(resolve, msg); // bare session object
      }
    };
    socket.onerror = () => finish(reject, new Error("Boardroom stream unavailable"));
    socket.onclose = () => {
      if (!sawFrame) finish(reject, new Error("Boardroom stream closed immediately"));
    };
  });
}

export async function createBoardroomSession(project, onProgress) {
  try {
    return await boardroomViaWebSocket(project, onProgress);
  } catch {
    onProgress?.({ agent: "Boardroom", message: "Live stream unavailable — convening via API…" });
  }
  return apiFetch("/api/boardroom/sessions", {
    method: "POST",
    body: { project },
    timeoutMs: 90_000,
  });
}

/* Change intelligence */
export function changeImpact(payload) {
  return apiFetch("/api/change/impact", { method: "POST", body: payload, timeoutMs: 60_000 });
}
export function changeCompare(payload) {
  return apiFetch("/api/change/compare", { method: "POST", body: payload, timeoutMs: 60_000 });
}
export function changeDrift(payload) {
  return apiFetch("/api/change/drift", { method: "POST", body: payload, timeoutMs: 60_000 });
}

/* Quality */
export function generateQuality(project) {
  return apiFetch("/api/quality/generate", {
    method: "POST",
    body: { project },
    timeoutMs: 90_000,
  });
}

/* Reports */
export function downloadProposalPdf(project, proposal) {
  return downloadBlob(
    "/api/reports/proposal/pdf",
    { project, proposal },
    `${slugify(project?.title)}-proposal.pdf`
  );
}

export function downloadBoardroomPdf(project, boardroom) {
  return downloadBlob(
    "/api/reports/boardroom/pdf",
    { project, boardroom },
    `${slugify(project?.title)}-boardroom.pdf`
  );
}

/* Requirement review */
export const REVIEW_STATUSES = [
  "Pending", "Accepted", "Rejected", "Modified", "Deferred", "Approved",
];

export function reviewRequirement(projectId, requirementId, status) {
  return apiFetch(
    `/api/projects/${encodeURIComponent(projectId)}/requirements/${encodeURIComponent(requirementId)}/review`,
    { method: "POST", body: { status }, timeoutMs: 20_000 }
  );
}
