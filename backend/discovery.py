"""Discovery interview (Phase 3): domain decision trees + knowledge gaps.

Gemini is the intelligence layer when ``GEMINI_API_KEY`` is configured:
it generates domain-specific questions from the analysis and adapts
follow-ups to answers, always through :mod:`backend.llm_gateway`
(structured Pydantic output, injection safeguards, token/cost
metadata). Without a key — or on any Gemini failure — the
deterministic decision trees below drive the interview and every
result is labelled ``source="deterministic"``.

Sessions persist via :mod:`backend.store` (MongoDB or in-memory),
carry clarification provenance (who/when/source per answer), and
return a ledger-ready event for each answer.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from . import llm_gateway, store

MAX_GEMINI_QUESTIONS = 8
AMBIGUITY_TERMS = re.compile(
    r"\b(maybe|probably|possibly|not sure|unsure|soon|asap|some|many|"
    r"few|etc|whatever|normal|standard|simple|fast|cheap|later)\b", re.I)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class DiscoveryError(Exception):
    def __init__(self, status: int, message: str, code: str = "discovery_error"):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


# ----------------------------------------------------------- decision trees
# Each node: id, plain + technical phrasing (literacy adaptation),
# options (choice validation), priority, optional condition
# {question_id, in:[answers]} for conditional follow-ups.


def _q(qid, plain, technical, options, priority=50, condition=None,
       answer_type="choice", rationale=""):
    return {
        "id": qid, "question_plain": plain, "question_technical": technical,
        "options": options, "priority": priority, "condition": condition,
        "answer_type": answer_type, "rationale": rationale,
        "source": "deterministic",
    }


_YES_NO = ["Yes", "No", "Decide later"]

TREES: dict[str, list[dict[str, Any]]] = {
    "ecommerce": [
        _q("catalogue_size", "Roughly how many products will you sell at launch?",
           "What is the initial SKU count and catalogue structure?",
           ["Under 50", "50-500", "Over 500"], 90),
        _q("payments", "Should customers pay online, or pay when they receive the order?",
           "Which payment model: prepaid gateway, COD, or both?",
           ["Online payments", "Cash on delivery", "Both"], 95),
        _q("payment_methods", "Which online payment methods do you need?",
           "Which gateway methods (UPI, cards, net-banking, wallets)?",
           ["UPI only", "UPI + cards", "All major methods"], 80,
           condition={"question_id": "payments",
                      "in": ["Online payments", "Both"]}),
        _q("checkout_accounts", "Can customers buy as guests, or must they create an account first?",
           "Guest checkout vs mandatory registration at checkout?",
           ["Guest checkout", "Account required", "Both options"], 85),
        _q("delivery", "How will orders reach customers?",
           "Fulfilment model: own delivery, courier integration, pickup?",
           ["Own delivery", "Courier partner", "Store pickup", "Mixed"], 75),
        _q("inventory", "Who updates stock and prices, and how often?",
           "Inventory ownership and update cadence / ERP sync needs?",
           ["Owner, occasionally", "Staff, daily", "Sync with existing system"], 60),
        _q("returns", "What is your returns/refund policy?",
           "Returns window, refund SLA and reverse-logistics handling?",
           ["No returns", "7-day returns", "30-day returns", "Decide later"], 55),
    ],
    "booking": [
        _q("service_type", "What exactly can customers book?",
           "Bookable resource model: services, slots, seats, rooms?",
           ["Appointments", "Tables/seats", "Rooms", "Classes/events"], 90),
        _q("locations", "Is this for one location or several?",
           "Single vs multi-location scheduling and resource pooling?",
           ["One location", "Multiple locations"], 85),
        _q("location_rules", "Do locations have different timings or prices?",
           "Per-location calendars, pricing and capacity rules?",
           ["Same everywhere", "Different per location"], 70,
           condition={"question_id": "locations", "in": ["Multiple locations"]}),
        _q("advance_payment", "Should customers pay when booking, or at the visit?",
           "Prepayment/deposit policy and no-show handling?",
           ["Pay at booking", "Pay at visit", "Deposit only"], 90),
        _q("cancellation", "How late can customers cancel or reschedule?",
           "Cancellation window, refund and reschedule rules?",
           ["Anytime", "24 hours before", "No cancellation"], 80),
        _q("reminders", "Should customers get reminders before their booking?",
           "Reminder channels and timing (WhatsApp/SMS/email/push)?",
           ["WhatsApp", "SMS", "Email", "No reminders"], 65),
        _q("capacity", "How many bookings per day do you expect at launch?",
           "Expected daily booking volume and peak concurrency?",
           ["Under 20", "20-100", "Over 100"], 60),
    ],
    "saas": [
        _q("tenancy", "Will each customer company have its own separate workspace?",
           "Multi-tenancy model: shared DB with tenant isolation vs siloed?",
           ["Separate workspace per company", "Single shared space", "Not sure"], 95),
        _q("roles", "What kinds of users will sign in (admins, staff, customers)?",
           "RBAC roles and permission boundaries?",
           ["Admin + users", "Admin, managers, users", "Single user type"], 85),
        _q("billing", "How will customers pay for the software?",
           "Billing model: subscription tiers, usage-based, one-time?",
           ["Monthly subscription", "Yearly subscription", "Usage-based", "Free"], 90),
        _q("billing_tiers", "How many pricing plans do you plan?",
           "Plan tiers and feature-gating matrix?",
           ["One plan", "2-3 plans", "Custom per customer"], 70,
           condition={"question_id": "billing",
                      "in": ["Monthly subscription", "Yearly subscription"]}),
        _q("integrations", "Must it connect to tools your customers already use?",
           "Third-party integrations / public API / webhooks required?",
           ["Yes - specific tools", "API for later", "No integrations"], 65),
        _q("data_migration", "Is there existing customer data to import?",
           "Data migration sources, volume and format?",
           ["Yes - spreadsheets", "Yes - another system", "Start fresh"], 60),
    ],
    "mobile": [
        _q("platforms", "Which phones must the app work on?",
           "Target platforms: Android, iOS, or cross-platform?",
           ["Android only", "iOS only", "Both"], 95),
        _q("offline", "Should the app work without internet?",
           "Offline-first requirements and sync/conflict strategy?",
           ["Must work offline", "Online only is fine", "Partial offline"], 85),
        _q("push", "Do you need push notifications?",
           "Push notification use-cases and provider (FCM/APNs)?",
           _YES_NO, 70),
        _q("store_release", "Who will publish it on the app stores?",
           "Store accounts, review process and release ownership?",
           ["We have store accounts", "Need help setting up", "Internal distribution"], 65),
        _q("device_features", "Does it need camera, location or other phone features?",
           "Device APIs: camera, GPS, biometrics, Bluetooth, payments?",
           ["Camera", "Location", "Biometrics", "None"], 60),
    ],
    "portfolio": [
        _q("goal", "What should visitors do after seeing the portfolio?",
           "Primary conversion goal and CTA placement?",
           ["Contact / enquire", "Book a call", "Download resume", "Just showcase"], 90),
        _q("content_ready", "Is your work/content ready to publish?",
           "Content readiness: projects, images, copy, testimonials?",
           ["Ready", "Partially ready", "Needs creation"], 85),
        _q("updates", "How often will you add new work?",
           "CMS needs vs static build and update cadence?",
           ["Monthly", "Rarely", "Weekly"], 65),
        _q("cms", "Do you want to update it yourself without a developer?",
           "Headless CMS vs code-managed content?",
           _YES_NO, 70, condition={"question_id": "updates",
                                   "in": ["Monthly", "Weekly"]}),
        _q("domain", "Do you already have a domain name?",
           "Domain/hosting status and analytics/SEO requirements?",
           ["Yes", "No - need one", "Use a free subdomain"], 55),
    ],
    "enterprise": [
        _q("departments", "Which departments/teams will use this?",
           "Org units, user populations and access boundaries?",
           ["One team", "Multiple departments", "Whole organisation"], 90),
        _q("compliance", "Are there compliance or audit requirements?",
           "Regulatory scope (DPDP/GDPR/SOC2), audit trails, retention?",
           ["Audit trail needed", "Formal compliance", "Basic security only"], 95),
        _q("sso", "Should staff sign in with company accounts (SSO)?",
           "Identity provider integration (SAML/OIDC) requirements?",
           ["SSO required", "Email/password fine", "Decide later"], 85),
        _q("legacy", "Must it connect to existing internal systems?",
           "Legacy/ERP/CRM integration points and data flows?",
           ["Yes - named systems", "No", "Later phase"], 80),
        _q("rollout", "Will everyone switch at once, or in phases?",
           "Rollout strategy, training and change-management needs?",
           ["Phased rollout", "Big-bang launch", "Pilot team first"], 65),
        _q("sla", "What support/uptime do you need after launch?",
           "SLA targets, support hours and escalation path?",
           ["Business hours", "24x7", "Best effort"], 60),
    ],
    "other": [
        _q("audience", "Who will use this, and roughly how many people?",
           "Target user segments and expected scale?",
           ["Under 100", "100-1,000", "Over 1,000"], 90),
        _q("core_flow", "What is the single most important thing users must do?",
           "Primary user flow and success metric?",
           [], 95, answer_type="text"),
        _q("accounts", "Do users need accounts, or is open access enough?",
           "Authentication and authorisation model?",
           ["Accounts with login", "Guest access only", "Admin login only"], 85),
        _q("payments", "Will money change hands through the product?",
           "Monetisation / payment flows in scope?",
           ["Online payments", "Offline payments", "No payments"], 80),
        _q("deadline", "When does this need to launch?",
           "Target launch date and hard constraints?",
           ["Within 1 month", "1-3 months", "Flexible"], 75),
        _q("budget", "What budget range should the solution fit?",
           "Budget envelope for build + run costs?",
           ["Under ₹25,000", "₹25,000-₹1,00,000", "Over ₹1,00,000", "Decide later"], 70),
    ],
}

DOMAIN_ALIASES = {
    "e-commerce": "ecommerce", "ecommerce": "ecommerce", "retail": "ecommerce",
    "booking": "booking", "hospitality": "booking", "appointments": "booking",
    "saas": "saas", "saas / b2b": "saas", "b2b": "saas",
    "mobile": "mobile", "mobile app": "mobile",
    "portfolio": "portfolio",
    "enterprise": "enterprise", "internal tools": "enterprise",
    "other": "other",
}


def canonical_domain(raw: str) -> tuple[str, str]:
    """Return (tree key, display label). Unknown domains use 'other'."""
    label = str(raw or "").strip() or "Other"
    key = DOMAIN_ALIASES.get(label.lower(), "other")
    return key, label


# ---------------------------------------------------------- knowledge gaps

_GAP_PRIORITY = {"contradictory": 100, "missing": 80, "unclear": 65,
                 "assumed": 50, "suggested": 30}


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", str(text or "").lower()).strip()


def knowledge_gaps(analysis: Optional[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prioritised open decisions from an analysis.

    Suppresses duplicates (same normalised title/question), items
    already answered via clarification questions, confirmed items, and
    requirements a human already Accepted/Approved/Rejected.
    """
    analysis = analysis or {}
    requirements = [r for r in analysis.get("requirements") or []
                    if isinstance(r, dict)]
    questions = [q for q in analysis.get("questions") or []
                 if isinstance(q, dict)]
    answered_req_ids = {
        str(q.get("requirementId")) for q in questions
        if str(q.get("answer") or "").strip()
    }
    question_by_req: dict[str, dict[str, Any]] = {}
    for q in questions:
        rid = str(q.get("requirementId") or "")
        if rid and rid not in question_by_req:
            question_by_req[rid] = q

    gaps: list[dict[str, Any]] = []
    seen: set[str] = set()
    for req in requirements:
        kind = str(req.get("type") or "")
        if kind not in _GAP_PRIORITY:
            continue  # confirmed / out_of_scope are not gaps
        review = str(req.get("review_status") or req.get("reviewStatus") or "Pending")
        if review in ("Accepted", "Approved", "Rejected"):
            continue
        rid = str(req.get("id") or "")
        if rid and rid in answered_req_ids:
            continue
        linked = question_by_req.get(rid, {})
        question_text = str(linked.get("question") or "").strip() or (
            f"Please decide: {req.get('title', 'this open item')}")
        dedupe_key = _norm(req.get("title", "")) or _norm(question_text)
        if not dedupe_key or dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        gaps.append({
            "id": f"gap-{rid or len(gaps) + 1}",
            "requirement_id": rid,
            "kind": kind,
            "title": str(req.get("title") or ""),
            "question": question_text,
            "question_plain": question_text,
            "question_technical": question_text,
            "options": [str(o) for o in linked.get("options") or []],
            "answer_type": "choice" if linked.get("options") else "text",
            "priority": _GAP_PRIORITY[kind],
            "rationale": f"Open {kind} item from the analysis.",
            "source": "deterministic",
        })
    gaps.sort(key=lambda g: (-g["priority"], g["id"]))
    return gaps


# ------------------------------------------------------------ Gemini layer


class _GeminiQuestion(BaseModel):
    question_plain: str
    question_technical: str = ""
    options: list[str] = Field(default_factory=list)
    rationale: str = ""
    priority: int = 60


class _GeminiQuestions(BaseModel):
    questions: list[_GeminiQuestion] = Field(default_factory=list)


async def _gemini_questions(
    domain_label: str, analysis: Optional[dict[str, Any]],
    answered: list[dict[str, Any]], purpose: str, limit: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Gemini-generated discovery questions via the gateway (or raise)."""
    context = {
        "domain": domain_label,
        "title": (analysis or {}).get("title", ""),
        "summary": (analysis or {}).get("summary", ""),
        "requirements": [
            {k: r.get(k, "") for k in ("id", "type", "title", "detail")}
            for r in (analysis or {}).get("requirements") or []
            if isinstance(r, dict)
        ][:30],
        "already_answered": [
            {"question": a.get("question", ""), "answer": a.get("answer", "")}
            for a in answered
        ][:20],
    }
    obj, meta = await llm_gateway.gateway.generate_structured(
        "You are BriefBuddy's Discovery interviewer. Generate the most "
        "valuable next clarification questions for this project domain. "
        "Never repeat already-answered questions. Each question needs a "
        "plain-language version (non-technical client) and a technical "
        "version, 2-4 short answer options where sensible, a one-line "
        "rationale, and priority 1-100. Ask only about decisions that "
        "change scope, cost or architecture; invent no facts about the "
        "client.",
        f"Generate up to {limit} discovery questions for the "
        f"'{domain_label}' domain from the project context provided.",
        _GeminiQuestions,
        purpose=purpose,
        untrusted_content=json.dumps(context)[:12000],
    )
    questions = []
    for item in obj.questions[:limit]:
        plain = item.question_plain.strip()[:300]
        if not plain:
            continue
        questions.append({
            "id": f"gemini-{uuid.uuid4().hex[:8]}",
            "question_plain": plain,
            "question_technical": (item.question_technical or plain).strip()[:300],
            "options": [str(o)[:80] for o in item.options if str(o).strip()][:4],
            "answer_type": "choice" if item.options else "text",
            "priority": max(1, min(100, int(item.priority or 60))),
            "rationale": item.rationale.strip()[:240],
            "source": "gemini",
            "model": meta.get("model"),
        })
    if not questions:
        raise llm_gateway.LLMUnavailable("Gemini returned no discovery questions")
    return questions, meta


# ---------------------------------------------------------------- sessions


def _present_question(question: dict[str, Any], literacy: str) -> dict[str, Any]:
    plain = question.get("question_plain") or question.get("question") or ""
    technical = question.get("question_technical") or plain
    return {
        "id": question["id"],
        "question_id": question["id"],
        "question": technical if literacy == "technical" else plain,
        "question_plain": plain,
        "question_technical": technical,
        "options": question.get("options") or [],
        "answer_type": question.get("answer_type", "choice"),
        "rationale": question.get("rationale", ""),
        "kind": question.get("kind", "discovery"),
        "requirement_id": question.get("requirement_id"),
        "source": question.get("source", "deterministic"),
        "model": question.get("model"),
        "priority": question.get("priority", 50),
    }


def _queue(session: dict[str, Any]) -> list[dict[str, Any]]:
    """Unanswered questions in ask order (conditions applied)."""
    answers = session.get("answers") or {}
    pending = []
    for question in session.get("questions") or []:
        if question["id"] in answers:
            continue
        condition = question.get("condition")
        if condition:
            given = (answers.get(condition["question_id"]) or {}).get("answer")
            if given is None:
                continue  # parent unanswered: not yet reachable
            if given not in condition.get("in", []):
                continue  # branch not taken
        pending.append(question)
    return pending


def public_session(session: dict[str, Any]) -> dict[str, Any]:
    literacy = session.get("literacy", "plain")
    pending = _queue(session)
    answered = [
        {
            "question_id": qid,
            "question": record.get("question", ""),
            "answer": record.get("answer", ""),
            "ambiguous": record.get("ambiguous", False),
            "provenance": record.get("provenance", {}),
        }
        for qid, record in (session.get("answers") or {}).items()
    ]
    total = len(answered) + len(pending)
    next_question = _present_question(pending[0], literacy) if pending else None
    return {
        "id": session["id"],
        "domain": session.get("domain_label") or session.get("domain"),
        "domain_key": session.get("domain"),
        "project_id": session.get("project_id"),
        "literacy": literacy,
        "status": "complete" if not pending else "active",
        "next_question": next_question,
        "answered": answered,
        "unresolved": [_present_question(q, literacy) for q in pending],
        "gaps": session.get("gaps") or [],
        "progress": {
            "answered": len(answered),
            "total": total,
            "percent": round(100 * len(answered) / total) if total else 100,
        },
        "provenance": session.get("provenance") or [],
        "source": session.get("source", "deterministic"),
        "model": session.get("model"),
        "llm_metadata": session.get("llm_metadata") or {},
        "createdAt": session.get("createdAt"),
        "updatedAt": session.get("updatedAt"),
    }


async def create_session(
    *,
    domain: str,
    analysis: Optional[dict[str, Any]] = None,
    project_id: Optional[str] = None,
    literacy: str = "plain",
    owner_id: Optional[str] = None,
    guest_id: Optional[str] = None,
    use_gemini: bool = True,
) -> dict[str, Any]:
    """Create + persist a discovery session; returns the public shape."""
    domain_key, domain_label = canonical_domain(domain)
    literacy = "technical" if str(literacy).lower() == "technical" else "plain"
    gaps = knowledge_gaps(analysis)
    tree = [dict(q) for q in TREES[domain_key]]
    # Suppress tree questions already answered in the analysis questions.
    answered_texts = {
        _norm(q.get("question", ""))
        for q in (analysis or {}).get("questions") or []
        if isinstance(q, dict) and str(q.get("answer") or "").strip()
    }
    tree = [q for q in tree
            if _norm(q["question_plain"]) not in answered_texts
            and _norm(q["question_technical"]) not in answered_texts]

    source, model, llm_meta = "deterministic", None, (
        llm_gateway.deterministic_metadata(
            "discovery_questions", "decision-tree interview"))
    gemini_questions: list[dict[str, Any]] = []
    if use_gemini:
        try:
            gemini_questions, llm_meta = await _gemini_questions(
                domain_label, analysis, [], "discovery_questions", 5)
            source, model = "gemini", llm_meta.get("model")
        except Exception as exc:  # gateway already labelled the failure
            llm_meta = getattr(exc, "metadata", None) or llm_meta

    # Ask order: Gemini domain questions first when present (they are
    # tailored to the analysis), then the decision tree, then gaps.
    seen = {_norm(q["question_plain"]) for q in gemini_questions}
    questions = gemini_questions + [
        q for q in tree if _norm(q["question_plain"]) not in seen
    ] + [g for g in gaps if _norm(g["question_plain"]) not in seen]

    session = {
        "id": uuid.uuid4().hex[:24],
        "domain": domain_key,
        "domain_label": domain_label,
        "project_id": project_id,
        "literacy": literacy,
        "questions": questions,
        "gaps": gaps,
        "answers": {},
        "provenance": [],
        "owner_id": owner_id,
        "guest_id": guest_id,
        "source": source,
        "model": model,
        "llm_metadata": llm_meta,
        "gemini_question_count": len(gemini_questions),
        "createdAt": _now_iso(),
        "updatedAt": _now_iso(),
    }
    store.save_doc("discovery_sessions", session)
    return public_session(session)


def get_session(session_id: str) -> Optional[dict[str, Any]]:
    return store.get_doc("discovery_sessions", session_id)


def session_accessible(session: dict[str, Any], principal: dict[str, Any]) -> bool:
    if principal.get("kind") == "user":
        return session.get("owner_id") == principal.get("user_id")
    if session.get("owner_id"):
        return False
    guest_id = session.get("guest_id")
    if guest_id:
        return guest_id == principal.get("guest_id")
    return not principal.get("guest_id")


async def answer_session(
    session: dict[str, Any],
    *,
    question_id: str,
    answer: str,
    who: str,
    source: str = "discovery_answer",
    analysis: Optional[dict[str, Any]] = None,
    use_gemini: bool = True,
) -> dict[str, Any]:
    """Record an answer with provenance; adapt follow-ups via Gemini."""
    answer = str(answer or "").strip()
    if not answer:
        raise DiscoveryError(400, "An answer is required", "empty_answer")
    if len(answer) > 2000:
        raise DiscoveryError(400, "Answer is too long", "answer_too_long")
    questions = {q["id"]: q for q in session.get("questions") or []}
    question = questions.get(str(question_id or ""))
    if question is None:
        # Tolerate answering the current question without an id.
        pending = _queue(session)
        question = pending[0] if pending and not question_id else None
    if question is None:
        raise DiscoveryError(404, "Question not found in this session",
                             "question_not_found")
    options = question.get("options") or []
    if question.get("answer_type") == "number":
        try:
            float(answer.replace(",", ""))
        except ValueError:
            raise DiscoveryError(400, "A numeric answer is required",
                                 "invalid_answer")
    ambiguous = bool(AMBIGUITY_TERMS.search(answer)) or (
        bool(options) and answer not in options and len(answer) < 3)
    provenance = {
        "question_id": question["id"],
        "question": question.get("question_plain") or question.get("question", ""),
        "answer": answer,
        "who": who,
        "when": _now_iso(),
        "source": source,
        "question_source": question.get("source", "deterministic"),
        "ambiguous": ambiguous,
    }
    session.setdefault("answers", {})[question["id"]] = {
        "answer": answer,
        "question": provenance["question"],
        "ambiguous": ambiguous,
        "provenance": provenance,
    }
    session.setdefault("provenance", []).append(provenance)
    session["updatedAt"] = _now_iso()

    # Gemini adaptation: a tailored follow-up when the answer is
    # ambiguous, or early in the interview (capped, deduped).
    adaptation_meta = None
    gemini_count = int(session.get("gemini_question_count") or 0)
    if use_gemini and gemini_count < MAX_GEMINI_QUESTIONS and (
        ambiguous or len(session["answers"]) <= 3
    ):
        try:
            follow_ups, adaptation_meta = await _gemini_questions(
                session.get("domain_label") or session.get("domain", "other"),
                analysis,
                [{"question": p["question"], "answer": p["answer"]}
                 for p in session["provenance"]],
                "discovery_adaptation", 1)
            existing = {_norm(q.get("question_plain", ""))
                        for q in session["questions"]}
            fresh = [q for q in follow_ups
                     if _norm(q["question_plain"]) not in existing]
            if fresh:
                # Ask the follow-up next, ahead of the remaining queue.
                answered_ids = set(session["answers"])
                session["questions"] = (
                    [q for q in session["questions"] if q["id"] in answered_ids]
                    + fresh
                    + [q for q in session["questions"]
                       if q["id"] not in answered_ids])
                session["gemini_question_count"] = gemini_count + len(fresh)
                session["source"] = "gemini"
                session["model"] = adaptation_meta.get("model")
                session["llm_metadata"] = adaptation_meta
        except Exception:
            adaptation_meta = None  # deterministic queue continues

    store.save_doc("discovery_sessions", session)
    ledger_event = {
        "action": "discovery answer",
        "detail": (
            f"Discovery ({session.get('domain_label')}): "
            f"“{provenance['question']}” answered “{answer}” by {who}"
            + (" (flagged ambiguous)" if ambiguous else "")
            + f" [question source: {provenance['question_source']}]"
        ),
        "ts": provenance["when"],
        "session_id": session["id"],
        "question_id": question["id"],
    }
    return {
        "session": public_session(session),
        "provenance": provenance,
        "ledger_event": ledger_event,
        "ambiguous": ambiguous,
        "adaptation": (
            {"source": "gemini", "llm_metadata": adaptation_meta}
            if adaptation_meta else {"source": "deterministic"}
        ),
    }
