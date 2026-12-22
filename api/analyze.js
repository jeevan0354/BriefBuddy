/* BriefBuddy Gemini agent — Vercel serverless function.
 *
 * Runs the six-agent requirement analysis with Google Gemini.
 * The API key lives ONLY in the GEMINI_API_KEY environment variable
 * (set it in the Vercel dashboard — never commit it to GitHub).
 * If the key is missing or Gemini fails, this returns 503 and the
 * frontend falls back to the built-in browser engine, so the site
 * never breaks for judges.
 */

"use strict";

const MODELS = [
  process.env.GEMINI_MODEL,
  "gemini-2.5-flash",
  "gemini-2.0-flash",
].filter(Boolean);

const SYSTEM_PROMPT = [
  "You are BriefBuddy, a hierarchical multi-agent system that turns vague client project requests into structured project briefs.",
  "Work as six specialised agents in sequence and merge their findings:",
  "1. Supervisor — coordinates the analysis and writes the summary.",
  "2. Requirements agent — extracts CONFIRMED requirements: concrete things the client explicitly asked for.",
  "3. Ambiguity agent — finds UNCLEAR requirements: vague wording (modern, fast, soon, simple, cheap, some, maybe, etc.) that needs a decision.",
  "4. Missing Info agent — finds MISSING decisions the client never mentioned (deadline, budget, platform, target users, accounts/login, payments, design/branding, integrations, content readiness, admin, notifications, hosting, maintenance). Only include ones relevant to this project.",
  "5. Tech Advisor — recommends a practical tech stack matched to the detected features.",
  "6. Evidence Auditor — every confirmed/unclear item must carry an evidence quote copied EXACTLY, character for character, from the client request. Missing items have empty evidence. Never invent facts the client did not state.",
  "For every unclear and missing item, write one clarification question with 3-4 short tappable answer options.",
  "Return ONLY valid JSON matching the requested schema. No markdown fences, no commentary.",
].join("\n");

const RESPONSE_SCHEMA = {
  type: "OBJECT",
  properties: {
    title: { type: "STRING" },
    summary: { type: "STRING" },
    features: { type: "ARRAY", items: { type: "STRING" } },
    requirements: {
      type: "ARRAY",
      items: {
        type: "OBJECT",
        properties: {
          id: { type: "STRING" },
          type: { type: "STRING", enum: ["confirmed", "unclear", "missing"] },
          title: { type: "STRING" },
          detail: { type: "STRING" },
          evidence: { type: "STRING" },
        },
        required: ["id", "type", "title", "detail", "evidence"],
      },
    },
    questions: {
      type: "ARRAY",
      items: {
        type: "OBJECT",
        properties: {
          id: { type: "STRING" },
          requirementId: { type: "STRING" },
          kind: { type: "STRING", enum: ["unclear", "missing"] },
          question: { type: "STRING" },
          options: { type: "ARRAY", items: { type: "STRING" } },
        },
        required: ["id", "requirementId", "kind", "question", "options"],
      },
    },
    tech: {
      type: "ARRAY",
      items: {
        type: "OBJECT",
        properties: {
          area: { type: "STRING" },
          choice: { type: "STRING" },
          reason: { type: "STRING" },
        },
        required: ["area", "choice", "reason"],
      },
    },
  },
  required: ["title", "summary", "features", "requirements", "questions", "tech"],
};

function str(value, max) {
  return String(value == null ? "" : value).trim().slice(0, max);
}

/* Normalise Gemini output into the exact shape the frontend expects,
   reassigning ids and dropping anything malformed or ungrounded. */
function normalize(raw, requestText) {
  const requirements = [];
  const idMap = {};
  const counters = { confirmed: 0, unclear: 0, missing: 0 };
  const prefix = { confirmed: "c", unclear: "u", missing: "m" };

  (Array.isArray(raw.requirements) ? raw.requirements : []).forEach((r) => {
    if (!r || !counters.hasOwnProperty(r.type)) return;
    if (requirements.length >= 36) return;
    const title = str(r.title, 140);
    if (!title) return;
    counters[r.type] += 1;
    const id = prefix[r.type] + counters[r.type];
    if (r.id) idMap[String(r.id)] = id;
    let evidence = str(r.evidence, 400);
    // Evidence Auditor: quotes must exist verbatim in the request.
    if (evidence && !requestText.includes(evidence)) evidence = "";
    if (r.type === "missing") evidence = "";
    requirements.push({
      id,
      type: r.type,
      status: "pending",
      title,
      detail: str(r.detail, 500) || title,
      evidence,
    });
  });

  if (!requirements.length) throw new Error("Gemini returned no requirements");

  const byId = {};
  requirements.forEach((r) => { byId[r.id] = r; });

  const questions = [];
  (Array.isArray(raw.questions) ? raw.questions : []).forEach((q) => {
    if (!q || questions.length >= 30) return;
    const requirementId = idMap[String(q.requirementId)] || String(q.requirementId || "");
    const req = byId[requirementId];
    if (!req || req.type === "confirmed") return;
    const question = str(q.question, 240);
    if (!question) return;
    const options = (Array.isArray(q.options) ? q.options : [])
      .map((o) => str(o, 80)).filter(Boolean).slice(0, 4);
    questions.push({
      id: "q" + (questions.length + 1),
      requirementId,
      kind: req.type,
      question,
      options: options.length ? options : ["Yes", "No", "Decide later"],
      answer: "",
    });
  });

  const tech = (Array.isArray(raw.tech) ? raw.tech : [])
    .filter((t) => t && str(t.area, 60) && str(t.choice, 120))
    .slice(0, 10)
    .map((t) => ({
      area: str(t.area, 60),
      choice: str(t.choice, 120),
      reason: str(t.reason, 240),
    }));

  return {
    title: str(raw.title, 80) || "Untitled project",
    summary: str(raw.summary, 900),
    features: (Array.isArray(raw.features) ? raw.features : [])
      .map((f) => str(f, 60)).filter(Boolean).slice(0, 12),
    requirements,
    questions,
    tech,
    counts: counters,
  };
}

async function callGemini(model, apiKey, requestText) {
  const url =
    "https://generativelanguage.googleapis.com/v1beta/models/" +
    encodeURIComponent(model) + ":generateContent";
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-goog-api-key": apiKey,
    },
    body: JSON.stringify({
      systemInstruction: { parts: [{ text: SYSTEM_PROMPT }] },
      contents: [{
        role: "user",
        parts: [{
          text:
            "Analyse this client project request with the six BriefBuddy agents.\n\n" +
            "CLIENT REQUEST:\n\"\"\"\n" + requestText + "\n\"\"\"",
        }],
      }],
      generationConfig: {
        temperature: 0.3,
        maxOutputTokens: 8192,
        responseMimeType: "application/json",
        responseSchema: RESPONSE_SCHEMA,
      },
    }),
  });

  if (!response.ok) {
    const err = new Error("Gemini API error " + response.status);
    err.status = response.status;
    throw err;
  }
  const data = await response.json();
  const text = (((data.candidates || [])[0] || {}).content || {}).parts
    ?.map((p) => p.text || "").join("");
  if (!text) throw new Error("Gemini returned an empty response");
  return JSON.parse(text);
}

module.exports = async function handler(req, res) {
  if (req.method !== "POST") {
    res.status(405).json({ error: "Method not allowed" });
    return;
  }

  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) {
    res.status(503).json({
      error: "Gemini agent is not configured (GEMINI_API_KEY missing)",
      fallback: true,
    });
    return;
  }

  let body = req.body;
  if (typeof body === "string") {
    try { body = JSON.parse(body); } catch { body = {}; }
  }
  const requestText = str(body && body.request, 8000);
  if (requestText.length < 20) {
    res.status(400).json({
      error: "Please paste a fuller client request (at least a couple of sentences) so there is something real to analyse.",
    });
    return;
  }

  let lastError = null;
  for (const model of MODELS) {
    try {
      const raw = await callGemini(model, apiKey, requestText);
      const result = normalize(raw, requestText);
      result.source = "gemini";
      result.model = model;
      res.status(200).json(result);
      return;
    } catch (err) {
      lastError = err;
      // Only try the next model if this one does not exist / is unavailable.
      if (err.status !== 404 && err.status !== 400) break;
    }
  }

  res.status(503).json({
    error: "Gemini agent unavailable: " + (lastError ? lastError.message : "unknown error"),
    fallback: true,
  });
};

/* Exported for tests. */
module.exports.normalize = normalize;
module.exports.SYSTEM_PROMPT = SYSTEM_PROMPT;
