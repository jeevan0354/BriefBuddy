/**
 * Source labelling for AI output.
 *
 * Gemini is BriefBuddy's intelligence layer, but every system also has a
 * deterministic fallback. The UI must label which one produced each output
 * and must NEVER present fallback output as Gemini. Classification is
 * conservative: "Gemini" is only claimed when the API explicitly reports a
 * Gemini source/model with no fallback marker; anything unreported is
 * labelled "source not reported", not guessed.
 */

const FALLBACK_RE = /fallback|deterministic|built-?in|offline|rule[- ]based|heuristic|local engine/i;
const GEMINI_RE = /gemini/i;

/** Pull a source descriptor out of any API payload shape. */
export function extractSource(payload) {
  if (!payload || typeof payload !== "object") return {};
  const nested =
    payload.meta && typeof payload.meta === "object" ? payload.meta
    : payload.llm && typeof payload.llm === "object" && !Array.isArray(payload.llm) ? payload.llm
    : {};
  return {
    source:
      payload.source || payload.generated_by || payload.generatedBy ||
      payload.engine || payload.provider || nested.source || nested.provider || "",
    model: payload.model || nested.model || "",
    fallback:
      payload.fallback === true || payload.is_fallback === true ||
      payload.used_fallback === true || nested.fallback === true,
  };
}

/**
 * Classify a payload (or raw source string) as
 * { kind: "gemini" | "fallback" | "unknown", label, detail }.
 */
export function classifySource(payload) {
  const { source, model, fallback } =
    typeof payload === "string" ? { source: payload, model: "", fallback: false }
    : extractSource(payload);
  const text = `${source} ${model}`.trim();

  if (/human/i.test(text)) {
    return { kind: "human", label: "Human edit", detail: text };
  }
  if (fallback || FALLBACK_RE.test(text)) {
    return {
      kind: "fallback",
      label: "Deterministic fallback",
      detail: text || "Rule-based engine (no live Gemini call)",
    };
  }
  if (GEMINI_RE.test(text)) {
    return {
      kind: "gemini",
      label: model && GEMINI_RE.test(model) ? `Gemini · ${model}` : "Gemini",
      detail: text,
    };
  }
  if (text) {
    return { kind: "unknown", label: text, detail: text };
  }
  return {
    kind: "unknown",
    label: "Source not reported",
    detail: "The API did not report whether Gemini or the fallback produced this.",
  };
}

/**
 * Derive Gemini availability from a /api/health payload.
 * Returns { state: "live" | "off" | "unknown", label }.
 * Only an explicit truthy/configured/connected Gemini integration counts
 * as live; silence is reported as unknown, never as live.
 */
export function geminiStatusFromHealth(health) {
  if (!health || typeof health !== "object") {
    return { state: "unknown", label: "Backend status unknown" };
  }
  const integrations =
    health.integrations && typeof health.integrations === "object"
      ? health.integrations
      : health;
  let found = false;
  let live = false;
  const visit = (key, value) => {
    if (/gemini/i.test(key)) {
      found = true;
      if (value === true) live = true;
      else if (typeof value === "string" && /^(true|ok|live|active|configured|connected|ready|enabled|available)$/i.test(value.trim())) live = true;
      else if (value && typeof value === "object") {
        const flags = [value.configured, value.connected, value.ok, value.available, value.enabled, value.active];
        if (flags.some((f) => f === true)) live = true;
        if (typeof value.status === "string" && /ok|live|active|configured|connected|ready|enabled|available/i.test(value.status)) live = true;
      }
    }
    if (value && typeof value === "object" && !Array.isArray(value)) {
      for (const [k, v] of Object.entries(value)) visit(k, v);
    }
  };
  for (const [k, v] of Object.entries(integrations)) visit(k, v);

  if (live) return { state: "live", label: "Gemini live" };
  if (found) return { state: "off", label: "Gemini not configured — deterministic fallback" };
  return { state: "unknown", label: "Gemini status not reported by API" };
}
