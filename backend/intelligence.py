"""Decision-intelligence layer for BriefBuddy.

Pure, deterministic logic (no I/O, no LLM) powering the advanced
features on top of the six-agent analysis:

- Assumed/Risky + Out of Scope requirement slices
- Agent Debate Arena transcript (from actual findings)
- Dependency & provenance edges between requirements
- Risk & Readiness scoring
- What-If simulator, Scope Creep Radar, grounded Q&A retrieval
- The 17-section project brief

Everything here works without GEMINI_API_KEY. Where Gemini is
configured, agents/main may enrich debate/Q&A, but these functions
are always the guaranteed fallback and the validators.
"""

from __future__ import annotations

import re
from typing import Any

CATEGORIES = ("confirmed", "unclear", "missing", "assumed", "out_of_scope",
              "contradictory", "suggested")

# --------------------------------------------------------------- text utils

STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "for", "with", "should",
    "must", "need", "needs", "want", "wants", "we", "i", "it", "is",
    "are", "be", "on", "in", "our", "my", "this", "that", "also",
    "please", "can", "will", "have", "has", "not", "no", "by", "at",
    "from", "as", "if", "so", "do", "does", "what", "how", "when",
}


def split_sentences(text: str) -> list[str]:
    out: list[str] = []
    for line in str(text or "").replace("\r", "\n").split("\n"):
        for match in re.findall(r"[^.!?]+[.!?]?", line):
            cleaned = re.sub(r"\s+", " ", match.strip())
            if len(cleaned) >= 12:
                out.append(cleaned)
    return out


def tokens(text: str) -> set[str]:
    return {
        t for t in re.findall(r"[a-z0-9]+", str(text or "").lower())
        if len(t) > 2 and t not in STOPWORDS
    }


def _truncate(s: Any, n: int) -> str:
    s = str(s or "").strip()
    return s if len(s) <= n else s[: n - 1].strip() + "…"


def _by_type(requirements: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return [r for r in requirements if r.get("type") == kind]


def counts_of(requirements: list[dict[str, Any]]) -> dict[str, int]:
    return {kind: len(_by_type(requirements, kind)) for kind in CATEGORIES}


# ------------------------------------------------- assumed / out of scope

# Implied-but-unverified needs: (trigger regex, title, detail, question)
ASSUMPTION_RULES: list[dict[str, Any]] = [
    {"re": re.compile(r"\b(payment|pay|upi|checkout|razorpay|stripe|billing)\b", re.I),
     "title": "Assumed: refunds, invoices & payment-failure handling",
     "detail": "Payments are mentioned, so refunds, invoices/receipts, taxes and failed-payment retries are implied — but the client never stated them. Confirm before building; do not treat as confirmed scope.",
     "question": "Should refunds, invoices and failed-payment handling be in scope?"},
    {"re": re.compile(r"\b(order|ordering|cart|shop|store|e-?commerce)\b", re.I),
     "title": "Assumed: order management, stock & delivery rules",
     "detail": "Ordering implies stock/inventory, order status tracking and delivery/pickup rules, none of which were specified.",
     "question": "Who manages stock and order status, and what are the delivery/pickup rules?"},
    {"re": re.compile(r"\b(login|sign ?up|register|account|profile|otp|password)\b", re.I),
     "title": "Assumed: password reset, roles & account recovery",
     "detail": "Accounts imply password/OTP recovery, user roles and permissions — implied, not stated.",
     "question": "What user roles exist, and how do users recover access?"},
    {"re": re.compile(r"\b(book|booking|appointment|reservation|slot|schedule)\b", re.I),
     "title": "Assumed: cancellation, rescheduling & reminders",
     "detail": "Bookings imply cancellation/reschedule policy, no-show handling and reminders — none specified.",
     "question": "What is the cancellation/reschedule policy, and are reminders needed?"},
    {"re": re.compile(r"\b(dashboard|admin|panel|analytics|reports?)\b", re.I),
     "title": "Assumed: admin roles, permissions & audit trail",
     "detail": "An admin/dashboard implies role-based permissions and an audit trail of who changed what — implied, not stated.",
     "question": "Which admin roles exist, and must admin actions be audited?"},
    {"re": re.compile(r"\b(chat|messaging|whatsapp|support ticket|inbox)\b", re.I),
     "title": "Assumed: chat moderation, history & response ownership",
     "detail": "Messaging implies moderation, message history/retention and who replies — none specified.",
     "question": "Who answers messages, and how long is history kept?"},
    {"re": re.compile(r"\b(upload|image|photo|document|file|attachment)\b", re.I),
     "title": "Assumed: upload limits, storage & file validation",
     "detail": "Uploads imply size/type limits, storage costs and virus/content validation — implied, not stated.",
     "question": "What file types/sizes are allowed, and where are they stored?"},
    {"re": re.compile(r"\b(website|web ?site|landing page|homepage)\b", re.I),
     "title": "Assumed: SEO, analytics & mobile responsiveness",
     "detail": "A website implies search visibility, analytics and mobile responsiveness — usually expected, never stated.",
     "question": "Are SEO, analytics and mobile-first design expected at launch?"},
    {"re": re.compile(r"\b(notification|email|sms|push|reminder|alert)\b", re.I),
     "title": "Assumed: notification opt-in & delivery costs",
     "detail": "Notifications imply user opt-in/consent and per-message costs (SMS/WhatsApp) — implied, not stated.",
     "question": "How do users opt in, and who pays per-message costs?"},
    {"re": re.compile(r"\b(menu|catalog|catalogue|product list|listing|gallery)\b", re.I),
     "title": "Assumed: catalogue updates, pricing & availability",
     "detail": "A menu/catalogue implies someone updates items, prices and availability — ownership not stated.",
     "question": "Who updates the catalogue, and how often do prices/availability change?"},
]

OUT_OF_SCOPE_RE = re.compile(
    r"\b(later|phase\s*2|future|eventually|down the line|not now|"
    r"not needed|no need|don'?t need|do not need|without|exclude|"
    r"excluded|skip|defer|deferred|next version|v2|after launch|"
    r"not required|isn'?t required|no\s+\w+\s+for now)\b",
    re.I,
)


def assumed_slice(text: str) -> dict[str, Any]:
    """Implied-but-unverified requirements + confirm/reject questions."""
    sentences = split_sentences(text)
    requirements: list[dict[str, Any]] = []
    questions: list[dict[str, Any]] = []
    for rule in ASSUMPTION_RULES:
        hit = next((s for s in sentences if rule["re"].search(s)), None)
        if not hit:
            continue
        req_id = f"a{len(requirements) + 1}"
        requirements.append({
            "id": req_id, "type": "assumed", "status": "pending",
            "title": rule["title"], "detail": rule["detail"], "evidence": hit,
        })
        questions.append({
            "id": f"q{len(questions) + 1}", "requirementId": req_id,
            "kind": "assumed", "question": rule["question"],
            "options": ["Confirm — in scope", "Reject — out of scope", "Decide later"],
            "answer": "",
        })
        if len(requirements) >= 8:
            break
    return {"requirements": requirements, "questions": questions}


def out_of_scope_slice(text: str) -> list[dict[str, Any]]:
    """Explicit exclusions/deferrals, quoted verbatim."""
    requirements: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sentence in split_sentences(text):
        if not OUT_OF_SCOPE_RE.search(sentence):
            continue
        key = sentence.lower()[:80]
        if key in seen:
            continue
        seen.add(key)
        requirements.append({
            "id": f"o{len(requirements) + 1}", "type": "out_of_scope",
            "status": "pending",
            "title": f"Out of scope / deferred: “{_truncate(sentence, 70)}”",
            "detail": "The client explicitly deferred or excluded this. Keep it out of the launch baseline; re-adding it later is scope change, not a fix.",
            "evidence": sentence,
        })
        if len(requirements) >= 8:
            break
    return requirements


# ------------------------------------------------------------------- debate

def build_debate(requirements, questions, tech, features) -> dict[str, Any]:
    """Debate transcript generated from the actual findings."""
    counts = counts_of(requirements)
    confirmed = _by_type(requirements, "confirmed")
    unclear = _by_type(requirements, "unclear")
    missing = _by_type(requirements, "missing")
    assumed = _by_type(requirements, "assumed")
    out = _by_type(requirements, "out_of_scope")
    contradictory = _by_type(requirements, "contradictory")
    suggested = _by_type(requirements, "suggested")
    transcript: list[dict[str, Any]] = []

    def add(stage, agent, message, ids=None):
        transcript.append({"stage": stage, "agent": agent,
                           "message": message, "requirementIds": ids or []})

    add("proposer", "Requirements",
        f"I extracted {counts['confirmed']} confirmed requirement(s) with verbatim evidence"
        + (f", starting with “{_truncate(confirmed[0]['title'], 80)}”." if confirmed else "."),
        [r["id"] for r in confirmed[:5]])
    if tech:
        add("proposer", "Tech Advisor",
            f"Proposed stack: {'; '.join(t.get('choice','') for t in tech[:3])}. "
            "Matched to detected scope: " + (", ".join(features) or "general web project") + ".")
    # Challenge round — Missing vs Tech, Ambiguity vs Requirements.
    hot = [r for r in missing if re.search(
        r"payment|admin|account|login|notification|budget|deadline", r.get("title", ""), re.I)]
    for req in (hot or missing)[:3]:
        add("challenge", "Missing Info",
            f"Challenge to Tech Advisor: “{_truncate(req['title'], 80)}” is undecided. "
            "Building the proposed stack before this is answered risks rework — it must become a client question, not an assumption.",
            [req["id"]])
    for req in unclear[:2]:
        add("challenge", "Ambiguity",
            f"Challenge to Requirements: “{_truncate(req['title'], 80)}” is stated but unmeasurable. "
            "It cannot enter the baseline until the client picks a concrete option.",
            [req["id"]])
    for req in assumed[:2]:
        add("challenge", "Evidence Auditor",
            f"“{_truncate(req['title'], 80)}” is implied, not stated. It stays Assumed/Risky — "
            "never upgraded to Confirmed without human approval.",
            [req["id"]])
    for req in contradictory[:2]:
        add("challenge", "Evidence Auditor",
            f"Contradiction: “{_truncate(req['title'], 80)}” — both sides are quoted from the client; a human must pick one before either enters the baseline.",
            [req["id"]])
    if suggested:
        add("challenge", "Supervisor",
            f"{counts['suggested']} suggested item(s) are BriefBuddy proposals, not client scope — they stay Suggested until a human adopts them.",
            [r["id"] for r in suggested[:5]])
    if out:
        add("challenge", "Supervisor",
            f"{counts['out_of_scope']} item(s) were explicitly deferred/excluded by the client. "
            "They are recorded as Out of Scope so re-adding them later is visible scope change.",
            [r["id"] for r in out[:5]])
    add("rebuttal", "Tech Advisor",
        "Accepted: undecided items become clarification questions, assumptions stay labelled, "
        "and the stack recommendation is conditional on those answers. No silent invention.")
    add("rebuttal", "Supervisor",
        f"Revision: baseline = {counts['confirmed']} confirmed; {len(questions)} question(s) issued for "
        f"{counts['unclear']} unclear + {counts['missing']} missing + {counts['assumed']} assumed item(s).")
    dissent = (
        [f"Unresolved assumption: {r['title']}" for r in assumed[:4]]
        + [f"Unresolved ambiguity: {r['title']}" for r in unclear[:4]]
    )
    verdict = (
        f"Auditor verdict: {counts['confirmed']} confirmed with evidence, "
        f"{counts['unclear']} unclear, {counts['missing']} missing, "
        f"{counts['assumed']} assumed/risky, {counts['out_of_scope']} out of scope. "
        "Only evidence-backed items reach the baseline; dissent is recorded below."
    )
    add("verdict", "Evidence Auditor", verdict)
    return {"transcript": transcript, "verdict": verdict, "dissent": dissent,
            "source": "deterministic debate from agent findings"}


# ------------------------------------------------------------- dependencies

CONCEPTS: list[tuple[str, re.Pattern]] = [
    ("accounts", re.compile(r"\b(login|account|sign ?up|register|otp|password|user)\b", re.I)),
    ("roles", re.compile(r"\b(role|permission|admin|staff|owner)\b", re.I)),
    ("admin", re.compile(r"\b(admin|dashboard|panel|manage|reports?)\b", re.I)),
    ("catalogue", re.compile(r"\b(menu|catalog|catalogue|product|listing|gallery|item)\b", re.I)),
    ("cart", re.compile(r"\b(cart|checkout|order|ordering)\b", re.I)),
    ("payments", re.compile(r"\b(payment|pay|upi|checkout|invoice|billing|refund)\b", re.I)),
    ("orders", re.compile(r"\b(order|booking|appointment|reservation)\b", re.I)),
    ("notifications", re.compile(r"\b(notification|email|sms|whatsapp|reminder|alert)\b", re.I)),
    ("content", re.compile(r"\b(content|photo|image|blog|page|text)\b", re.I)),
    ("search", re.compile(r"\b(search|filter|browse|sort)\b", re.I)),
]

# (from_concept, to_concept, kind, reason) — from depends on / conflicts to
CONCEPT_EDGES = [
    ("admin", "accounts", "depends-on", "Admin access needs accounts to sign in"),
    ("admin", "roles", "depends-on", "Admin powers need role/permission rules"),
    ("roles", "accounts", "depends-on", "Roles attach to user accounts"),
    ("cart", "catalogue", "depends-on", "Cart/checkout needs a catalogue to buy from"),
    ("payments", "cart", "depends-on", "Payments settle a cart/order total"),
    ("payments", "orders", "depends-on", "Payment confirmation updates order state"),
    ("orders", "notifications", "depends-on", "Order/booking changes trigger notifications"),
    ("orders", "accounts", "depends-on", "Order history and tracking need accounts (or guest rules)"),
    ("search", "catalogue", "depends-on", "Search/filter runs over the catalogue"),
    ("content", "admin", "depends-on", "Someone must manage content via admin"),
    ("notifications", "accounts", "depends-on", "Notifications need a reachable user identity/contact"),
]


def _concepts_of(req: dict[str, Any]) -> set[str]:
    text = f"{req.get('title','')} {req.get('detail','')} {req.get('evidence','')}"
    return {name for name, pattern in CONCEPTS if pattern.search(text)}


def build_dependencies(requirements) -> dict[str, Any]:
    nodes = []
    for req in requirements:
        orphan = req.get("type") in ("confirmed", "unclear", "assumed", "out_of_scope") \
            and not str(req.get("evidence") or "").strip()
        nodes.append({"id": req.get("id"), "title": req.get("title", ""),
                      "type": req.get("type", ""), "orphan": bool(orphan),
                      "evidence": req.get("evidence", "")})
    first_by_concept: dict[str, str] = {}
    for req in requirements:
        if req.get("type") == "out_of_scope":
            continue
        for concept in _concepts_of(req):
            first_by_concept.setdefault(concept, str(req.get("id")))
    edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    def add_edge(frm, to, kind, reason):
        if not frm or not to or frm == to:
            return
        key = (frm, to, kind)
        if key in seen or len(edges) >= 40:
            return
        seen.add(key)
        edges.append({"fromId": frm, "toId": to, "kind": kind, "reason": reason})

    for frm_c, to_c, kind, reason in CONCEPT_EDGES:
        add_edge(first_by_concept.get(frm_c), first_by_concept.get(to_c), kind, reason)
    # Derived-from: unclear/assumed sharing evidence with a confirmed item.
    confirmed = _by_type(requirements, "confirmed")
    for req in requirements:
        if req.get("type") in ("unclear", "assumed") and req.get("evidence"):
            for conf in confirmed:
                if conf.get("evidence") and conf["evidence"] == req["evidence"]:
                    add_edge(str(req["id"]), str(conf["id"]), "derived-from",
                             "Derived from the same client sentence as this confirmed item")
                    break
    # Conflicts: guest access vs mandatory login; out-of-scope vs confirmed overlap.
    text_all = " ".join(f"{r.get('title','')} {r.get('evidence','')}" for r in requirements)
    if re.search(r"\bguest\b", text_all, re.I) and re.search(r"\b(login|sign ?up|account)\b", text_all, re.I):
        guest = next((r for r in requirements if "guest" in f"{r.get('title','')} {r.get('evidence','')}".lower()), None)
        login = next((r for r in requirements if re.search(r"login|account", f"{r.get('title','')}", re.I)), None)
        if guest and login:
            add_edge(str(guest["id"]), str(login["id"]), "conflicts-with",
                     "Guest access conflicts with mandatory accounts — decide one model")
    for out_req in _by_type(requirements, "out_of_scope"):
        out_tokens = tokens(out_req.get("evidence", ""))
        for conf in confirmed:
            overlap = out_tokens & tokens(f"{conf.get('title','')} {conf.get('evidence','')}")
            if len(overlap) >= 3:
                add_edge(str(out_req["id"]), str(conf["id"]), "conflicts-with",
                         "Deferred/excluded item overlaps confirmed scope — check the baseline")
                break
    orphans = [n["id"] for n in nodes if n["orphan"]]
    return {"nodes": nodes, "edges": edges, "orphans": orphans}


# --------------------------------------------------------------------- risk

def risk_assessment(requirements, questions, features) -> dict[str, Any]:
    counts = counts_of(requirements)
    answered = sum(1 for q in questions if str(q.get("answer") or "").strip())
    approved = sum(1 for r in requirements if r.get("status") == "approved")
    readiness = 100
    readiness -= counts["unclear"] * 3
    readiness -= counts["missing"] * 2
    readiness -= counts["assumed"] * 3
    readiness -= counts["contradictory"] * 5
    readiness -= round(max(0, len(questions) - answered) * 0.5)
    readiness += min(15, approved * 2 + answered * 1)
    readiness = max(5, min(98, readiness))

    complexity_points = len(features) * 2 + counts["confirmed"] + counts["assumed"] * 2
    complexity = "Low" if complexity_points <= 10 else "Medium" if complexity_points <= 22 else "High"

    titles = " ".join(r.get("title", "") for r in requirements).lower()
    risks: list[dict[str, str]] = []
    def risk(area, level, detail):
        risks.append({"area": area, "level": level, "detail": detail})

    if counts["unclear"] >= 3:
        risk("Scope", "High", f"{counts['unclear']} unclear items — vague wording will become rework if not clarified.")
    elif counts["unclear"]:
        risk("Scope", "Medium", f"{counts['unclear']} unclear item(s) need concrete decisions.")
    if counts["contradictory"]:
        risk("Scope", "High",
             f"{counts['contradictory']} contradictory item(s) state conflicting requirements — resolve before build.")
    if counts["assumed"]:
        risk("Scope", "High" if counts["assumed"] >= 4 else "Medium",
             f"{counts['assumed']} assumed/risky item(s) are implied but unapproved — classic scope-creep source.")
    if "deadline" in titles or "timeline" in titles:
        risk("Timeline", "High", "Deadline is missing or vague ('soon') — no credible delivery date can be promised yet.")
    if "budget" in titles:
        risk("Timeline", "Medium", "Budget is undecided — stack/hosting choices cannot be locked.")
    if re.search(r"payment|upi|checkout", titles):
        risk("Technical", "Medium", "Payments add gateway, webhook, refund and compliance work beyond the happy path.")
    if re.search(r"whatsapp|integration|third-party|maps|api", titles):
        risk("Dependency", "Medium", "Third-party integrations (WhatsApp/maps/APIs) depend on external approval, keys and per-use costs.")
    if counts["missing"] >= 6:
        risk("Dependency", "High", f"{counts['missing']} missing decisions — content, hosting, admin and maintenance ownership are open.")
    elif counts["missing"]:
        risk("Dependency", "Medium", f"{counts['missing']} missing decision(s) still open.")
    if not risks:
        risk("Scope", "Low", "Brief is unusually complete; remaining risk is mainly execution.")
    return {
        "readinessScore": readiness,
        "complexity": complexity,
        "complexityPoints": complexity_points,
        "risks": risks[:6],
        "caveat": "Indicative only — scores are derived from unclear/missing/assumed counts and detected features, not a cost or timeline guarantee.",
    }


# ------------------------------------------------------------------ what-if

WHAT_IF_OPTIONS: list[dict[str, Any]] = [
    {"key": "add_payments", "label": "Add online payments (UPI/cards)", "scope": 3, "complexity": 4, "risk": 3,
     "dependencies": ["Payment gateway + webhooks", "Refunds/invoices", "Order state machine"]},
    {"key": "add_mobile", "label": "Add Android + iOS mobile app", "scope": 4, "complexity": 6, "risk": 4,
     "dependencies": ["App-store accounts & review", "Push notifications", "API versioning"]},
    {"key": "add_multilingual", "label": "Add multi-language support", "scope": 2, "complexity": 3, "risk": 2,
     "dependencies": ["Translation of all content", "Locale-aware UI", "Content ownership per language"]},
    {"key": "add_ai_chat", "label": "Add AI chat assistant", "scope": 3, "complexity": 5, "risk": 4,
     "dependencies": ["LLM API keys & cost", "Guardrails/evidence checks", "Fallback when AI is down"]},
    {"key": "add_notifications", "label": "Add WhatsApp/email notifications", "scope": 2, "complexity": 3, "risk": 2,
     "dependencies": ["WhatsApp Business approval", "Opt-in consent", "Per-message cost"]},
    {"key": "add_admin", "label": "Add admin dashboard", "scope": 3, "complexity": 4, "risk": 2,
     "dependencies": ["Admin accounts & roles", "Audit trail", "Data management screens"]},
    {"key": "drop_admin", "label": "Drop admin dashboard", "scope": -3, "complexity": -3, "risk": 1,
     "dependencies": ["Content updates fall back to the developer", "Slower day-to-day changes"]},
    {"key": "drop_accounts", "label": "Drop user accounts (guest only)", "scope": -2, "complexity": -3, "risk": 2,
     "dependencies": ["No order history/personalisation", "Guest checkout rules needed"]},
]


def what_if(requirements, questions, features, selected_keys) -> dict[str, Any]:
    base_risk = risk_assessment(requirements, questions, features)
    baseline_scope = sum(1 for r in requirements
                           if r.get("type") in ("confirmed", "assumed")
                           and r.get("status") != "rejected")
    chosen = [o for o in WHAT_IF_OPTIONS if o["key"] in set(selected_keys or [])]
    scope_delta = sum(o["scope"] for o in chosen)
    complexity_delta = sum(o["complexity"] for o in chosen)
    risk_delta = sum(o["risk"] for o in chosen)
    projected_points = max(0, base_risk["complexityPoints"] + complexity_delta)
    projected_complexity = "Low" if projected_points <= 10 else "Medium" if projected_points <= 22 else "High"
    projected_readiness = max(5, min(98, base_risk["readinessScore"] - risk_delta * 2 - max(0, scope_delta)))
    return {
        "options": WHAT_IF_OPTIONS,
        "selected": [o["key"] for o in chosen],
        "baseline": {"scopeItems": baseline_scope, "complexity": base_risk["complexity"],
                     "complexityPoints": base_risk["complexityPoints"],
                     "readinessScore": base_risk["readinessScore"]},
        "projected": {"scopeItems": max(0, baseline_scope + scope_delta),
                      "complexity": projected_complexity,
                      "complexityPoints": projected_points,
                      "readinessScore": projected_readiness},
        "deltas": {"scope": scope_delta, "complexity": complexity_delta, "risk": risk_delta},
        "newDependencies": [d for o in chosen for d in o["dependencies"]],
        "caveat": base_risk["caveat"],
    }


# ------------------------------------------------------------ scope creep

def scope_creep(requirements, message: str) -> dict[str, Any]:
    """Compare a new client message against the approved/confirmed baseline."""
    baseline = [r for r in requirements
                if r.get("status") != "rejected"
                and (r.get("status") == "approved" or r.get("type") == "confirmed")]
    deferred = _by_type(requirements, "out_of_scope")
    covered, flagged = [], []
    for sentence in split_sentences(message):
        s_tokens = tokens(sentence)
        if not s_tokens:
            continue
        best, best_overlap = None, 0.0
        for req in baseline:
            r_tokens = tokens(f"{req.get('title','')} {req.get('detail','')} {req.get('evidence','')}")
            if not r_tokens:
                continue
            overlap = len(s_tokens & r_tokens) / max(1, min(len(s_tokens), len(r_tokens)))
            if overlap > best_overlap:
                best, best_overlap = req, overlap
        deferred_hit = next(
            (r for r in deferred
             if len(s_tokens & tokens(r.get("evidence", ""))) >= 3), None)
        if deferred_hit:
            flagged.append({"text": sentence, "verdict": "previously-deferred",
                            "reason": "This was explicitly deferred/out of scope in the original brief — re-adding it is a scope change.",
                            "matchedRequirementId": deferred_hit.get("id")})
        elif best and best_overlap >= 0.3:
            covered.append({"text": sentence, "verdict": "already-covered",
                            "reason": f"Matches baseline item “{_truncate(best.get('title',''), 70)}”.",
                            "matchedRequirementId": best.get("id")})
        else:
            flagged.append({"text": sentence, "verdict": "out-of-baseline",
                            "reason": "No matching approved/confirmed requirement — treat as new scope: estimate, approve, then add.",
                            "matchedRequirementId": None})
    return {"covered": covered, "flagged": flagged,
            "baselineItems": len(baseline),
            "summary": f"{len(flagged)} out-of-baseline addition(s), {len(covered)} already covered."}


# ---------------------------------------------------------------------- Q&A

def answer_question(project: dict[str, Any], question: str) -> dict[str, Any]:
    """Grounded retrieval answer with evidence citations (fallback path)."""
    requirements = [r for r in project.get("requirements") or [] if isinstance(r, dict)]
    questions = [q for q in project.get("questions") or [] if isinstance(q, dict)]
    q_tokens = tokens(question)
    scored = []
    for req in requirements:
        r_tokens = tokens(f"{req.get('title','')} {req.get('detail','')} {req.get('evidence','')}")
        score = len(q_tokens & r_tokens)
        if score:
            scored.append((score, req))
    scored.sort(key=lambda pair: -pair[0])
    top = [req for _, req in scored[:4]]
    citations = [{"requirementId": r.get("id"), "title": r.get("title", ""),
                  "type": r.get("type", ""), "evidence": r.get("evidence", "")}
                 for r in top]
    answers = {str(q.get("requirementId")): q.get("answer") for q in questions if q.get("answer")}
    if not top:
        open_qs = [q.get("question") for q in questions if not q.get("answer")][:3]
        answer = ("The analysed brief does not cover that yet — nothing in the confirmed, "
                  "unclear, missing, assumed or out-of-scope items matches your question. "
                  "Treat it as an open decision, not an agreed requirement.")
        if open_qs:
            answer += " Related open questions: " + "; ".join(str(q) for q in open_qs)
        return {"answer": answer, "citations": [], "source": "grounded retrieval (no match)"}
    parts = []
    for req in top:
        line = f"[{req.get('type')}] {req.get('title')}"
        if answers.get(str(req.get("id"))):
            line += f" — client answered: {answers[str(req.get('id'))]}"
        if req.get("evidence"):
            line += f" (evidence: “{_truncate(req['evidence'], 140)}”)"
        parts.append(line)
    answer = "Based on the analysed brief:\n" + "\n".join(f"• {p}" for p in parts)
    if any(r.get("type") in ("unclear", "missing", "assumed") for r in top):
        answer += ("\nNote: items marked unclear/missing/assumed are not agreed scope yet — "
                   "they need a client answer or approval first.")
    return {"answer": answer, "citations": citations,
            "source": "grounded retrieval over requirements + evidence"}


# ---------------------------------------------------------- 17-section brief

BRIEF_SECTION_TITLES = [
    "Project overview", "Goals & objectives", "Target users / personas",
    "Confirmed requirements", "Unclear items & open questions",
    "Missing requirements", "Out of scope", "User roles & permissions",
    "Core user flows", "Feature list (prioritised)",
    "Technical recommendations", "Architecture overview",
    "Dependencies & integrations", "Risks & mitigations",
    "Assumptions log", "Acceptance criteria / checklist",
    "Decision & approval record",
]


def _req_lines(items, answers=None):
    lines = []
    for req in items:
        line = f"{req.get('title','')}"
        if req.get("status") not in (None, "", "pending"):
            line += f" ({req['status']})"
        lines.append(line)
        if answers and answers.get(str(req.get("id"))):
            lines.append(f"  Client answer: {answers[str(req.get('id'))]}")
        if req.get("evidence"):
            lines.append(f"  Evidence: “{req['evidence']}”")
        if req.get("conflicts_with_evidence"):
            lines.append(
                f"  Conflicting evidence: “{req['conflicts_with_evidence']}”")
    return lines or ["None recorded."]


def brief_sections(project: dict[str, Any]) -> list[dict[str, Any]]:
    """The PPT's 17-section brief, filled from analysis data (TBD = honest)."""
    requirements = [r for r in project.get("requirements") or [] if isinstance(r, dict)]
    questions = [q for q in project.get("questions") or [] if isinstance(q, dict)]
    tech = [t for t in project.get("tech") or [] if isinstance(t, dict)]
    features = [str(f) for f in project.get("features") or [] if str(f).strip()]
    ledger = [e for e in project.get("ledger") or [] if isinstance(e, dict)]
    answers = {str(q.get("requirementId")): str(q.get("answer")).strip()
               for q in questions if str(q.get("answer") or "").strip()}
    confirmed = [r for r in _by_type(requirements, "confirmed") if r.get("status") != "rejected"]
    unclear = _by_type(requirements, "unclear")
    missing = _by_type(requirements, "missing")
    assumed = _by_type(requirements, "assumed")
    out = _by_type(requirements, "out_of_scope")
    contradictory = _by_type(requirements, "contradictory")
    suggested = _by_type(requirements, "suggested")
    risk = project.get("risk") if isinstance(project.get("risk"), dict) else \
        risk_assessment(requirements, questions, features)
    deps = project.get("dependencies") if isinstance(project.get("dependencies"), dict) else \
        build_dependencies(requirements)
    by_id = {str(r.get("id")): r for r in requirements}
    original = str(project.get("request") or "").strip()
    users_answer = next((a for qid, a in answers.items()
                         if "user" in str(by_id.get(qid, {}).get("title", "")).lower()), "")

    sections: list[list[str]] = []
    sections.append([
        str(project.get("summary") or "TBD — summary pending analysis."),
        *( [f"Detected scope: {', '.join(features)}"] if features else [] ),
        *( [f"Original client request: “{original}”"] if original else [] ),
    ])
    sections.append(
        [f"Deliver: {f}" for f in features]
        or ["TBD — goals to confirm with the client."])
    sections.append([users_answer] if users_answer else
                    ["TBD — target users/personas not yet confirmed (see open questions)."])
    sections.append(_req_lines(confirmed, answers))
    open_lines = _req_lines(unclear, answers) if unclear else []
    if contradictory:
        open_lines.append("Contradictory items (conflicting client statements — resolve before build):")
        open_lines += _req_lines(contradictory, answers)
    if not open_lines:
        open_lines = ["None recorded."]
    for q in questions:
        if not str(q.get("answer") or "").strip():
            open_lines.append(f"Open question: {q.get('question','')}")
    sections.append(open_lines)
    sections.append(_req_lines(missing, answers))
    sections.append(_req_lines(out) if out else
                    ["Nothing explicitly excluded yet — confirm exclusions with the client."])
    role_lines = []
    blob = " ".join(f"{r.get('title','')} {r.get('evidence','')}" for r in requirements).lower()
    if re.search(r"login|account|sign ?up", blob):
        role_lines.append("Registered users — account-based access (exact permissions TBD).")
    if re.search(r"admin|dashboard|staff|owner", blob):
        role_lines.append("Admin/owner — manages content, orders/bookings and settings (role split TBD).")
    if re.search(r"guest", blob):
        role_lines.append("Guests — limited access without an account (boundaries TBD).")
    sections.append(role_lines or ["TBD — roles & permissions not yet decided."])
    flow_lines = []
    if re.search(r"order|cart|checkout|shop|store|menu|catalog", blob):
        flow_lines.append("Browse catalogue/menu → add to cart → checkout → pay → order confirmation.")
    if re.search(r"book|appointment|reservation|slot", blob):
        flow_lines.append("Choose service/slot → enter details → confirm booking → reminder.")
    if re.search(r"login|account|sign ?up", blob):
        flow_lines.append("Sign up / log in → use personalised features → manage profile.")
    if re.search(r"admin|dashboard", blob):
        flow_lines.append("Admin logs in → reviews orders/bookings → updates content/prices.")
    sections.append(flow_lines or ["TBD — core flows to map once scope is confirmed."])
    feature_lines = [f"Must: {r.get('title','')}" for r in confirmed[:10]]
    feature_lines += [f"Should (assumed, needs approval): {r.get('title','')}" for r in assumed[:5]]
    feature_lines += [f"Could (unclear, needs decision): {r.get('title','')}" for r in unclear[:5]]
    feature_lines += [f"Suggested by BriefBuddy (not client scope, adopt explicitly): {r.get('title','')}" for r in suggested[:5]]
    feature_lines += [f"Blocked (contradictory, resolve first): {r.get('title','')}" for r in contradictory[:5]]
    sections.append(feature_lines or ["TBD — no confirmed features yet."])
    sections.append([f"{t.get('area','')}: {t.get('choice','')} — {t.get('reason','')}"
                     for t in tech] or ["TBD — tech recommendations pending."])
    sections.append([
        "React + Vite + Tailwind CSS + shadcn/ui frontend; Python FastAPI backend; "
        "LangGraph multi-agent workflow with Google Gemini; MongoDB for project data; "
        "Redis for caching/coordination; WebSockets for real-time updates; "
        "SHA-256 hash-chained decision ledger; ReportLab PDF generation.",
        *( [f"Project-specific: {'; '.join(t.get('choice','') for t in tech[:4])}"] if tech else [] ),
    ])
    dep_lines = []
    for edge in deps.get("edges") or []:
        frm = by_id.get(str(edge.get("fromId")), {}).get("title", edge.get("fromId"))
        to = by_id.get(str(edge.get("toId")), {}).get("title", edge.get("toId"))
        dep_lines.append(f"{frm} —{edge.get('kind')}→ {to}: {edge.get('reason','')}")
    if deps.get("orphans"):
        dep_lines.append(f"Orphan requirements (no evidence): {', '.join(deps['orphans'])} — verify or remove.")
    sections.append(dep_lines or ["No dependencies detected yet — TBD after clarification."])
    risk_lines = [f"Readiness score: {risk.get('readinessScore')}/100 · Complexity: {risk.get('complexity')}"]
    risk_lines += [f"[{r.get('area')} · {r.get('level')}] {r.get('detail')}"
                   for r in risk.get("risks") or []]
    risk_lines.append(str(risk.get("caveat", "")))
    sections.append(risk_lines)
    assumption_lines = _req_lines(assumed, answers) if assumed else []
    if suggested:
        assumption_lines.append("Suggested items (BriefBuddy proposals, not agreed scope):")
        assumption_lines += _req_lines(suggested, answers)
    sections.append(assumption_lines or
                     ["No assumptions logged — implied needs will appear here for approval."])
    checklist = [f"☐ {r.get('title','')}" for r in confirmed]
    checklist += [f"☐ Answered: {q.get('question','')} → {q.get('answer')}"
                  for q in questions if str(q.get("answer") or "").strip()]
    checklist.append("☐ Client sign-off on this brief before development starts.")
    sections.append(checklist)
    decision_lines = []
    for req in requirements:
        if req.get("status") in ("approved", "rejected"):
            decision_lines.append(f"{req['status'].capitalize()}: {req.get('title','')}")
    if ledger:
        decision_lines.append(
            f"SHA-256 ledger: {len(ledger)} entr{'y' if len(ledger)==1 else 'ies'}, "
            f"latest hash {ledger[-1].get('hash','')}")
        decision_lines += [f"#{e.get('index')} {e.get('action')} — {e.get('detail','')}"
                           for e in ledger]
    sections.append(decision_lines or ["No approvals recorded yet — decisions will be logged here."])

    return [{"number": i + 1, "title": BRIEF_SECTION_TITLES[i], "lines": sections[i]}
            for i in range(17)]


# ============================================================ LLM intelligence
# Gemini is the intelligence layer across proposal generation, the
# Virtual Boardroom, change-impact analysis, quality generation and
# debate. Every Gemini path routes through llm_structured() below and
# has a deterministic fallback; callers label each output
# source="gemini" | "deterministic".
#
# Routing order (defensive — backend/llm_gateway.py is built
# concurrently and may not exist yet):
#   1. backend.llm_gateway — assumed interface:
#        gateway.generate_structured(system, user, schema_model)
#            -> (obj, metadata)
#      where `gateway` is an LLMGateway instance/class or module-level
#      generate_structured; sync or async; obj is a schema_model
#      instance or a dict validating against it; metadata is a dict
#      that may carry model / token usage / cost fields.
#   2. backend.gemini_client.call_json (key only from GEMINI_API_KEY).
#   3. None -> caller uses its deterministic engine.
# Structured output is always Pydantic-validated, and evidence
# references are validated against the real project data
# (validate_evidence_refs) — fabricated ids/quotes are rejected.

import asyncio as _asyncio
import inspect as _inspect
from datetime import datetime, timezone as _timezone
from typing import Optional as _Optional


def now_iso() -> str:
    return datetime.now(_timezone.utc).isoformat()


def normalize_project(project: Any) -> dict[str, Any]:
    """Accept a flat project or one nesting the analysis under result."""
    merged = dict(project or {}) if isinstance(project, dict) else {}
    result = merged.get("result")
    if isinstance(result, dict):
        for key, value in result.items():
            merged.setdefault(key, value)
    return merged


def requirements_of(project: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in normalize_project(project).get("requirements") or []
            if isinstance(r, dict) and r.get("id")]


def questions_of(project: dict[str, Any]) -> list[dict[str, Any]]:
    return [q for q in normalize_project(project).get("questions") or []
            if isinstance(q, dict)]


def tech_of(project: dict[str, Any]) -> list[dict[str, Any]]:
    return [t for t in normalize_project(project).get("tech") or []
            if isinstance(t, dict)]


def features_of(project: dict[str, Any]) -> list[str]:
    return [str(f) for f in normalize_project(project).get("features") or []
            if str(f).strip()]


def by_type(requirements: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return _by_type(requirements, kind)


def validate_evidence_refs(refs: Any, project: dict[str, Any]) -> tuple[list[dict[str, Any]], list[Any]]:
    """Split LLM evidence refs into (valid, rejected).

    A ref is valid only if its requirement_id exists in the project
    and, when a quote is supplied, the quote appears verbatim in that
    requirement's evidence/detail/title or the original request.
    Fabricated evidence is rejected, never silently kept.
    """
    data = normalize_project(project)
    reqs = {str(r["id"]): r for r in requirements_of(data)}
    request_text = str(data.get("request") or "")
    valid: list[dict[str, Any]] = []
    rejected: list[Any] = []
    for ref in refs or []:
        if isinstance(ref, str):
            ref = {"requirement_id": ref}
        if not isinstance(ref, dict):
            rejected.append(ref)
            continue
        rid = str(ref.get("requirement_id") or ref.get("requirementId") or ref.get("id") or "")
        req = reqs.get(rid)
        if req is None:
            rejected.append(ref)
            continue
        quote = str(ref.get("quote") or ref.get("evidence") or "").strip()
        if quote:
            haystacks = [str(req.get("evidence") or ""), str(req.get("detail") or ""),
                         str(req.get("title") or ""), request_text]
            if not any(quote in h for h in haystacks):
                rejected.append(ref)
                continue
        valid.append({"requirement_id": rid, "quote": quote or str(req.get("evidence") or "")})
    return valid, rejected


def _gemini_schema(schema_model: Any) -> dict[str, Any]:
    """Convert a Pydantic model's JSON schema to Gemini's subset."""
    raw = schema_model.model_json_schema()
    defs = raw.pop("$defs", {}) or {}

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                name = str(node["$ref"]).rsplit("/", 1)[-1]
                return resolve(defs.get(name, {}))
            out = {}
            for key, value in node.items():
                if key in ("title", "default", "additionalProperties", "examples"):
                    continue
                if key == "anyOf":
                    non_null = [v for v in value if v != {"type": "null"}]
                    if len(non_null) == 1:
                        return resolve(non_null[0])
                out[key] = resolve(value)
            return out
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(raw)


def _meta_from_gateway(metadata: Any) -> dict[str, Any]:
    meta = dict(metadata) if isinstance(metadata, dict) else {}
    usage = meta.get("usage") if isinstance(meta.get("usage"), dict) else {}
    return {
        "source": "gemini",
        "provider": meta.get("provider", "llm_gateway"),
        "model": meta.get("model"),
        "tokens": meta.get("tokens", usage.get("total_tokens", usage.get("totalTokens"))),
        "input_tokens": meta.get("input_tokens", usage.get("input_tokens", usage.get("promptTokenCount"))),
        "output_tokens": meta.get("output_tokens", usage.get("output_tokens", usage.get("candidatesTokenCount"))),
        # Cost only when the gateway actually reports it — never invented.
        "cost": meta.get("cost", meta.get("cost_usd")),
        "cost_usd": meta.get("cost_usd", meta.get("cost")),
        "cost_basis": meta.get("cost_basis"),
        "latency_ms": meta.get("latency_ms"),
        "attempts": meta.get("attempts"),
        "purpose": meta.get("purpose"),
        "estimated_input_tokens": meta.get("estimated_input_tokens"),
        "estimated_output_tokens": meta.get("estimated_output_tokens"),
        "injection_suspected": meta.get("injection_suspected"),
        "evidence_blanked": meta.get("evidence_blanked"),
    }


async def llm_structured(system: str, user: str, schema_model: Any,
                         purpose: str = "intelligence") -> tuple[_Optional[Any], dict[str, Any]]:
    """One structured Gemini call via gateway -> gemini_client -> None.

    Returns (validated_obj_or_None, metadata). Metadata always carries
    source="gemini"|"deterministic"; token/cost fields are populated
    only when the provider reports them (gemini_client does not, so
    they stay None there — honestly unknown, not fabricated).
    """
    # 1) Centralised LLMGateway, imported defensively.
    try:
        import importlib

        llm_gateway = importlib.import_module("backend.llm_gateway")
    except Exception:
        llm_gateway = None  # type: ignore
    if llm_gateway is not None:
        try:
            gateway = getattr(llm_gateway, "gateway", None) \
                or getattr(llm_gateway, "LLMGateway", None) \
                or llm_gateway
            if _inspect.isclass(gateway):
                gateway = gateway()
            generate = getattr(gateway, "generate_structured", None)
            if generate is not None:
                try:
                    result = generate(system, user, schema_model, purpose=purpose)
                except TypeError:
                    result = generate(system, user, schema_model)
                if _inspect.isawaitable(result):
                    result = await result
                obj, metadata = result if isinstance(result, tuple) else (result, {})
                if obj is not None:
                    if not isinstance(obj, schema_model):
                        obj = schema_model.model_validate(obj)
                    return obj, _meta_from_gateway(metadata)
        except Exception:
            pass  # fall through to gemini_client / deterministic

    # 2) Direct Gemini client (key only from GEMINI_API_KEY env).
    try:
        from . import gemini_client

        if gemini_client.is_configured():
            raw = await gemini_client.call_json(system, user, _gemini_schema(schema_model))
            obj = schema_model.model_validate(raw)
            usage = gemini_client.last_usage() if hasattr(gemini_client, "last_usage") else {}
            return obj, {
                "source": "gemini", "provider": "gemini_client",
                "model": gemini_client.last_model_used(), "purpose": purpose,
                "tokens": usage.get("totalTokenCount"),
                "input_tokens": usage.get("promptTokenCount"),
                "output_tokens": usage.get("candidatesTokenCount"),
                "cost": None, "cost_usd": None, "latency_ms": None,
                "note": "cost unknown without configured price env vars",
            }
    except Exception:
        pass

    # 3) Deterministic fallback is the caller's job.
    return None, {"source": "deterministic", "provider": None, "model": None,
                  "tokens": None, "input_tokens": None, "output_tokens": None,
                  "cost": None, "latency_ms": None}


def project_context(project: dict[str, Any], max_chars: int = 9000) -> str:
    """Compact, synthetic-safe context block for LLM prompts.

    Only the project's own analysis data (ids, titles, types, evidence
    quotes, questions/answers, tech, features) — the model is told to
    cite requirement ids from this list and nothing else.
    """
    data = normalize_project(project)
    lines = [f"Project title: {data.get('title') or 'Untitled project'}",
             f"Summary: {data.get('summary') or 'Pending/TBD'}"]
    if data.get("request"):
        lines.append(f"Original client request: {data['request']}")
    if features_of(data):
        lines.append("Features: " + "; ".join(features_of(data)))
    lines.append("Requirements (cite ONLY these ids; quote evidence verbatim):")
    for req in requirements_of(data):
        line = f"- [{req.get('id')}] ({req.get('type')}/{req.get('status', 'pending')}) {req.get('title', '')}"
        if req.get("detail"):
            line += f" — {req['detail']}"
        if req.get("evidence"):
            line += f' Evidence: "{req["evidence"]}"'
        lines.append(line)
    for q in questions_of(data):
        answer = str(q.get("answer") or "").strip()
        lines.append(f"Question [{q.get('id')}] for {q.get('requirementId')}: "
                     f"{q.get('question', '')} Answer: {answer or 'unanswered'}")
    for t in tech_of(data):
        lines.append(f"Tech: {t.get('area', '')}: {t.get('choice', '')} — {t.get('reason', '')}")
    return "\n".join(lines)[:max_chars]


LLM_GROUNDING_RULES = (
    "You are part of BriefBuddy, an evidence-backed project-brief system. "
    "Use ONLY the project data supplied. Cite requirement ids exactly as "
    "given and quote evidence verbatim; never invent requirements, dates, "
    "budgets, prices, users or decisions. Anything unknown must be stated "
    "as 'Pending/TBD'. Output structured arguments only — no chain-of-thought. "
    "Your output is advisory; human approval is never granted by you."
)


async def build_debate_with_gemini(requirements, questions, tech, features,
                                   project: _Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Debate Arena transcript: Gemini-enriched when available.

    Falls back to the deterministic build_debate(); every transcript
    entry's requirementIds are validated against real ids, and entries
    citing only fabricated ids are dropped. (Wiring into agents/main
    is owned by the engineer modifying those files.)
    """
    from pydantic import BaseModel, Field

    class DebateEntry(BaseModel):
        stage: str
        agent: str
        message: str
        requirementIds: list[str] = Field(default_factory=list)

    class DebateOut(BaseModel):
        transcript: list[DebateEntry]
        verdict: str
        dissent: list[str] = Field(default_factory=list)

    deterministic = build_debate(requirements, questions, tech, features)
    data = normalize_project(project or {"requirements": requirements,
                                         "questions": questions, "tech": tech,
                                         "features": features})
    obj, meta = await llm_structured(
        LLM_GROUNDING_RULES + " Stage a bounded agent debate (proposer, "
        "challenge, rebuttal, verdict) about this brief.",
        project_context(data), DebateOut, purpose="debate")
    if obj is None or not obj.transcript:
        return {**deterministic, "source": "deterministic", "llm": meta}
    real_ids = {str(r.get("id")) for r in requirements}
    transcript = []
    for entry in obj.transcript[:20]:
        ids = [i for i in entry.requirementIds if i in real_ids]
        if entry.requirementIds and not ids:
            continue  # cited only fabricated ids — reject the entry
        transcript.append({"stage": entry.stage, "agent": entry.agent,
                           "message": entry.message, "requirementIds": ids})
    if not transcript:
        return {**deterministic, "source": "deterministic", "llm": meta}
    return {"transcript": transcript, "verdict": obj.verdict,
            "dissent": obj.dissent, "source": "gemini", "llm": meta}
