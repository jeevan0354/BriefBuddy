"""Deterministic built-in analysis engine (deterministic requirement analysis).

Pure, dependency-free rules: feature detection, ambiguous-wording
checks and missing-decision checks over the client's own words. This
is the fallback slice provider for the LangGraph agents — whenever
Gemini is not configured or a Gemini call fails, the corresponding
agent node uses the matching function here, so the workflow always
produces a complete brief.

Each ``*_slice`` function returns one contract piece, letting the
agents mix Gemini and fallback output per agent.
"""

from __future__ import annotations

import re
from typing import Any

from . import intelligence

# ---------------------------------------------------------------- features

FEATURES: list[dict[str, Any]] = [
    {"key": "ecommerce", "label": "Online store / e-commerce",
     "re": re.compile(r"\b(shop|store|e-?commerce|cart|checkout|product catalog|sell online|online selling)\b", re.I)},
    {"key": "booking", "label": "Bookings / appointments",
     "re": re.compile(r"\b(book|booking|appointment|reservation|schedule|slot|calendar)\b", re.I)},
    {"key": "auth", "label": "User accounts / login",
     "re": re.compile(r"\b(login|log in|sign ?up|register|account|profile|authentication|otp|password)\b", re.I)},
    {"key": "payments", "label": "Online payments",
     "re": re.compile(r"\b(payment|pay online|upi|razorpay|stripe|checkout|invoice|subscription|billing)\b", re.I)},
    {"key": "dashboard", "label": "Dashboard / admin panel",
     "re": re.compile(r"\b(dashboard|admin|panel|analytics|reports?|statistics|charts?)\b", re.I)},
    {"key": "chat", "label": "Chat / messaging",
     "re": re.compile(r"\b(chat|messaging|message|whatsapp|support ticket|inbox)\b", re.I)},
    {"key": "ai", "label": "AI features",
     "re": re.compile(r"\b(ai|artificial intelligence|chatbot|recommendation|machine learning|smart search)\b", re.I)},
    {"key": "maps", "label": "Maps / location",
     "re": re.compile(r"\b(map|location|nearby|directions|gps|delivery tracking|track order)\b", re.I)},
    {"key": "notifications", "label": "Notifications",
     "re": re.compile(r"\b(notification|email alert|sms|push|reminder|alert)\b", re.I)},
    {"key": "cms", "label": "Content / blog management",
     "re": re.compile(r"\b(blog|cms|articles?|news|content management|gallery|portfolio)\b", re.I)},
    {"key": "search", "label": "Search & filtering",
     "re": re.compile(r"\b(search|filter|sort|browse|catalog|listing)\b", re.I)},
    {"key": "uploads", "label": "File / image uploads",
     "re": re.compile(r"\b(upload|image|photo|document|file|attachment)\b", re.I)},
    {"key": "mobile", "label": "Mobile app",
     "re": re.compile(r"\b(mobile app|android|ios|iphone|play store|app store|flutter|react native)\b", re.I)},
    {"key": "website", "label": "Website",
     "re": re.compile(r"\b(website|web ?site|web app|landing page|homepage|site)\b", re.I)},
    {"key": "realtime", "label": "Real-time updates",
     "re": re.compile(r"\b(real[- ]?time|live|instant|websocket|live tracking)\b", re.I)},
    {"key": "multilingual", "label": "Multiple languages",
     "re": re.compile(r"\b(language|hindi|kannada|tamil|telugu|multilingual|translation)\b", re.I)},
]

# ---------------------------------------------------------------- ambiguous

AMBIGUOUS: list[dict[str, Any]] = [
    {"re": re.compile(r"\b(modern|attractive|beautiful|nice|stunning|premium|good[- ]looking)\b", re.I),
     "term": "design quality",
     "question": "What visual style should the design follow?",
     "options": ["Minimal & clean", "Bold & colourful", "Premium / luxury", "Match an existing brand"]},
    {"re": re.compile(r"\b(fast|quick|speedy|high performance)\b", re.I),
     "term": "performance",
     "question": "How fast does it need to feel, and on what devices?",
     "options": ["Loads under 2s on mobile data", "Standard web performance is fine", "Must handle heavy traffic"]},
    {"re": re.compile(r"\b(simple|easy|user[- ]friendly|intuitive)\b", re.I),
     "term": "simplicity",
     "question": "Who is the least technical user, and what must they do unaided?",
     "options": ["First-time smartphone users", "Regular app users", "Trained staff only"]},
    {"re": re.compile(r"\b(soon|asap|urgent|quickly|immediately)\b", re.I),
     "term": "timeline",
     "question": "What is the exact deadline?",
     "options": ["Within 1 week", "Within 1 month", "Flexible — quality first"]},
    {"re": re.compile(r"\b(some|many|few|several|lots of|a lot)\b", re.I),
     "term": "quantity / scale",
     "question": "Roughly how many — items, users, or records at launch?",
     "options": ["Under 100", "100 – 1,000", "Over 1,000"]},
    {"re": re.compile(r"\b(maybe|probably|possibly|if possible|might)\b", re.I),
     "term": "optional vs required",
     "question": "Is this a must-have for launch, or a later phase?",
     "options": ["Must-have at launch", "Phase 2", "Drop it"]},
    {"re": re.compile(r"\b(similar to|like|reference|inspired by)\b", re.I),
     "term": "reference",
     "question": "Which exact product/site is the reference, and what should be copied vs avoided?",
     "options": ["I'll share links", "General style only", "No reference — original design"]},
    {"re": re.compile(r"\b(secure|security|safe)\b", re.I),
     "term": "security level",
     "question": "What data must be protected, and are there compliance needs?",
     "options": ["Basic login security", "Payments / sensitive data", "Compliance required (specify)"]},
    {"re": re.compile(r"\b(cheap|affordable|budget[- ]friendly|low cost|inexpensive)\b", re.I),
     "term": "budget",
     "question": "What budget range should the solution fit?",
     "options": ["Under ₹25,000", "₹25,000 – ₹1,00,000", "Over ₹1,00,000"]},
    {"re": re.compile(r"\b(etc|and so on|and more|all features)\b", re.I),
     "term": "open-ended scope",
     "question": "Can we list the complete feature set now to lock scope?",
     "options": ["Yes — list everything", "Core features first", "Decide during design"]},
    {"re": re.compile(r"\b(best|top quality|world[- ]class|perfect)\b", re.I),
     "term": "quality bar",
     "question": "What does success look like — what will you measure?",
     "options": ["More enquiries / sales", "Time saved for staff", "User satisfaction / ratings"]},
]

# ---------------------------------------------------------------- missing

MISSING_CHECKS: list[dict[str, Any]] = [
    {"key": "deadline", "label": "Deadline / launch date",
     "re": re.compile(r"\b(deadline|launch|by \w+ \d|within \d|weeks?|months?|date|timeline|deliver by)\b", re.I),
     "question": "When does this need to launch?",
     "options": ["Within 1 week", "Within 1 month", "Flexible"]},
    {"key": "budget", "label": "Budget range",
     "re": re.compile(r"(₹|rs\.?|inr|budget|\$\s?\d)", re.I),
     "question": "What is the budget range?",
     "options": ["Under ₹25,000", "₹25,000 – ₹1,00,000", "Over ₹1,00,000"]},
    {"key": "platform", "label": "Platform (web / Android / iOS)",
     "re": re.compile(r"\b(website|web app|android|ios|mobile app|desktop|responsive)\b", re.I),
     "question": "Which platforms must it run on?",
     "options": ["Website only", "Website + Android", "Android + iOS app"]},
    {"key": "users", "label": "Target users & scale",
     "re": re.compile(r"\b(users?|customers?|students?|staff|visitors?|audience|clients?)\b", re.I),
     "question": "Who are the main users, and roughly how many?",
     "options": ["Under 100 users", "100 – 1,000 users", "Over 1,000 users"]},
    {"key": "auth", "label": "Accounts / login",
     "re": re.compile(r"\b(login|sign ?up|register|account|otp|password|guest)\b", re.I),
     "question": "Do users need accounts, or is guest access enough?",
     "options": ["Accounts with login", "Guest access only", "Admin login only"]},
    {"key": "payments", "label": "Payments",
     "re": re.compile(r"\b(payment|upi|razorpay|stripe|pay|cash|invoice|billing)\b", re.I),
     "question": "How will money change hands, if at all?",
     "options": ["Online payments (UPI/cards)", "Cash / offline", "No payments"]},
    {"key": "design", "label": "Design / branding assets",
     "re": re.compile(r"\b(logo|brand|colou?rs?|design|theme|figma|template)\b", re.I),
     "question": "Do you have a logo, brand colours, or a design to follow?",
     "options": ["Yes — will share assets", "No — design from scratch", "Use a clean template"]},
    {"key": "integrations", "label": "Third-party integrations",
     "re": re.compile(r"\b(whatsapp|google|maps|instagram|api|integration|crm|excel|sheets|email service)\b", re.I),
     "question": "Must it connect to any existing tools (WhatsApp, Google Sheets, CRM…)?",
     "options": ["WhatsApp", "Google Sheets / Excel", "None"]},
    {"key": "content", "label": "Content & data readiness",
     "re": re.compile(r"\b(content|photos?|images?|data|product list|menu|text|copy)\b", re.I),
     "question": "Is the content (text, photos, product data) ready?",
     "options": ["Ready to share", "Partially ready", "Needs to be created"]},
    {"key": "admin", "label": "Admin / who manages it",
     "re": re.compile(r"\b(admin|manage|update|dashboard|panel|staff|owner)\b", re.I),
     "question": "Who will update content and manage day-to-day data?",
     "options": ["Owner, via admin panel", "Staff with roles", "Developer maintains it"]},
    {"key": "notifications", "label": "Notifications / communication",
     "re": re.compile(r"\b(notification|email|sms|whatsapp|reminder|alert)\b", re.I),
     "question": "How should users be notified (confirmations, reminders)?",
     "options": ["WhatsApp", "Email", "SMS / push", "Not needed"]},
    {"key": "hosting", "label": "Domain & hosting",
     "re": re.compile(r"\b(domain|hosting|server|deploy|vercel|aws|website address)\b", re.I),
     "question": "Do you already have a domain and hosting?",
     "options": ["Yes, both", "Domain only", "Neither — set it up"]},
    {"key": "maintenance", "label": "Maintenance & support",
     "re": re.compile(r"\b(maintenance|support|updates?|amc|warranty)\b", re.I),
     "question": "Who maintains it after launch?",
     "options": ["Monthly support plan", "Fixes as needed", "Hand over fully"]},
]

ACTION_RE = re.compile(
    r"\b(need|want|should|must|include|feature|page|login|payment|booking|"
    r"dashboard|website|app|users?|admin|search|upload|notification|chat|"
    r"map|cart|checkout|profile|report|form|gallery|menu|order|track|"
    r"manage|display|show|allow|support|send|receive)\b",
    re.I,
)

# ---------------------------------------------------------------- helpers


def split_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for line in str(text or "").replace("\r", "\n").split("\n"):
        for match in re.findall(r"[^.!?]+[.!?]?", line):
            cleaned = re.sub(r"\s+", " ", match.strip())
            if len(cleaned) >= 12:
                sentences.append(cleaned)
    return sentences


def truncate(s: Any, n: int) -> str:
    s = str(s or "").strip()
    return s if len(s) <= n else s[: n - 1].strip() + "…"


def detect_features(text: str) -> list[dict[str, Any]]:
    return [f for f in FEATURES if f["re"].search(text)]


def make_title(text: str, features: list[dict[str, Any]]) -> str:
    sentences = split_sentences(text)
    first = sentences[0] if sentences else text
    named = re.search(r"\b(?:called|named)\s+([A-Z][\w&' -]{2,40})", first)
    if named:
        return truncate(named.group(1).strip(), 60)
    own = re.search(
        r"\bfor (?:my|our|the)\s+([a-z][a-z -]{2,28}?)(?:\.|,| and | with | to |$)",
        text,
        re.I,
    )
    if own and not re.search(r"\b(website|app|project|users?|customers?)\b", own.group(1), re.I):
        noun = own.group(1).strip()
        return truncate(noun[:1].upper() + noun[1:] + " project", 60)
    if features:
        return truncate(features[0]["label"] + " project", 60)
    return truncate(first, 60) or "Untitled project"


# ---------------------------------------------------------------- slices


def supervisor_slice(text: str) -> dict[str, Any]:
    """Title + detected feature labels (+ a provisional summary)."""
    features = detect_features(text)
    labels = [f["label"] for f in features]
    summary = (
        "Detected scope: " + ", ".join(labels) + "."
        if labels
        else "Client request analysed into confirmed, unclear and missing items."
    )
    return {"title": make_title(text, features), "summary": summary, "features": labels}


def confirmed_slice(text: str) -> list[dict[str, Any]]:
    """Concrete, actionable sentences, quoted verbatim as evidence."""
    sentences = split_sentences(text)
    requirements: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sentence in sentences:
        if len(requirements) >= 12:
            break
        if not ACTION_RE.search(sentence):
            continue
        key = sentence.lower()[:80]
        if key in seen:
            continue
        seen.add(key)
        requirements.append(
            {
                "id": f"c{len(requirements) + 1}",
                "type": "confirmed",
                "status": "pending",
                "title": truncate(re.sub(r"[.!?]+$", "", sentence), 96),
                "detail": sentence,
                "evidence": sentence,
            }
        )
    if not requirements and sentences:
        for sentence in sentences[:6]:
            requirements.append(
                {
                    "id": f"c{len(requirements) + 1}",
                    "type": "confirmed",
                    "status": "pending",
                    "title": truncate(re.sub(r"[.!?]+$", "", sentence), 96),
                    "detail": sentence,
                    "evidence": sentence,
                }
            )
    return requirements


def unclear_slice(text: str) -> dict[str, Any]:
    """Ambiguous wording, each item paired with a clarification question."""
    sentences = split_sentences(text)
    requirements: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = []
    for rule in AMBIGUOUS:
        hit = next((s for s in sentences if rule["re"].search(s)), None)
        if not hit:
            continue
        req_id = f"u{len(requirements) + 1}"
        requirements.append(
            {
                "id": req_id,
                "type": "unclear",
                "status": "pending",
                "title": f"Clarify {rule['term']}: “{truncate(hit, 70)}”",
                "detail": (
                    f"The request mentions {rule['term']} without specifics, "
                    "which risks mismatched expectations."
                ),
                "evidence": hit,
            }
        )
        questions.append(
            {
                "id": f"q{len(questions) + 1}",
                "requirementId": req_id,
                "kind": "unclear",
                "question": rule["question"],
                "options": list(rule["options"]),
                "answer": "",
            }
        )
    return {"requirements": requirements, "questions": questions}


def missing_slice(text: str) -> dict[str, Any]:
    """Standard decisions the request never mentions."""
    requirements: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = []
    for check in MISSING_CHECKS:
        if check["re"].search(text):
            continue
        req_id = f"m{len(requirements) + 1}"
        requirements.append(
            {
                "id": req_id,
                "type": "missing",
                "status": "pending",
                "title": f"{check['label']} — not mentioned",
                "detail": (
                    f"The request does not say anything about "
                    f"{check['label'].lower()}. Decide this before development starts."
                ),
                "evidence": "",
            }
        )
        questions.append(
            {
                "id": f"q{len(questions) + 1}",
                "requirementId": req_id,
                "kind": "missing",
                "question": check["question"],
                "options": list(check["options"]),
                "answer": "",
            }
        )
    return {"requirements": requirements, "questions": questions}


def tech_slice(text: str, feature_labels: list[str] | None = None) -> list[dict[str, Any]]:
    """Tech recommendations on the BriefBuddy stack, matched to features."""
    features = detect_features(text)
    keys = {f["key"] for f in features}
    if feature_labels:
        label_to_key = {f["label"]: f["key"] for f in FEATURES}
        keys |= {label_to_key[label] for label in feature_labels if label in label_to_key}

    def has(*names: str) -> bool:
        return any(name in keys for name in names)

    tech: list[dict[str, str]] = [
        {
            "area": "Frontend",
            "choice": "React + Vite + Tailwind CSS + shadcn/ui",
            "reason": "Fast, component-based, responsive UI; deploys cleanly to Vercel.",
        }
    ]
    if has("mobile"):
        tech.append(
            {
                "area": "Mobile",
                "choice": "Responsive web / PWA first",
                "reason": "Covers Android + iOS phones without app-store overhead; wrap later if needed.",
            }
        )
    needs_backend = has(
        "auth", "payments", "dashboard", "booking", "ecommerce", "chat",
        "ai", "search", "uploads", "cms", "notifications", "realtime",
    )
    if needs_backend:
        tech.append(
            {
                "area": "Backend",
                "choice": "Python FastAPI (Uvicorn)",
                "reason": "Typed async APIs for accounts, business logic and third-party integrations.",
            }
        )
        tech.append(
            {
                "area": "Database",
                "choice": "MongoDB",
                "reason": "Flexible documents for users, orders/bookings and evolving project data.",
            }
        )
    else:
        tech.append(
            {
                "area": "Backend",
                "choice": "Python FastAPI (lightweight API)",
                "reason": "No accounts or transactions detected — a small API keeps forms and content dynamic.",
            }
        )
    if has("ai"):
        tech.append(
            {
                "area": "AI agents",
                "choice": "LangGraph + Google Gemini",
                "reason": "Multi-agent workflow with structured output; keys stay server-side with a rule-based fallback.",
            }
        )
    if has("realtime", "chat", "booking", "dashboard", "notifications"):
        tech.append(
            {
                "area": "Real-time",
                "choice": "WebSockets (FastAPI) + Redis pub/sub",
                "reason": "Live updates and progress streaming without polling; Redis fans events out across instances.",
            }
        )
    if has("ecommerce", "booking", "dashboard", "chat", "notifications", "ai"):
        tech.append(
            {
                "area": "Cache / queues",
                "choice": "Redis",
                "reason": "Caches hot reads and analysis results; pub/sub for background jobs and notifications.",
            }
        )
    if has("auth"):
        tech.append(
            {
                "area": "Authentication",
                "choice": "FastAPI auth with OTP / JWT sessions",
                "reason": "Secure login without hand-rolling password handling.",
            }
        )
    if has("payments", "ecommerce"):
        tech.append(
            {
                "area": "Payments",
                "choice": "Razorpay (UPI/cards) or Stripe",
                "reason": "Handles UPI, cards and webhooks for payment confirmation.",
            }
        )
    if has("dashboard", "booking", "ecommerce", "payments") or re.search(
        r"\b(pdf|invoice|report|brief|document)\b", text, re.I
    ):
        tech.append(
            {
                "area": "Documents",
                "choice": "ReportLab (Python PDF generation)",
                "reason": "Server-side PDF invoices/reports/briefs from the same data the API serves.",
            }
        )
    if has("maps"):
        tech.append(
            {"area": "Maps", "choice": "Google Maps / Mapbox",
             "reason": "Location, directions and tracking UI."}
        )
    if has("notifications", "booking"):
        tech.append(
            {
                "area": "Notifications",
                "choice": "WhatsApp Business API + email",
                "reason": "Confirmations and reminders where users actually read them.",
            }
        )
    if has("uploads", "cms"):
        tech.append(
            {
                "area": "Media / CMS",
                "choice": "Cloudinary + MongoDB-backed content",
                "reason": "Image optimisation and non-developer content edits.",
            }
        )
    tech.append(
        {
            "area": "Hosting",
            "choice": "Vercel (frontend + Python API)",
            "reason": "Git-based deploys, HTTPS and preview URLs out of the box.",
        }
    )
    return tech[:10]


def analyze_request(raw_text: str) -> dict[str, Any]:
    """Full deterministic analysis (all fallback slices merged)."""
    text = str(raw_text or "").strip()
    if len(text) < 20:
        raise ValueError(
            "Please paste a fuller client request (at least a couple of "
            "sentences) so there is something real to analyse."
        )
    supervisor = supervisor_slice(text)
    unclear = unclear_slice(text)
    missing = missing_slice(text)
    assumed = intelligence.assumed_slice(text)
    contradictory = contradictory_slice(text)
    base_requirements = (
        confirmed_slice(text) + unclear["requirements"] + missing["requirements"]
        + assumed["requirements"] + intelligence.out_of_scope_slice(text)
        + contradictory["requirements"]
    )
    suggested = suggested_slice(base_requirements)
    requirements = [normalize_requirement(r) for r in
                    base_requirements + suggested["requirements"]]
    questions = (unclear["questions"] + missing["questions"]
                 + assumed["questions"] + contradictory["questions"]
                 + suggested["questions"])
    for i, question in enumerate(questions, start=1):
        question["id"] = f"q{i}"
    counts = counts_with_new_categories(requirements)
    labels = supervisor["features"]
    summary = (
        f"Client request analysed into {counts['confirmed']} confirmed, "
        f"{counts['unclear']} unclear, {counts['missing']} missing, "
        f"{counts['assumed']} assumed/risky, {counts['out_of_scope']} out-of-scope, "
        f"{counts['contradictory']} contradictory and {counts['suggested']} suggested items."
        + (f" Detected scope: {', '.join(labels)}." if labels else "")
        + " Answer the clarification questions and approve requirements to "
        "lock the brief before development."
    )
    tech = tech_slice(text, labels)
    return {
        "title": supervisor["title"],
        "summary": summary,
        "features": labels,
        "requirements": requirements,
        "questions": questions,
        "tech": tech,
        "counts": counts,
        "debate": intelligence.build_debate(requirements, questions, tech, labels),
        "dependencies": intelligence.build_dependencies(requirements),
        "risk": intelligence.risk_assessment(requirements, questions, labels),
        "source": "built-in engine (Python fallback)",
        "source_type": "deterministic",
    }


# ------------------------------------------- contradictory + suggested
# Deterministic rules, always labelled source="deterministic". A
# contradiction needs BOTH sides stated in the client's own words;
# evidence quotes one side verbatim and detail quotes the other.

CONTRADICTION_RULES: list[dict[str, Any]] = [
    {"key": "guest-vs-login",
     "a": re.compile(r"\b(guest checkout|checkout as (a )?guest|without (creating )?(an )?account|no login (needed|required)|no sign ?up (needed|required)|buy without (login|account))\b", re.I),
     "b": re.compile(r"\b(must (log ?in|sign ?up|create an account|register)|login (is )?(required|mandatory)|account (is )?(required|mandatory)|only registered users|registration (is )?required|everyone must have an account)\b", re.I),
     "title": "Contradiction: guest checkout vs mandatory login",
     "question": "Should customers be able to buy as guests, or must everyone create an account first?",
     "options": ["Guest checkout allowed", "Account required for everyone", "Guest checkout + optional account"]},
    {"key": "free-vs-paid",
     "a": re.compile(r"\b(completely free|free for (all )?users|free to use|no charge|free app|free website|free service)\b", re.I),
     "b": re.compile(r"\b(subscription fee|paid plan|monthly fee|charge (the )?users|paywall|premium subscription|users (must )?pay|paid membership)\b", re.I),
     "title": "Contradiction: free for users vs paid/subscription",
     "question": "Is it free for users, or will users pay (subscription/fee)?",
     "options": ["Free for users", "Users pay", "Free tier + paid tier"]},
    {"key": "offline-vs-online",
     "a": re.compile(r"\b(works? offline|offline mode|without internet|no internet (needed|required))\b", re.I),
     "b": re.compile(r"\b(online only|always online|internet (is )?required|requires? (an )?internet connection|real[- ]?time (sync|updates) (always|required))\b", re.I),
     "title": "Contradiction: offline use vs always-online",
     "question": "Must it work offline, or is an internet connection always available?",
     "options": ["Must work offline", "Online only", "Offline with later sync"]},
    {"key": "cash-vs-online-pay",
     "a": re.compile(r"\b(cash only|no online payments?|offline payments? only|pay (in )?cash)\b", re.I),
     "b": re.compile(r"\b(online payments? only|upi only|prepaid only|no cash|pay online (only|in advance))\b", re.I),
     "title": "Contradiction: cash-only vs online-payment-only",
     "question": "Cash, online payment, or both?",
     "options": ["Cash only", "Online only", "Both"]},
    {"key": "static-vs-dynamic",
     "a": re.compile(r"\b(static website|static site|no backend|just (a )?static|simple static)\b", re.I),
     "b": re.compile(r"\b(admin dashboard|user login|online payments?|booking system|database|user accounts?)\b", re.I),
     "title": "Contradiction: static site vs dynamic features",
     "question": "A static site cannot have login/dashboard/payments — which do you need?",
     "options": ["Static site only", "Dynamic features needed", "Static now, dynamic later"]},
    {"key": "public-vs-private",
     "a": re.compile(r"\b(open to (everyone|all|the public)|public (access|website|app)|anyone can (use|access|join))\b", re.I),
     "b": re.compile(r"\b(invite[- ]only|private (access|app|portal)|only (our )?(staff|employees|members) can|restricted to)\b", re.I),
     "title": "Contradiction: public access vs private/invite-only",
     "question": "Open to the public, or restricted to invited/staff users?",
     "options": ["Public", "Private / invite-only", "Public pages + private area"]},
    {"key": "single-vs-multi-lang",
     "a": re.compile(r"\b(english only|single language|one language only)\b", re.I),
     "b": re.compile(r"\b(multiple languages|multilingual|hindi and|kannada and|tamil and|telugu and|language options?)\b", re.I),
     "title": "Contradiction: single language vs multilingual",
     "question": "One language, or multiple languages?",
     "options": ["English only", "Multiple languages", "English first, add later"]},
    {"key": "unlimited-vs-cap",
     "a": re.compile(r"\bunlimited (users|storage|products|orders|bookings)\b", re.I),
     "b": re.compile(r"\b(limit(ed)? to \d+|maximum (of )?\d+|cap (of|at) \d+|only \d+ (users|products|orders))\b", re.I),
     "title": "Contradiction: unlimited vs a stated cap",
     "question": "Is there a cap, or must it be unlimited?",
     "options": ["Unlimited", "Capped as stated", "High cap, review later"]},
    {"key": "app-vs-web-only",
     "a": re.compile(r"\b(mobile app only|app only|no website|native app only)\b", re.I),
     "b": re.compile(r"\b(website only|web only|no (mobile )?app|browser only)\b", re.I),
     "title": "Contradiction: app-only vs website-only",
     "question": "Mobile app, website, or both?",
     "options": ["App only", "Website only", "Both"]},
]


def contradictory_slice(text: str) -> dict[str, Any]:
    """Both-sides-stated conflicts, quoted verbatim from the request."""
    sentences = split_sentences(text)
    requirements: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = []
    for rule in CONTRADICTION_RULES:
        side_a = next((s for s in sentences if rule["a"].search(s)), None)
        side_b = next((s for s in sentences if rule["b"].search(s)), None)
        if not side_a or not side_b:
            continue
        req_id = f"x{len(requirements) + 1}"
        requirements.append({
            "id": req_id, "type": "contradictory", "status": "pending",
            "title": rule["title"],
            "detail": (
                f"The request states both sides: “{truncate(side_a, 140)}” "
                f"and “{truncate(side_b, 140)}”. These cannot both enter "
                "the baseline — a human must pick one before development."
            ),
            "evidence": side_a,
            "conflicts_with_evidence": side_b,
            "source": "deterministic",
        })
        questions.append({
            "id": f"q{len(questions) + 1}", "requirementId": req_id,
            "kind": "contradictory", "question": rule["question"],
            "options": list(rule["options"]), "answer": "",
        })
    return {"requirements": requirements, "questions": questions}


_SUGGESTION_MAP: list[tuple[re.Pattern, str, str]] = [
    (re.compile(r"deadline|launch", re.I),
     "Suggested: phased launch (core first, extras in phase 2)",
     "No deadline was decided; a phased launch protects the date by shipping the core flow first."),
    (re.compile(r"budget", re.I),
     "Suggested: fixed-scope MVP quote with a change-request rate",
     "Budget is undecided; a fixed-scope MVP makes cost predictable and scope changes explicit."),
    (re.compile(r"account|login|auth", re.I),
     "Suggested: guest-first access with optional accounts",
     "Accounts are undecided; guest-first avoids signup friction while keeping accounts available."),
    (re.compile(r"payment", re.I),
     "Suggested: UPI + cash-on-delivery at launch",
     "Payments are undecided; UPI plus COD covers most Indian customers without card-gateway overhead."),
    (re.compile(r"platform", re.I),
     "Suggested: responsive website/PWA before native apps",
     "Platform is undecided; one responsive web build reaches Android and iOS without store overhead."),
    (re.compile(r"design|brand", re.I),
     "Suggested: clean template design with brand colours applied",
     "Design assets are undecided; a template keeps launch fast and can be rebranded later."),
    (re.compile(r"notification|communication", re.I),
     "Suggested: WhatsApp confirmations + email receipts",
     "Notifications are undecided; WhatsApp is where customers actually read confirmations."),
    (re.compile(r"admin|manage", re.I),
     "Suggested: simple owner admin panel with role-based access",
     "Day-to-day management is undecided; an owner panel avoids developer dependency for routine updates."),
    (re.compile(r"content|data readiness", re.I),
     "Suggested: content checklist + placeholder content for launch",
     "Content readiness is undecided; placeholders let design proceed while real content is gathered."),
    (re.compile(r"hosting|domain", re.I),
     "Suggested: managed hosting (Vercel) + custom domain",
     "Hosting is undecided; managed hosting removes server maintenance from launch scope."),
    (re.compile(r"maintenance|support", re.I),
     "Suggested: monthly support plan for the first quarter",
     "Maintenance is undecided; a short support plan covers launch-period fixes."),
    (re.compile(r"integration", re.I),
     "Suggested: defer integrations; export to spreadsheet first",
     "Integrations are undecided; spreadsheet export is a cheap bridge until volume justifies APIs."),
    (re.compile(r"target users|scale", re.I),
     "Suggested: design for the first 100 users, measure, then scale",
     "Scale is undecided; building for early volume avoids over-engineering."),
]


def suggested_slice(
    requirements: list[dict[str, Any]], limit: int = 6
) -> dict[str, Any]:
    """Suggestions derived from missing/assumed items (never client scope)."""
    suggestions: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = []
    seen: set[str] = set()
    for req in requirements:
        if len(suggestions) >= limit:
            break
        if req.get("type") not in ("missing", "assumed"):
            continue
        title = str(req.get("title") or "")
        for pattern, suggestion_title, rationale in _SUGGESTION_MAP:
            if not pattern.search(title) or suggestion_title in seen:
                continue
            seen.add(suggestion_title)
            req_id = f"s{len(suggestions) + 1}"
            suggestions.append({
                "id": req_id, "type": "suggested", "status": "pending",
                "title": suggestion_title,
                "detail": (
                    rationale + " This is a BriefBuddy suggestion derived "
                    f"from the {req.get('type')} item “{truncate(title, 90)}” "
                    "— not client-stated scope until a human accepts it."
                ),
                "evidence": "",
                "derived_from": req.get("id", ""),
                "source": "deterministic",
            })
            questions.append({
                "id": f"q{len(questions) + 1}", "requirementId": req_id,
                "kind": "suggested",
                "question": f"Adopt this suggestion? {suggestion_title}",
                "options": ["Adopt suggestion", "Reject suggestion", "Decide later"],
                "answer": "",
            })
            break
    return {"requirements": suggestions, "questions": questions}


REVIEW_STATUSES = ("Pending", "Accepted", "Rejected", "Modified",
                   "Deferred", "Approved")


def normalize_requirement(req: dict[str, Any], source: str = "deterministic") -> dict[str, Any]:
    """Add review-status/version/source fields, preserving legacy fields.

    ``status`` (pending/approved/...) is the legacy workflow field;
    ``review_status``/``reviewStatus`` is the separate human-review
    classification. Version history starts at v1.
    """
    out = dict(req)
    review = out.get("review_status") or out.get("reviewStatus") or "Pending"
    if review not in REVIEW_STATUSES:
        review = "Pending"
    out["review_status"] = review
    out["reviewStatus"] = review
    out.setdefault("status", "pending")
    out.setdefault("source", source)
    if not isinstance(out.get("versions"), list) or not out["versions"]:
        out["versions"] = [{
            "version": 1,
            "review_status": review,
            "title": out.get("title", ""),
            "detail": out.get("detail", ""),
            "edited_text": "",
            "reviewer": "system",
            "source": out["source"],
        }]
    out["version"] = int(out.get("version") or len(out["versions"]))
    return out


def counts_with_new_categories(requirements: list[dict[str, Any]]) -> dict[str, int]:
    counts = intelligence.counts_of(requirements)
    counts["contradictory"] = sum(
        1 for r in requirements if r.get("type") == "contradictory")
    counts["suggested"] = sum(
        1 for r in requirements if r.get("type") == "suggested")
    return counts
