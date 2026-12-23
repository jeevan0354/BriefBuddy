/**
 * BriefBuddy decision-intelligence layer (frontend mirror of
 * backend/intelligence.py). Pure deterministic logic so every advanced
 * feature — Assumed/Risky + Out of Scope categories, Agent Debate
 * Arena, Dependency & Provenance, Risk & Readiness, What-If Simulator,
 * Scope Creep Radar, grounded Q&A and the 17-section brief — works
 * with or without the backend/Gemini.
 */

export const CATEGORIES = ["confirmed", "unclear", "missing", "assumed", "out_of_scope", "contradictory", "suggested"];

export const CATEGORY_LABELS = {
  confirmed: "Confirmed",
  unclear: "Unclear",
  missing: "Missing",
  assumed: "Assumed / Risky",
  out_of_scope: "Out of Scope",
  contradictory: "Contradictory",
  suggested: "Suggested",
  approved: "Approved",
  rejected: "Rejected",
  all: "All",
};

const STOPWORDS = new Set(
  "the a an and or to of for with should must need needs want wants we i it is are be on in our my this that also please can will have has not no by at from as if so do does what how when".split(" ")
);

export function splitSentences(text) {
  return String(text || "")
    .replace(/\r/g, "\n")
    .split(/\n+/)
    .flatMap((line) => line.match(/[^.!?]+[.!?]?/g) || [])
    .map((s) => s.trim().replace(/\s+/g, " "))
    .filter((s) => s.length >= 12);
}

export function tokens(text) {
  return new Set(
    (String(text || "").toLowerCase().match(/[a-z0-9]+/g) || []).filter(
      (t) => t.length > 2 && !STOPWORDS.has(t)
    )
  );
}

const truncate = (s, n) => {
  const str = String(s || "").trim();
  return str.length <= n ? str : `${str.slice(0, n - 1).trim()}…`;
};

const byType = (reqs, kind) => reqs.filter((r) => r.type === kind);

export function countsOf(requirements) {
  const counts = {};
  for (const kind of CATEGORIES) counts[kind] = byType(requirements, kind).length;
  return counts;
}

// ------------------------------------------------- assumed / out of scope

const ASSUMPTION_RULES = [
  { re: /\b(payment|pay|upi|checkout|razorpay|stripe|billing)\b/i,
    title: "Assumed: refunds, invoices & payment-failure handling",
    detail: "Payments are mentioned, so refunds, invoices/receipts, taxes and failed-payment retries are implied — but the client never stated them. Confirm before building; do not treat as confirmed scope.",
    question: "Should refunds, invoices and failed-payment handling be in scope?" },
  { re: /\b(order|ordering|cart|shop|store|e-?commerce)\b/i,
    title: "Assumed: order management, stock & delivery rules",
    detail: "Ordering implies stock/inventory, order status tracking and delivery/pickup rules, none of which were specified.",
    question: "Who manages stock and order status, and what are the delivery/pickup rules?" },
  { re: /\b(login|sign ?up|register|account|profile|otp|password)\b/i,
    title: "Assumed: password reset, roles & account recovery",
    detail: "Accounts imply password/OTP recovery, user roles and permissions — implied, not stated.",
    question: "What user roles exist, and how do users recover access?" },
  { re: /\b(book|booking|appointment|reservation|slot|schedule)\b/i,
    title: "Assumed: cancellation, rescheduling & reminders",
    detail: "Bookings imply cancellation/reschedule policy, no-show handling and reminders — none specified.",
    question: "What is the cancellation/reschedule policy, and are reminders needed?" },
  { re: /\b(dashboard|admin|panel|analytics|reports?)\b/i,
    title: "Assumed: admin roles, permissions & audit trail",
    detail: "An admin/dashboard implies role-based permissions and an audit trail of who changed what — implied, not stated.",
    question: "Which admin roles exist, and must admin actions be audited?" },
  { re: /\b(chat|messaging|whatsapp|support ticket|inbox)\b/i,
    title: "Assumed: chat moderation, history & response ownership",
    detail: "Messaging implies moderation, message history/retention and who replies — none specified.",
    question: "Who answers messages, and how long is history kept?" },
  { re: /\b(upload|image|photo|document|file|attachment)\b/i,
    title: "Assumed: upload limits, storage & file validation",
    detail: "Uploads imply size/type limits, storage costs and virus/content validation — implied, not stated.",
    question: "What file types/sizes are allowed, and where are they stored?" },
  { re: /\b(website|web ?site|landing page|homepage)\b/i,
    title: "Assumed: SEO, analytics & mobile responsiveness",
    detail: "A website implies search visibility, analytics and mobile responsiveness — usually expected, never stated.",
    question: "Are SEO, analytics and mobile-first design expected at launch?" },
  { re: /\b(notification|email|sms|push|reminder|alert)\b/i,
    title: "Assumed: notification opt-in & delivery costs",
    detail: "Notifications imply user opt-in/consent and per-message costs (SMS/WhatsApp) — implied, not stated.",
    question: "How do users opt in, and who pays per-message costs?" },
  { re: /\b(menu|catalog|catalogue|product list|listing|gallery)\b/i,
    title: "Assumed: catalogue updates, pricing & availability",
    detail: "A menu/catalogue implies someone updates items, prices and availability — ownership not stated.",
    question: "Who updates the catalogue, and how often do prices/availability change?" },
];

const OUT_OF_SCOPE_RE =
  /\b(later|phase\s*2|future|eventually|down the line|not now|not needed|no need|don't need|do not need|without|exclude|excluded|skip|defer|deferred|next version|v2|after launch|not required|isn't required)\b/i;

export function assumedSlice(text) {
  const sentences = splitSentences(text);
  const requirements = [];
  const questions = [];
  for (const rule of ASSUMPTION_RULES) {
    const hit = sentences.find((s) => rule.re.test(s));
    if (!hit) continue;
    const reqId = `a${requirements.length + 1}`;
    requirements.push({
      id: reqId, type: "assumed", status: "pending",
      title: rule.title, detail: rule.detail, evidence: hit,
    });
    questions.push({
      id: `q${questions.length + 1}`, requirementId: reqId, kind: "assumed",
      question: rule.question,
      options: ["Confirm — in scope", "Reject — out of scope", "Decide later"],
      answer: "",
    });
    if (requirements.length >= 8) break;
  }
  return { requirements, questions };
}

export function outOfScopeSlice(text) {
  const requirements = [];
  const seen = new Set();
  for (const sentence of splitSentences(text)) {
    if (!OUT_OF_SCOPE_RE.test(sentence)) continue;
    const key = sentence.toLowerCase().slice(0, 80);
    if (seen.has(key)) continue;
    seen.add(key);
    requirements.push({
      id: `o${requirements.length + 1}`, type: "out_of_scope", status: "pending",
      title: `Out of scope / deferred: “${truncate(sentence, 70)}”`,
      detail: "The client explicitly deferred or excluded this. Keep it out of the launch baseline; re-adding it later is scope change, not a fix.",
      evidence: sentence,
    });
    if (requirements.length >= 8) break;
  }
  return requirements;
}

// ------------------------------------------------------------------- debate

export function buildDebate(requirements, questions, tech, features) {
  const counts = countsOf(requirements);
  const confirmed = byType(requirements, "confirmed");
  const unclear = byType(requirements, "unclear");
  const missing = byType(requirements, "missing");
  const assumed = byType(requirements, "assumed");
  const out = byType(requirements, "out_of_scope");
  const contradictory = byType(requirements, "contradictory");
  const suggested = byType(requirements, "suggested");
  const transcript = [];
  const add = (stage, agent, message, ids = []) =>
    transcript.push({ stage, agent, message, requirementIds: ids });

  add("proposer", "Requirements",
    `I extracted ${counts.confirmed} confirmed requirement(s) with verbatim evidence` +
      (confirmed.length ? `, starting with “${truncate(confirmed[0].title, 80)}”.` : "."),
    confirmed.slice(0, 5).map((r) => r.id));
  if (tech.length) {
    add("proposer", "Tech Advisor",
      `Proposed stack: ${tech.slice(0, 3).map((t) => t.choice).join("; ")}. Matched to detected scope: ${features.join(", ") || "general web project"}.`);
  }
  const hot = missing.filter((r) => /payment|admin|account|login|notification|budget|deadline/i.test(r.title));
  for (const req of (hot.length ? hot : missing).slice(0, 3)) {
    add("challenge", "Missing Info",
      `Challenge to Tech Advisor: “${truncate(req.title, 80)}” is undecided. Building the proposed stack before this is answered risks rework — it must become a client question, not an assumption.`,
      [req.id]);
  }
  for (const req of unclear.slice(0, 2)) {
    add("challenge", "Ambiguity",
      `Challenge to Requirements: “${truncate(req.title, 80)}” is stated but unmeasurable. It cannot enter the baseline until the client picks a concrete option.`,
      [req.id]);
  }
  for (const req of assumed.slice(0, 2)) {
    add("challenge", "Evidence Auditor",
      `“${truncate(req.title, 80)}” is implied, not stated. It stays Assumed/Risky — never upgraded to Confirmed without human approval.`,
      [req.id]);
  }
  if (out.length) {
    add("challenge", "Supervisor",
      `${counts.out_of_scope} item(s) were explicitly deferred/excluded by the client. They are recorded as Out of Scope so re-adding them later is visible scope change.`,
      out.slice(0, 5).map((r) => r.id));
  }
  add("rebuttal", "Tech Advisor",
    "Accepted: undecided items become clarification questions, assumptions stay labelled, and the stack recommendation is conditional on those answers. No silent invention.");
  add("rebuttal", "Supervisor",
    `Revision: baseline = ${counts.confirmed} confirmed; ${questions.length} question(s) issued for ${counts.unclear} unclear + ${counts.missing} missing + ${counts.assumed} assumed item(s).`);
  const dissent = [
    ...assumed.slice(0, 4).map((r) => `Unresolved assumption: ${r.title}`),
    ...unclear.slice(0, 4).map((r) => `Unresolved ambiguity: ${r.title}`),
  ];
  const verdict =
    `Auditor verdict: ${counts.confirmed} confirmed with evidence, ${counts.unclear} unclear, ` +
    `${counts.missing} missing, ${counts.assumed} assumed/risky, ${counts.out_of_scope} out of scope. ` +
    "Only evidence-backed items reach the baseline; dissent is recorded below.";
  add("verdict", "Evidence Auditor", verdict);
  return { transcript, verdict, dissent, source: "deterministic debate from agent findings" };
}

// ------------------------------------------------------------- dependencies

const CONCEPTS = [
  ["accounts", /\b(login|account|sign ?up|register|otp|password|user)\b/i],
  ["roles", /\b(role|permission|admin|staff|owner)\b/i],
  ["admin", /\b(admin|dashboard|panel|manage|reports?)\b/i],
  ["catalogue", /\b(menu|catalog|catalogue|product|listing|gallery|item)\b/i],
  ["cart", /\b(cart|checkout|order|ordering)\b/i],
  ["payments", /\b(payment|pay|upi|checkout|invoice|billing|refund)\b/i],
  ["orders", /\b(order|booking|appointment|reservation)\b/i],
  ["notifications", /\b(notification|email|sms|whatsapp|reminder|alert)\b/i],
  ["content", /\b(content|photo|image|blog|page|text)\b/i],
  ["search", /\b(search|filter|browse|sort)\b/i],
];

const CONCEPT_EDGES = [
  ["admin", "accounts", "depends-on", "Admin access needs accounts to sign in"],
  ["admin", "roles", "depends-on", "Admin powers need role/permission rules"],
  ["roles", "accounts", "depends-on", "Roles attach to user accounts"],
  ["cart", "catalogue", "depends-on", "Cart/checkout needs a catalogue to buy from"],
  ["payments", "cart", "depends-on", "Payments settle a cart/order total"],
  ["payments", "orders", "depends-on", "Payment confirmation updates order state"],
  ["orders", "notifications", "depends-on", "Order/booking changes trigger notifications"],
  ["orders", "accounts", "depends-on", "Order history and tracking need accounts (or guest rules)"],
  ["search", "catalogue", "depends-on", "Search/filter runs over the catalogue"],
  ["content", "admin", "depends-on", "Someone must manage content via admin"],
  ["notifications", "accounts", "depends-on", "Notifications need a reachable user identity/contact"],
];

export function buildDependencies(requirements) {
  const nodes = requirements.map((req) => ({
    id: req.id, title: req.title, type: req.type,
    orphan: ["confirmed", "unclear", "assumed", "out_of_scope"].includes(req.type) &&
      !String(req.evidence || "").trim(),
    evidence: req.evidence || "",
  }));
  const firstByConcept = {};
  for (const req of requirements) {
    if (req.type === "out_of_scope") continue;
    const text = `${req.title} ${req.detail || ""} ${req.evidence || ""}`;
    for (const [name, re] of CONCEPTS) {
      if (re.test(text) && !firstByConcept[name]) firstByConcept[name] = req.id;
    }
  }
  const edges = [];
  const seen = new Set();
  const addEdge = (fromId, toId, kind, reason) => {
    if (!fromId || !toId || fromId === toId || edges.length >= 40) return;
    const key = `${fromId}|${toId}|${kind}`;
    if (seen.has(key)) return;
    seen.add(key);
    edges.push({ fromId, toId, kind, reason });
  };
  for (const [frm, to, kind, reason] of CONCEPT_EDGES) {
    addEdge(firstByConcept[frm], firstByConcept[to], kind, reason);
  }
  const confirmed = byType(requirements, "confirmed");
  for (const req of requirements) {
    if (["unclear", "assumed"].includes(req.type) && req.evidence) {
      const conf = confirmed.find((c) => c.evidence && c.evidence === req.evidence);
      if (conf) addEdge(req.id, conf.id, "derived-from",
        "Derived from the same client sentence as this confirmed item");
    }
  }
  const textAll = requirements.map((r) => `${r.title} ${r.evidence || ""}`).join(" ");
  if (/\bguest\b/i.test(textAll) && /\b(login|sign ?up|account)\b/i.test(textAll)) {
    const guest = requirements.find((r) => /guest/i.test(`${r.title} ${r.evidence || ""}`));
    const login = requirements.find((r) => /login|account/i.test(r.title));
    if (guest && login) addEdge(guest.id, login.id, "conflicts-with",
      "Guest access conflicts with mandatory accounts — decide one model");
  }
  for (const outReq of byType(requirements, "out_of_scope")) {
    const outTokens = tokens(outReq.evidence);
    const conf = confirmed.find((c) => {
      const overlap = [...outTokens].filter((t) => tokens(`${c.title} ${c.evidence || ""}`).has(t));
      return overlap.length >= 3;
    });
    if (conf) addEdge(outReq.id, conf.id, "conflicts-with",
      "Deferred/excluded item overlaps confirmed scope — check the baseline");
  }
  return { nodes, edges, orphans: nodes.filter((n) => n.orphan).map((n) => n.id) };
}

/** Ripple effect: everything that (transitively) depends on a requirement. */
export function rippleDependents(dependencies, requirementId) {
  const dependents = new Set();
  const queue = [requirementId];
  while (queue.length) {
    const current = queue.shift();
    for (const edge of dependencies.edges || []) {
      if (edge.toId === current && edge.kind === "depends-on" && !dependents.has(edge.fromId)) {
        dependents.add(edge.fromId);
        queue.push(edge.fromId);
      }
    }
  }
  return [...dependents];
}

// --------------------------------------------------------------------- risk

export function riskAssessment(requirements, questions, features) {
  const counts = countsOf(requirements);
  const answered = questions.filter((q) => String(q.answer || "").trim()).length;
  const approved = requirements.filter((r) => r.status === "approved").length;
  let readiness = 100 - counts.unclear * 3 - counts.missing * 2 - counts.assumed * 3
    - Math.round(Math.max(0, questions.length - answered) * 0.5)
    + Math.min(15, approved * 2 + answered);
  readiness = Math.max(5, Math.min(98, readiness));
  const complexityPoints = features.length * 2 + counts.confirmed + counts.assumed * 2;
  const complexity = complexityPoints <= 10 ? "Low" : complexityPoints <= 22 ? "Medium" : "High";
  const titles = requirements.map((r) => r.title).join(" ").toLowerCase();
  const risks = [];
  const risk = (area, level, detail) => risks.push({ area, level, detail });
  if (counts.unclear >= 3) risk("Scope", "High", `${counts.unclear} unclear items — vague wording will become rework if not clarified.`);
  else if (counts.unclear) risk("Scope", "Medium", `${counts.unclear} unclear item(s) need concrete decisions.`);
  if (counts.assumed) risk("Scope", counts.assumed >= 4 ? "High" : "Medium",
    `${counts.assumed} assumed/risky item(s) are implied but unapproved — classic scope-creep source.`);
  if (/deadline|timeline/.test(titles)) risk("Timeline", "High", "Deadline is missing or vague ('soon') — no credible delivery date can be promised yet.");
  if (/budget/.test(titles)) risk("Timeline", "Medium", "Budget is undecided — stack/hosting choices cannot be locked.");
  if (/payment|upi|checkout/.test(titles)) risk("Technical", "Medium", "Payments add gateway, webhook, refund and compliance work beyond the happy path.");
  if (/whatsapp|integration|third-party|maps|api/.test(titles)) risk("Dependency", "Medium", "Third-party integrations (WhatsApp/maps/APIs) depend on external approval, keys and per-use costs.");
  if (counts.missing >= 6) risk("Dependency", "High", `${counts.missing} missing decisions — content, hosting, admin and maintenance ownership are open.`);
  else if (counts.missing) risk("Dependency", "Medium", `${counts.missing} missing decision(s) still open.`);
  if (!risks.length) risk("Scope", "Low", "Brief is unusually complete; remaining risk is mainly execution.");
  return {
    readinessScore: readiness, complexity, complexityPoints, risks: risks.slice(0, 6),
    caveat: "Indicative only — scores are derived from unclear/missing/assumed counts and detected features, not a cost or timeline guarantee.",
  };
}

// ------------------------------------------------------------------ what-if

export const WHAT_IF_OPTIONS = [
  { key: "add_payments", label: "Add online payments (UPI/cards)", scope: 3, complexity: 4, risk: 3,
    dependencies: ["Payment gateway + webhooks", "Refunds/invoices", "Order state machine"] },
  { key: "add_mobile", label: "Add Android + iOS mobile app", scope: 4, complexity: 6, risk: 4,
    dependencies: ["App-store accounts & review", "Push notifications", "API versioning"] },
  { key: "add_multilingual", label: "Add multi-language support", scope: 2, complexity: 3, risk: 2,
    dependencies: ["Translation of all content", "Locale-aware UI", "Content ownership per language"] },
  { key: "add_ai_chat", label: "Add AI chat assistant", scope: 3, complexity: 5, risk: 4,
    dependencies: ["LLM API keys & cost", "Guardrails/evidence checks", "Fallback when AI is down"] },
  { key: "add_notifications", label: "Add WhatsApp/email notifications", scope: 2, complexity: 3, risk: 2,
    dependencies: ["WhatsApp Business approval", "Opt-in consent", "Per-message cost"] },
  { key: "add_admin", label: "Add admin dashboard", scope: 3, complexity: 4, risk: 2,
    dependencies: ["Admin accounts & roles", "Audit trail", "Data management screens"] },
  { key: "drop_admin", label: "Drop admin dashboard", scope: -3, complexity: -3, risk: 1,
    dependencies: ["Content updates fall back to the developer", "Slower day-to-day changes"] },
  { key: "drop_accounts", label: "Drop user accounts (guest only)", scope: -2, complexity: -3, risk: 2,
    dependencies: ["No order history/personalisation", "Guest checkout rules needed"] },
];

export function whatIf(requirements, questions, features, selectedKeys) {
  const baseRisk = riskAssessment(requirements, questions, features);
  const baselineScope = requirements.filter(
    (r) => ["confirmed", "assumed"].includes(r.type) && r.status !== "rejected"
  ).length;
  const chosen = WHAT_IF_OPTIONS.filter((o) => (selectedKeys || []).includes(o.key));
  const scopeDelta = chosen.reduce((n, o) => n + o.scope, 0);
  const complexityDelta = chosen.reduce((n, o) => n + o.complexity, 0);
  const riskDelta = chosen.reduce((n, o) => n + o.risk, 0);
  const projectedPoints = Math.max(0, baseRisk.complexityPoints + complexityDelta);
  return {
    options: WHAT_IF_OPTIONS,
    selected: chosen.map((o) => o.key),
    baseline: { scopeItems: baselineScope, complexity: baseRisk.complexity,
      complexityPoints: baseRisk.complexityPoints, readinessScore: baseRisk.readinessScore },
    projected: { scopeItems: Math.max(0, baselineScope + scopeDelta),
      complexity: projectedPoints <= 10 ? "Low" : projectedPoints <= 22 ? "Medium" : "High",
      complexityPoints: projectedPoints,
      readinessScore: Math.max(5, Math.min(98, baseRisk.readinessScore - riskDelta * 2 - Math.max(0, scopeDelta))) },
    deltas: { scope: scopeDelta, complexity: complexityDelta, risk: riskDelta },
    newDependencies: chosen.flatMap((o) => o.dependencies),
    caveat: baseRisk.caveat,
  };
}

// ------------------------------------------------------------ scope creep

export function scopeCreep(requirements, message) {
  const baseline = requirements.filter(
    (r) => r.status !== "rejected" && (r.status === "approved" || r.type === "confirmed")
  );
  const deferred = byType(requirements, "out_of_scope");
  const covered = [];
  const flagged = [];
  for (const sentence of splitSentences(message)) {
    const sTokens = tokens(sentence);
    if (!sTokens.size) continue;
    let best = null;
    let bestOverlap = 0;
    for (const req of baseline) {
      const rTokens = tokens(`${req.title} ${req.detail || ""} ${req.evidence || ""}`);
      if (!rTokens.size) continue;
      const overlap = [...sTokens].filter((t) => rTokens.has(t)).length /
        Math.max(1, Math.min(sTokens.size, rTokens.size));
      if (overlap > bestOverlap) { best = req; bestOverlap = overlap; }
    }
    const deferredHit = deferred.find(
      (r) => [...sTokens].filter((t) => tokens(r.evidence).has(t)).length >= 3
    );
    if (deferredHit) {
      flagged.push({ text: sentence, verdict: "previously-deferred",
        reason: "This was explicitly deferred/out of scope in the original brief — re-adding it is a scope change.",
        matchedRequirementId: deferredHit.id });
    } else if (best && bestOverlap >= 0.3) {
      covered.push({ text: sentence, verdict: "already-covered",
        reason: `Matches baseline item “${truncate(best.title, 70)}”.`,
        matchedRequirementId: best.id });
    } else {
      flagged.push({ text: sentence, verdict: "out-of-baseline",
        reason: "No matching approved/confirmed requirement — treat as new scope: estimate, approve, then add.",
        matchedRequirementId: null });
    }
  }
  return { covered, flagged, baselineItems: baseline.length,
    summary: `${flagged.length} out-of-baseline addition(s), ${covered.length} already covered.` };
}

// ---------------------------------------------------------------------- Q&A

export function answerQuestion(project, question) {
  const requirements = project.requirements || [];
  const questions = project.questions || [];
  const qTokens = tokens(question);
  const scored = requirements
    .map((req) => ({
      score: [...qTokens].filter((t) =>
        tokens(`${req.title} ${req.detail || ""} ${req.evidence || ""}`).has(t)).length,
      req,
    }))
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score);
  const top = scored.slice(0, 4).map((x) => x.req);
  const citations = top.map((r) => ({
    requirementId: r.id, title: r.title, type: r.type, evidence: r.evidence || "",
  }));
  const answers = {};
  for (const q of questions) if (q.answer) answers[q.requirementId] = q.answer;
  if (!top.length) {
    const openQs = questions.filter((q) => !q.answer).slice(0, 3).map((q) => q.question);
    let answer =
      "The analysed brief does not cover that yet — nothing in the confirmed, unclear, missing, assumed or out-of-scope items matches your question. Treat it as an open decision, not an agreed requirement.";
    if (openQs.length) answer += ` Related open questions: ${openQs.join("; ")}`;
    return { answer, citations: [], source: "grounded retrieval (no match)" };
  }
  const parts = top.map((req) => {
    let line = `[${req.type}] ${req.title}`;
    if (answers[req.id]) line += ` — client answered: ${answers[req.id]}`;
    if (req.evidence) line += ` (evidence: “${truncate(req.evidence, 140)}”)`;
    return line;
  });
  let answer = `Based on the analysed brief:\n${parts.map((p) => `• ${p}`).join("\n")}`;
  if (top.some((r) => ["unclear", "missing", "assumed"].includes(r.type))) {
    answer += "\nNote: items marked unclear/missing/assumed are not agreed scope yet — they need a client answer or approval first.";
  }
  return { answer, citations, source: "grounded retrieval over requirements + evidence" };
}

// ---------------------------------------------------------- 17-section brief

export const BRIEF_SECTION_TITLES = [
  "Project overview", "Goals & objectives", "Target users / personas",
  "Confirmed requirements", "Unclear items & open questions",
  "Missing requirements", "Out of scope", "User roles & permissions",
  "Core user flows", "Feature list (prioritised)",
  "Technical recommendations", "Architecture overview",
  "Dependencies & integrations", "Risks & mitigations",
  "Assumptions log", "Acceptance criteria / checklist",
  "Decision & approval record",
];

function reqLines(items, answers = {}) {
  const lines = [];
  for (const req of items) {
    let line = req.title;
    if (req.status && req.status !== "pending") line += ` (${req.status})`;
    lines.push(line);
    if (answers[req.id]) lines.push(`  Client answer: ${answers[req.id]}`);
    if (req.evidence) lines.push(`  Evidence: “${req.evidence}”`);
    if (req.conflicts_with_evidence) lines.push(`  Conflicting evidence: “${req.conflicts_with_evidence}”`);
  }
  return lines.length ? lines : ["None recorded."];
}

export function briefSections(project) {
  const requirements = project.requirements || [];
  const questions = project.questions || [];
  const tech = project.tech || [];
  const features = project.features || [];
  const ledger = project.ledger || [];
  const answers = {};
  for (const q of questions) if (String(q.answer || "").trim()) answers[q.requirementId] = q.answer;
  const confirmed = byType(requirements, "confirmed").filter((r) => r.status !== "rejected");
  const unclear = byType(requirements, "unclear");
  const missing = byType(requirements, "missing");
  const assumed = byType(requirements, "assumed");
  const out = byType(requirements, "out_of_scope");
  const contradictory = byType(requirements, "contradictory");
  const suggested = byType(requirements, "suggested");
  const risk = project.risk && project.risk.risks
    ? project.risk : riskAssessment(requirements, questions, features);
  const deps = project.dependencies && project.dependencies.edges
    ? project.dependencies : buildDependencies(requirements);
  const byId = Object.fromEntries(requirements.map((r) => [r.id, r]));
  const blob = requirements.map((r) => `${r.title} ${r.evidence || ""}`).join(" ").toLowerCase();
  const usersAnswer = Object.entries(answers).find(
    ([id]) => /user/i.test(byId[id]?.title || "")
  )?.[1];

  const sections = [];
  sections.push([
    project.summary || "TBD — summary pending analysis.",
    ...(features.length ? [`Detected scope: ${features.join(", ")}`] : []),
    ...(project.request ? [`Original client request: “${project.request}”`] : []),
  ]);
  sections.push(features.length
    ? features.map((f) => `Deliver: ${f}`)
    : ["TBD — goals to confirm with the client."]);
  sections.push(usersAnswer
    ? [usersAnswer]
    : ["TBD — target users/personas not yet confirmed (see open questions)."]);
  sections.push(reqLines(confirmed, answers));
  const openLines = unclear.length ? reqLines(unclear, answers) : [];
  if (contradictory.length) {
    openLines.push("Contradictory items (conflicting client statements — resolve before build):");
    openLines.push(...reqLines(contradictory, answers));
  }
  if (!openLines.length) openLines.push("None recorded.");
  for (const q of questions) {
    if (!String(q.answer || "").trim()) openLines.push(`Open question: ${q.question}`);
  }
  sections.push(openLines);
  sections.push(reqLines(missing, answers));
  sections.push(out.length ? reqLines(out)
    : ["Nothing explicitly excluded yet — confirm exclusions with the client."]);
  const roleLines = [];
  if (/login|account|sign ?up/.test(blob)) roleLines.push("Registered users — account-based access (exact permissions TBD).");
  if (/admin|dashboard|staff|owner/.test(blob)) roleLines.push("Admin/owner — manages content, orders/bookings and settings (role split TBD).");
  if (/guest/.test(blob)) roleLines.push("Guests — limited access without an account (boundaries TBD).");
  sections.push(roleLines.length ? roleLines : ["TBD — roles & permissions not yet decided."]);
  const flowLines = [];
  if (/order|cart|checkout|shop|store|menu|catalog/.test(blob)) flowLines.push("Browse catalogue/menu → add to cart → checkout → pay → order confirmation.");
  if (/book|appointment|reservation|slot/.test(blob)) flowLines.push("Choose service/slot → enter details → confirm booking → reminder.");
  if (/login|account|sign ?up/.test(blob)) flowLines.push("Sign up / log in → use personalised features → manage profile.");
  if (/admin|dashboard/.test(blob)) flowLines.push("Admin logs in → reviews orders/bookings → updates content/prices.");
  sections.push(flowLines.length ? flowLines : ["TBD — core flows to map once scope is confirmed."]);
  const featureLines = [
    ...confirmed.slice(0, 10).map((r) => `Must: ${r.title}`),
    ...assumed.slice(0, 5).map((r) => `Should (assumed, needs approval): ${r.title}`),
    ...unclear.slice(0, 5).map((r) => `Could (unclear, needs decision): ${r.title}`),
    ...suggested.slice(0, 5).map((r) => `Suggested by BriefBuddy (not client scope, adopt explicitly): ${r.title}`),
    ...contradictory.slice(0, 5).map((r) => `Blocked (contradictory, resolve first): ${r.title}`),
  ];
  sections.push(featureLines.length ? featureLines : ["TBD — no confirmed features yet."]);
  sections.push(tech.length
    ? tech.map((t) => `${t.area}: ${t.choice} — ${t.reason}`)
    : ["TBD — tech recommendations pending."]);
  sections.push([
    "React + Vite + Tailwind CSS + shadcn/ui frontend; Python FastAPI backend; LangGraph multi-agent workflow with Google Gemini; MongoDB for project data; Redis for caching/coordination; WebSockets for real-time updates; SHA-256 hash-chained decision ledger; ReportLab PDF generation.",
    ...(tech.length ? [`Project-specific: ${tech.slice(0, 4).map((t) => t.choice).join("; ")}`] : []),
  ]);
  const depLines = (deps.edges || []).map((edge) =>
    `${byId[edge.fromId]?.title || edge.fromId} —${edge.kind}→ ${byId[edge.toId]?.title || edge.toId}: ${edge.reason}`);
  if (deps.orphans?.length) {
    depLines.push(`Orphan requirements (no evidence): ${deps.orphans.join(", ")} — verify or remove.`);
  }
  sections.push(depLines.length ? depLines : ["No dependencies detected yet — TBD after clarification."]);
  sections.push([
    `Readiness score: ${risk.readinessScore}/100 · Complexity: ${risk.complexity}`,
    ...(risk.risks || []).map((r) => `[${r.area} · ${r.level}] ${r.detail}`),
    risk.caveat || "",
  ]);
  const assumptionLines = assumed.length ? reqLines(assumed, answers) : [];
  if (suggested.length) {
    assumptionLines.push("Suggested items (BriefBuddy proposals, not agreed scope):");
    assumptionLines.push(...reqLines(suggested, answers));
  }
  sections.push(assumptionLines.length ? assumptionLines
    : ["No assumptions logged — implied needs will appear here for approval."]);
  sections.push([
    ...confirmed.map((r) => `☐ ${r.title}`),
    ...questions.filter((q) => String(q.answer || "").trim())
      .map((q) => `☐ Answered: ${q.question} → ${q.answer}`),
    "☐ Client sign-off on this brief before development starts.",
  ]);
  const decisionLines = requirements
    .filter((r) => ["approved", "rejected"].includes(r.status))
    .map((r) => `${r.status[0].toUpperCase()}${r.status.slice(1)}: ${r.title}`);
  if (ledger.length) {
    decisionLines.push(
      `SHA-256 ledger: ${ledger.length} entr${ledger.length === 1 ? "y" : "ies"}, latest hash ${ledger[ledger.length - 1].hash}`);
    for (const e of ledger) decisionLines.push(`#${e.index} ${e.action} — ${e.detail}`);
  }
  sections.push(decisionLines.length ? decisionLines
    : ["No approvals recorded yet — decisions will be logged here."]);

  return BRIEF_SECTION_TITLES.map((title, i) => ({
    number: i + 1, title, lines: sections[i],
  }));
}
