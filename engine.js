/* BriefBuddy built-in analysis engine.
   Pure, deterministic, dependency-free. Runs in the browser and in Node (for tests).
   No external APIs, no keys, no prefilled data: it only analyses text the user enters. */
(function (global) {
  "use strict";

  var FEATURES = [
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
    { key: "multilingual", label: "Multiple languages", re: /\b(language|hindi|kannada|tamil|telugu|multilingual|translation)\b/i }
  ];

  var AMBIGUOUS = [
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
      options: ["More enquiries / sales", "Time saved for staff", "User satisfaction / ratings"] }
  ];

  var MISSING_CHECKS = [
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
      question: "Who maintains it after launch?", options: ["Monthly support plan", "Fixes as needed", "Hand over fully"] }
  ];

  function splitSentences(text) {
    return String(text || "")
      .replace(/\r/g, "\n")
      .split(/\n+/)
      .flatMap(function (line) { return line.match(/[^.!?]+[.!?]?/g) || []; })
      .map(function (s) { return s.trim().replace(/\s+/g, " "); })
      .filter(function (s) { return s.length >= 12; });
  }

  function truncate(s, n) {
    s = String(s || "").trim();
    return s.length <= n ? s : s.slice(0, n - 1).trim() + "…";
  }

  function detectFeatures(text) {
    return FEATURES.filter(function (f) { return f.re.test(text); });
  }

  var ACTION_RE = /\b(need|want|should|must|include|feature|page|login|payment|booking|dashboard|website|app|users?|admin|search|upload|notification|chat|map|cart|checkout|profile|report|form|gallery|menu|order|track|manage|display|show|allow|support|send|receive)\b/i;

  function analyzeRequest(rawText) {
    var text = String(rawText || "").trim();
    if (text.length < 20) {
      throw new Error("Please paste a fuller client request (at least a couple of sentences) so there is something real to analyse.");
    }
    var sentences = splitSentences(text);
    var features = detectFeatures(text);
    var requirements = [];
    var questions = [];
    var seq = { c: 0, u: 0, m: 0, q: 0 };

    // Confirmed: concrete, actionable sentences, quoted as evidence.
    var seen = {};
    sentences.forEach(function (s) {
      if (requirements.filter(function (r) { return r.type === "confirmed"; }).length >= 12) return;
      if (!ACTION_RE.test(s)) return;
      var key = s.toLowerCase().slice(0, 80);
      if (seen[key]) return;
      seen[key] = true;
      seq.c += 1;
      requirements.push({
        id: "c" + seq.c, type: "confirmed", status: "pending",
        title: truncate(s.replace(/[.!?]+$/, ""), 96),
        detail: s, evidence: s
      });
    });
    if (seq.c === 0 && sentences.length) {
      sentences.slice(0, 6).forEach(function (s) {
        seq.c += 1;
        requirements.push({ id: "c" + seq.c, type: "confirmed", status: "pending",
          title: truncate(s.replace(/[.!?]+$/, ""), 96), detail: s, evidence: s });
      });
    }

    // Unclear: ambiguous wording, each with a clarification question.
    AMBIGUOUS.forEach(function (rule) {
      var hit = sentences.filter(function (s) { return rule.re.test(s); })[0];
      if (!hit) return;
      seq.u += 1; seq.q += 1;
      var req = { id: "u" + seq.u, type: "unclear", status: "pending",
        title: "Clarify " + rule.term + ": “" + truncate(hit, 70) + "”",
        detail: "The request mentions " + rule.term + " without specifics, which risks mismatched expectations.",
        evidence: hit };
      requirements.push(req);
      questions.push({ id: "q" + seq.q, requirementId: req.id, kind: "unclear",
        question: rule.question, options: rule.options.slice(), answer: "" });
    });

    // Missing: standard decisions absent from the text.
    MISSING_CHECKS.forEach(function (check) {
      if (check.re.test(text)) return;
      seq.m += 1; seq.q += 1;
      var req = { id: "m" + seq.m, type: "missing", status: "pending",
        title: check.label + " — not mentioned",
        detail: "The request does not say anything about " + check.label.toLowerCase() + ". Decide this before development starts.",
        evidence: "" };
      requirements.push(req);
      questions.push({ id: "q" + seq.q, requirementId: req.id, kind: "missing",
        question: check.question, options: check.options.slice(), answer: "" });
    });

    var tech = recommendTech(features, text);
    var counts = {
      confirmed: requirements.filter(function (r) { return r.type === "confirmed"; }).length,
      unclear: requirements.filter(function (r) { return r.type === "unclear"; }).length,
      missing: requirements.filter(function (r) { return r.type === "missing"; }).length
    };
    var featureLabels = features.map(function (f) { return f.label; });
    var summary = "Client request analysed into " + counts.confirmed + " confirmed, " +
      counts.unclear + " unclear and " + counts.missing + " missing items." +
      (featureLabels.length ? " Detected scope: " + featureLabels.join(", ") + "." : "") +
      " Answer the clarification questions and approve requirements to lock the brief before development.";

    return {
      title: makeTitle(text, features),
      summary: summary,
      features: featureLabels,
      requirements: requirements,
      questions: questions,
      tech: tech,
      counts: counts
    };
  }

  function makeTitle(text, features) {
    var first = splitSentences(text)[0] || text;
    var m = first.match(/\b(?:called|named)\s+([A-Z][\w&' -]{2,40})/);
    if (m) return truncate(m[1].trim(), 60);
    var own = text.match(/\bfor (?:my|our|the)\s+([a-z][a-z -]{2,28}?)(?:\.|,| and | with | to |$)/i);
    if (own && !/\b(website|app|project|users?|customers?)\b/i.test(own[1])) {
      var noun = own[1].trim();
      return truncate(noun.charAt(0).toUpperCase() + noun.slice(1) + " project", 60);
    }
    if (features.length) return truncate(features[0].label + " project", 60);
    return truncate(first, 60) || "Untitled project";
  }

  function recommendTech(features, text) {
    var has = function (k) { return features.some(function (f) { return f.key === k; }); };
    var tech = [];
    if (has("mobile") && !has("website")) {
      tech.push({ area: "Mobile app", choice: "Flutter or React Native", reason: "One codebase for Android + iOS, faster hackathon-to-production path." });
    } else {
      tech.push({ area: "Frontend", choice: "React + Vite + Tailwind CSS", reason: "Fast, component-based UI; deploys cleanly to Vercel." });
      if (has("mobile")) tech.push({ area: "Mobile", choice: "Responsive web first, PWA next", reason: "Covers phones without app-store overhead; wrap later if needed." });
    }
    if (has("auth") || has("payments") || has("dashboard") || has("booking") || has("ecommerce") || has("chat")) {
      tech.push({ area: "Backend", choice: "Node.js (Express) or Python (FastAPI)", reason: "Needed for accounts, business logic and third-party APIs." });
      tech.push({ area: "Database", choice: "PostgreSQL (Supabase/Neon)", reason: "Relational data for users, orders/bookings and reports; managed hosting." });
    } else {
      tech.push({ area: "Backend", choice: "Static site + form service (e.g. Formspree)", reason: "No accounts or transactions detected — keep it simple and cheap." });
    }
    if (has("auth")) tech.push({ area: "Authentication", choice: "Auth.js / Clerk with OTP option", reason: "Secure login without hand-rolling password handling." });
    if (has("payments") || has("ecommerce")) tech.push({ area: "Payments", choice: "Razorpay (UPI/cards) or Stripe", reason: "Handles UPI, cards and webhooks for payment confirmation." });
    if (has("ai")) tech.push({ area: "AI", choice: "LLM API behind your backend", reason: "Keep keys server-side; add rate limits and fallbacks." });
    if (has("maps")) tech.push({ area: "Maps", choice: "Google Maps / Mapbox", reason: "Location, directions and tracking UI." });
    if (has("notifications") || has("booking")) tech.push({ area: "Notifications", choice: "WhatsApp Business API + email (Resend)", reason: "Confirmations and reminders where users actually read them." });
    if (has("realtime") || has("chat")) tech.push({ area: "Real-time", choice: "WebSockets (Socket.IO) or Supabase Realtime", reason: "Live updates without polling." });
    if (has("uploads") || has("cms")) tech.push({ area: "Media / CMS", choice: "Cloudinary + headless CMS (Sanity/Strapi)", reason: "Image optimisation and non-developer content edits." });
    tech.push({ area: "Hosting", choice: "Vercel (frontend) + managed backend host", reason: "Git-based deploys, HTTPS and previews out of the box." });
    return tech;
  }

  /* ---- SHA-256 hash-chained ledger (crypto.subtle) ---- */
  function sha256Hex(message) {
    var data = new TextEncoder().encode(String(message));
    return global.crypto.subtle.digest("SHA-256", data).then(function (buf) {
      return Array.from(new Uint8Array(buf)).map(function (b) {
        return b.toString(16).padStart(2, "0");
      }).join("");
    });
  }

  function entryPayload(e) {
    return [e.index, e.ts, e.action, e.detail, e.prevHash].join("|");
  }

  function addLedgerEntry(ledger, action, detail) {
    var prev = ledger.length ? ledger[ledger.length - 1] : null;
    var entry = {
      index: ledger.length,
      ts: new Date().toISOString(),
      action: String(action),
      detail: String(detail || ""),
      prevHash: prev ? prev.hash : "GENESIS",
      hash: ""
    };
    return sha256Hex(entryPayload(entry)).then(function (hash) {
      entry.hash = hash;
      ledger.push(entry);
      return entry;
    });
  }

  function verifyLedger(ledger) {
    var chain = Promise.resolve({ valid: true, checked: 0, brokenAt: -1 });
    ledger.forEach(function (entry, i) {
      chain = chain.then(function (result) {
        if (!result.valid) return result;
        var expectedPrev = i === 0 ? "GENESIS" : ledger[i - 1].hash;
        if (entry.prevHash !== expectedPrev || entry.index !== i) {
          return { valid: false, checked: i, brokenAt: i };
        }
        return sha256Hex(entryPayload(entry)).then(function (hash) {
          return hash === entry.hash
            ? { valid: true, checked: i + 1, brokenAt: -1 }
            : { valid: false, checked: i, brokenAt: i };
        });
      });
    });
    return chain;
  }

  var api = {
    analyzeRequest: analyzeRequest,
    detectFeatures: detectFeatures,
    splitSentences: splitSentences,
    recommendTech: recommendTech,
    sha256Hex: sha256Hex,
    addLedgerEntry: addLedgerEntry,
    verifyLedger: verifyLedger
  };

  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.BriefBuddyEngine = api;
})(typeof window !== "undefined" ? window : globalThis);
