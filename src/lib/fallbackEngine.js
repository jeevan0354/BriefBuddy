/**
 * BriefBuddy built-in analysis engine (offline fallback).
 *
 * Pure and deterministic: it only analyses text the user actually entered.
 * It is used when the FastAPI + LangGraph/Gemini
 * backend is unreachable, so the workflow always completes end to end.
 *
 * Returns the shared analysis contract:
 * { title, summary, features, requirements, questions, tech, counts,
 *   debate, dependencies, risk, source }
 */

import {
  assumedSlice,
  buildDebate,
  buildDependencies,
  countsOf,
  outOfScopeSlice,
  riskAssessment,
} from "@/lib/intelligence";

const FEATURES = [
  { key: "ecommerce", label: "Online store / e-commerce", re: /\b(shop|store|e-?commerce|cart|checkout|product catalog|sell online|online selling)\b/i },
  { key: "booking", label: "Bookings / appointments", re: /\b(book|booking|appointment|reservation|schedule|slot|calendar)\b/i },
  { key: "auth", label: "User accounts / login", re: /\b(login|log in|sign ?up|register|account|profile|authentication|otp|password)\b/i },
  { key: "payments", label: "Online payments", re: /\b(payment|pay online|upi|razorpay|stripe|checkout|invoice|subscription|billing)\b/i },
  { key: "dashboard", label: "Dashboard / admin panel", re: /\b(dashboard|admin|panel|analytics|reports?|statistics|charts?)\b/i },
  { key: "chat", label: "Chat / messaging", re: /\b(chat|messaging|message|whatsapp|support ticket|inbox)\b/i },
  { key: "ai", label: "AI features", re: /\b(ai|artificial intelligence|chatbot|recommendation|machine learning|smart search)\b/i },
  { key: "maps", label: "Maps / location", re: /\b(map|location|nearby|directions|gps|delivery tracking|track order)\b/i },
  { key: "notifications", label: "Notifications", re: /\b(notification|email alert|sms|push|reminder|alert)\b/i },
  { key: "cms", label: "Content / blog management", re: /\b(blog|cms|articles?|news|content management|gallery|portfolio)\b/i },
  { key: "search", label: "Search & filtering", re: /\b(search|filter|sort|browse|catalog|listing)\b/i },
  { key: "uploads", label: "File / image uploads", re: /\b(upload|image|photo|document|file|attachment)\b/i },
  { key: "mobile", label: "Mobile app", re: /\b(mobile app|android|ios|iphone|play store|app store|flutter|react native)\b/i },
  { key: "website", label: "Website", re: /\b(website|web ?site|web app|landing page|homepage|site)\b/i },
  { key: "realtime", label: "Real-time updates", re: /\b(real[- ]?time|live|instant|websocket|live tracking)\b/i },
  { key: "multilingual", label: "Multiple languages", re: /\b(language|hindi|kannada|tamil|telugu|multilingual|translation)\b/i },
];

const AMBIGUOUS = [
  { re: /\b(modern|attractive|beautiful|nice|stunning|premium|good[- ]looking)\b/i, term: "design quality",
    question: "What visual style should the design follow?",
    options: ["Minimal & clean", "Bold & colourful", "Premium / luxury", "Match an existing brand"] },
  { re: /\b(fast|quick|speedy|high performance)\b/i, term: "performance",
    question: "How fast does it need to feel, and on what devices?",
    options: ["Loads under 2s on mobile data", "Standard web performance is fine", "Must handle heavy traffic"] },
  { re: /\b(simple|easy|user[- ]friendly|intuitive)\b/i, term: "simplicity",
    question: "Who is the least technical user, and what must they do unaided?",
    options: ["First-time smartphone users", "Regular app users", "Trained staff only"] },
  { re: /\b(soon|asap|urgent|quickly|immediately)\b/i, term: "timeline",
    question: "What is the exact deadline?",
    options: ["Within 1 week", "Within 1 month", "Flexible — quality first"] },
  { re: /\b(some|many|few|several|lots of|a lot)\b/i, term: "quantity / scale",
    question: "Roughly how many — items, users, or records at launch?",
    options: ["Under 100", "100 – 1,000", "Over 1,000"] },
  { re: /\b(maybe|probably|possibly|if possible|might)\b/i, term: "optional vs required",
    question: "Is this a must-have for launch, or a later phase?",
    options: ["Must-have at launch", "Phase 2", "Drop it"] },
  { re: /\b(similar to|like|reference|inspired by)\b/i, term: "reference",
    question: "Which exact product/site is the reference, and what should be copied vs avoided?",
    options: ["I'll share links", "General style only", "No reference — original design"] },
  { re: /\b(secure|security|safe)\b/i, term: "security level",
    question: "What data must be protected, and are there compliance needs?",
    options: ["Basic login security", "Payments / sensitive data", "Compliance required (specify)"] },
  { re: /\b(cheap|affordable|budget[- ]friendly|low cost|inexpensive)\b/i, term: "budget",
    question: "What budget range should the solution fit?",
    options: ["Under ₹25,000", "₹25,000 – ₹1,00,000", "Over ₹1,00,000"] },
  { re: /\b(etc|and so on|and more|all features)\b/i, term: "open-ended scope",
    question: "Can we list the complete feature set now to lock scope?",
    options: ["Yes — list everything", "Core features first", "Decide during design"] },
  { re: /\b(best|top quality|world[- ]class|perfect)\b/i, term: "quality bar",
    question: "What does success look like — what will you measure?",
    options: ["More enquiries / sales", "Time saved for staff", "User satisfaction / ratings"] },
];

const MISSING_CHECKS = [
  { key: "deadline", label: "Deadline / launch date", re: /\b(deadline|launch|by \w+ \d|within \d|weeks?|months?|date|timeline|deliver by)\b/i,
    question: "When does this need to launch?", options: ["Within 1 week", "Within 1 month", "Flexible"] },
  { key: "budget", label: "Budget range", re: /(₹|rs\.?|inr|budget|\$\s?\d)/i,
    question: "What is the budget range?", options: ["Under ₹25,000", "₹25,000 – ₹1,00,000", "Over ₹1,00,000"] },
  { key: "platform", label: "Platform (web / Android / iOS)", re: /\b(website|web app|android|ios|mobile app|desktop|responsive)\b/i,
    question: "Which platforms must it run on?", options: ["Website only", "Website + Android", "Android + iOS app"] },
  { key: "users", label: "Target users & scale", re: /\b(users?|customers?|students?|staff|visitors?|audience|clients?)\b/i,
    question: "Who are the main users, and roughly how many?", options: ["Under 100 users", "100 – 1,000 users", "Over 1,000 users"] },
  { key: "auth", label: "Accounts / login", re: /\b(login|sign ?up|register|account|otp|password|guest)\b/i,
    question: "Do users need accounts, or is guest access enough?", options: ["Accounts with login", "Guest access only", "Admin login only"] },
  { key: "payments", label: "Payments", re: /\b(payment|upi|razorpay|stripe|pay|cash|invoice|billing)\b/i,
    question: "How will money change hands, if at all?", options: ["Online payments (UPI/cards)", "Cash / offline", "No payments"] },
  { key: "design", label: "Design / branding assets", re: /\b(logo|brand|colou?rs?|design|theme|figma|template)\b/i,
    question: "Do you have a logo, brand colours, or a design to follow?", options: ["Yes — will share assets", "No — design from scratch", "Use a clean template"] },
  { key: "integrations", label: "Third-party integrations", re: /\b(whatsapp|google|maps|instagram|api|integration|crm|excel|sheets|email service)\b/i,
    question: "Must it connect to any existing tools (WhatsApp, Google Sheets, CRM…)?", options: ["WhatsApp", "Google Sheets / Excel", "None"] },
  { key: "content", label: "Content & data readiness", re: /\b(content|photos?|images?|data|product list|menu|text|copy)\b/i,
    question: "Is the content (text, photos, product data) ready?", options: ["Ready to share", "Partially ready", "Needs to be created"] },
  { key: "admin", label: "Admin / who manages it", re: /\b(admin|manage|update|dashboard|panel|staff|owner)\b/i,
    question: "Who will update content and manage day-to-day data?", options: ["Owner, via admin panel", "Staff with roles", "Developer maintains it"] },
  { key: "notifications", label: "Notifications / communication", re: /\b(notification|email|sms|whatsapp|reminder|alert)\b/i,
    question: "How should users be notified (confirmations, reminders)?", options: ["WhatsApp", "Email", "SMS / push", "Not needed"] },
  { key: "hosting", label: "Domain & hosting", re: /\b(domain|hosting|server|deploy|vercel|aws|website address)\b/i,
    question: "Do you already have a domain and hosting?", options: ["Yes, both", "Domain only", "Neither — set it up"] },
  { key: "maintenance", label: "Maintenance & support", re: /\b(maintenance|support|updates?|amc|warranty)\b/i,
    question: "Who maintains it after launch?", options: ["Monthly support plan", "Fixes as needed", "Hand over fully"] },
];

const ACTION_RE =
  /\b(need|want|should|must|include|feature|page|login|payment|booking|dashboard|website|app|users?|admin|search|upload|notification|chat|map|cart|checkout|profile|report|form|gallery|menu|order|track|manage|display|show|allow|support|send|receive)\b/i;

export function splitSentences(text) {
  return String(text || "")
    .replace(/\r/g, "\n")
    .split(/\n+/)
    .flatMap((line) => line.match(/[^.!?]+[.!?]?/g) || [])
    .map((s) => s.trim().replace(/\s+/g, " "))
    .filter((s) => s.length >= 12);
}

function truncate(s, n) {
  const str = String(s || "").trim();
  return str.length <= n ? str : `${str.slice(0, n - 1).trim()}…`;
}

export function detectFeatures(text) {
  return FEATURES.filter((f) => f.re.test(text));
}

function makeTitle(text, features) {
  const first = splitSentences(text)[0] || text;
  const named = first.match(/\b(?:called|named)\s+([A-Z][\w&' -]{2,40})/);
  if (named) return truncate(named[1].trim(), 60);
  const own = text.match(/\bfor (?:my|our|the)\s+([a-z][a-z -]{2,28}?)(?:\.|,| and | with | to |$)/i);
  if (own && !/\b(website|app|project|users?|customers?)\b/i.test(own[1])) {
    const noun = own[1].trim();
    return truncate(`${noun.charAt(0).toUpperCase()}${noun.slice(1)} project`, 60);
  }
  if (features.length) return truncate(`${features[0].label} project`, 60);
  return truncate(first, 60) || "Untitled project";
}

/**
 * Tech recommendations matched to the detected features, on BriefBuddy's
 * stated stack: React + Vite + Tailwind CSS + shadcn/ui frontend, FastAPI
 * backend, LangGraph + Gemini agents, MongoDB, Redis, WebSockets and
 * ReportLab-generated PDFs.
 */
export function recommendTech(features) {
  const has = (k) => features.some((f) => f.key === k);
  const tech = [];

  tech.push({
    area: "Frontend",
    choice: "React.js + Vite + Tailwind CSS + shadcn/ui",
    reason: "Fast, component-based UI with accessible Radix primitives; deploys cleanly as a static build.",
  });
  if (has("mobile")) {
    tech.push({
      area: "Mobile",
      choice: "Responsive React web app first (PWA), React Native if app-store presence is required",
      reason: "One React skill set covers web and mobile; avoids app-store overhead until it is needed.",
    });
  }

  const needsBackend =
    has("auth") || has("payments") || has("dashboard") || has("booking") ||
    has("ecommerce") || has("chat") || has("ai") || has("uploads") || has("cms");
  tech.push({
    area: "Backend",
    choice: "Python FastAPI (REST + WebSockets)",
    reason: needsBackend
      ? "Async APIs for accounts, business logic and third-party integrations, with automatic OpenAPI docs."
      : "Lightweight FastAPI service for forms, content APIs and future features — no rewrite when scope grows.",
  });

  if (needsBackend || has("search") || has("notifications")) {
    tech.push({
      area: "Database",
      choice: "MongoDB",
      reason: "Flexible documents for users, orders/bookings and content that will evolve as requirements firm up.",
    });
  }
  if (has("realtime") || has("chat") || has("booking") || has("notifications") || has("dashboard")) {
    tech.push({
      area: "Cache / queues",
      choice: "Redis",
      reason: "Caching, rate limiting, background jobs and the pub/sub backbone for live updates.",
    });
  }
  if (has("realtime") || has("chat") || has("booking") || has("dashboard")) {
    tech.push({
      area: "Real-time",
      choice: "WebSockets (FastAPI + Redis pub/sub)",
      reason: "Live status, chat and slot availability pushed to the React UI without polling.",
    });
  }
  if (has("ai")) {
    tech.push({
      area: "AI agents",
      choice: "LangGraph multi-agent workflow + Gemini API",
      reason: "Specialised agents (supervisor, extraction, audit) orchestrated as a graph; keys stay server-side in FastAPI.",
    });
  }
  if (has("auth")) {
    tech.push({
      area: "Authentication",
      choice: "FastAPI + JWT sessions, OTP option",
      reason: "Secure login without hand-rolling password handling; OTP suits mobile-first users.",
    });
  }
  if (has("payments") || has("ecommerce")) {
    tech.push({
      area: "Payments",
      choice: "Razorpay (UPI/cards) or Stripe, verified via webhooks",
      reason: "Handles UPI, cards and server-side payment confirmation in FastAPI.",
    });
  }
  if (has("dashboard") || has("ecommerce") || has("booking") || has("payments")) {
    tech.push({
      area: "PDF documents",
      choice: "ReportLab (server-side PDF generation)",
      reason: "Invoices, reports and briefs generated as real PDFs from FastAPI, not browser printouts.",
    });
  }
  if (has("maps")) {
    tech.push({
      area: "Maps",
      choice: "Google Maps / Mapbox",
      reason: "Location, directions and tracking UI in the React frontend.",
    });
  }
  if (has("notifications") || has("booking")) {
    tech.push({
      area: "Notifications",
      choice: "WhatsApp Business API + email, queued via Redis",
      reason: "Confirmations and reminders where users actually read them, sent asynchronously.",
    });
  }
  if (has("uploads") || has("cms")) {
    tech.push({
      area: "Media / CMS",
      choice: "Cloudinary + MongoDB-backed content API",
      reason: "Image optimisation and non-developer content edits through the admin UI.",
    });
  }
  if (has("search")) {
    tech.push({
      area: "Search",
      choice: "MongoDB Atlas Search (or indexed queries to start)",
      reason: "Filtering and full-text search over the catalogue without extra infrastructure.",
    });
  }

  tech.push({
    area: "Hosting",
    choice: "Vercel (React frontend) + containerised FastAPI service",
    reason: "Git-based deploys and HTTPS for the frontend; the API scales independently.",
  });
  return tech;
}

export function analyzeRequest(rawText) {
  const text = String(rawText || "").trim();
  if (text.length < 20) {
    throw new Error(
      "Please paste a fuller client request (at least a couple of sentences) so there is something real to analyse."
    );
  }

  const sentences = splitSentences(text);
  const features = detectFeatures(text);
  const requirements = [];
  const questions = [];
  const seq = { c: 0, u: 0, m: 0, q: 0 };

  // Confirmed: concrete, actionable sentences, quoted verbatim as evidence.
  const seen = new Set();
  for (const s of sentences) {
    if (seq.c >= 12) break;
    if (!ACTION_RE.test(s)) continue;
    const key = s.toLowerCase().slice(0, 80);
    if (seen.has(key)) continue;
    seen.add(key);
    seq.c += 1;
    requirements.push({
      id: `c${seq.c}`,
      type: "confirmed",
      status: "pending",
      title: truncate(s.replace(/[.!?]+$/, ""), 96),
      detail: s,
      evidence: s,
    });
  }
  if (seq.c === 0 && sentences.length) {
    for (const s of sentences.slice(0, 6)) {
      seq.c += 1;
      requirements.push({
        id: `c${seq.c}`,
        type: "confirmed",
        status: "pending",
        title: truncate(s.replace(/[.!?]+$/, ""), 96),
        detail: s,
        evidence: s,
      });
    }
  }

  // Unclear: ambiguous wording, each with a clarification question.
  for (const rule of AMBIGUOUS) {
    const hit = sentences.find((s) => rule.re.test(s));
    if (!hit) continue;
    seq.u += 1;
    seq.q += 1;
    const req = {
      id: `u${seq.u}`,
      type: "unclear",
      status: "pending",
      title: `Clarify ${rule.term}: “${truncate(hit, 70)}”`,
      detail: `The request mentions ${rule.term} without specifics, which risks mismatched expectations.`,
      evidence: hit,
    };
    requirements.push(req);
    questions.push({
      id: `q${seq.q}`,
      requirementId: req.id,
      kind: "unclear",
      question: rule.question,
      options: [...rule.options],
      answer: "",
    });
  }

  // Missing: standard decisions absent from the text.
  for (const check of MISSING_CHECKS) {
    if (check.re.test(text)) continue;
    seq.m += 1;
    seq.q += 1;
    const req = {
      id: `m${seq.m}`,
      type: "missing",
      status: "pending",
      title: `${check.label} — not mentioned`,
      detail: `The request does not say anything about ${check.label.toLowerCase()}. Decide this before development starts.`,
      evidence: "",
    };
    requirements.push(req);
    questions.push({
      id: `q${seq.q}`,
      requirementId: req.id,
      kind: "missing",
      question: check.question,
      options: [...check.options],
      answer: "",
    });
  }

  // Assumed/Risky: implied-but-unverified needs (never auto-confirmed).
  const assumed = assumedSlice(text);
  for (const req of assumed.requirements) requirements.push(req);
  for (const q of assumed.questions) {
    seq.q += 1;
    questions.push({ ...q, id: `q${seq.q}` });
  }
  // Out of Scope: explicit exclusions/deferrals.
  for (const req of outOfScopeSlice(text)) requirements.push(req);

  const counts = countsOf(requirements);
  const featureLabels = features.map((f) => f.label);
  const summary =
    `Client request analysed into ${counts.confirmed} confirmed, ${counts.unclear} unclear, ` +
    `${counts.missing} missing, ${counts.assumed} assumed/risky and ${counts.out_of_scope} out-of-scope items.` +
    (featureLabels.length ? ` Detected scope: ${featureLabels.join(", ")}.` : "") +
    " Answer the clarification questions and approve requirements to lock the brief before development.";

  const tech = recommendTech(features);
  return {
    title: makeTitle(text, features),
    summary,
    features: featureLabels,
    requirements,
    questions,
    tech,
    counts,
    debate: buildDebate(requirements, questions, tech, featureLabels),
    dependencies: buildDependencies(requirements),
    risk: riskAssessment(requirements, questions, featureLabels),
    source: "built-in engine (offline fallback)",
  };
}
