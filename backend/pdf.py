"""ReportLab PDF brief generation — the 17-section project brief.

``generate_brief_pdf(project)`` renders the PPT's 17 sections
(overview → decision & approval record) filled from the analysis data
via :func:`backend.intelligence.brief_sections`, as a styled A4 PDF.
Unknowns are marked TBD/open honestly. All user text is XML-escaped
before it reaches ReportLab paragraphs.
"""

from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from . import intelligence

ACCENT = colors.HexColor("#4f46e5")
MUTED = colors.HexColor("#64748b")


def _esc(value: Any) -> str:
    return escape(str(value if value is not None else "")).replace("\n", "<br/>")


def _normalise(project: dict[str, Any]) -> dict[str, Any]:
    """Accept either a flat project or one nesting the analysis."""
    merged = dict(project or {})
    result = merged.get("result")
    if isinstance(result, dict):
        for key, value in result.items():
            merged.setdefault(key, value)
    return merged


def generate_brief_pdf(project: dict[str, Any]) -> bytes:
    """Render ``project`` as a 17-section PDF brief (starts with ``%PDF``)."""
    data = _normalise(project)
    counts = data.get("counts") or intelligence.counts_of(
        [r for r in data.get("requirements") or [] if isinstance(r, dict)]
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BriefTitle", parent=styles["Title"], fontSize=24, leading=28,
        textColor=ACCENT, alignment=0, spaceAfter=4,
    )
    heading = ParagraphStyle(
        "BriefHeading", parent=styles["Heading2"], fontSize=14, leading=17,
        textColor=ACCENT, spaceBefore=14, spaceAfter=6,
    )
    body = ParagraphStyle(
        "BriefBody", parent=styles["BodyText"], fontSize=10.5, leading=15,
        spaceAfter=3,
    )
    small = ParagraphStyle(
        "BriefSmall", parent=body, fontSize=9, leading=12, textColor=MUTED,
    )

    story: list[Any] = [
        Paragraph(_esc(data.get("title") or "Untitled project"), title_style),
        Paragraph("BriefBuddy project brief — 17 sections", small),
    ]
    meta_bits = []
    if data.get("createdAt"):
        meta_bits.append(f"Created: {_esc(data['createdAt'])}")
    if data.get("source"):
        meta_bits.append(f"Source: {_esc(data['source'])}")
    if counts:
        meta_bits.append(
            f"{counts.get('confirmed', 0)} confirmed · "
            f"{counts.get('unclear', 0)} unclear · "
            f"{counts.get('missing', 0)} missing · "
            f"{counts.get('assumed', 0)} assumed · "
            f"{counts.get('out_of_scope', 0)} out of scope · "
            f"{counts.get('contradictory', 0)} contradictory · "
            f"{counts.get('suggested', 0)} suggested"
        )
    if meta_bits:
        story.append(Paragraph(" &nbsp;|&nbsp; ".join(meta_bits), small))
    story.append(Spacer(1, 4 * mm))

    for section in intelligence.brief_sections(data):
        story.append(
            Paragraph(f"{section['number']}. {_esc(section['title'])}", heading)
        )
        for line in section["lines"]:
            text = str(line)
            if text.startswith("  Evidence:") or text.startswith("  Client answer:"):
                story.append(Paragraph(_esc(text.strip()), small))
            elif text.startswith("SHA-256 ledger:"):
                story.append(Paragraph(
                    _esc(text).replace(
                        "latest hash ",
                        "latest hash <font face='Courier' size='8'>",
                    ) + ("</font>" if "latest hash " in text else ""),
                    body,
                ))
            else:
                story.append(Paragraph(_esc(text), body))

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=str(data.get("title") or "BriefBuddy project brief"),
        author="BriefBuddy",
    )
    doc.build(story)
    return buffer.getvalue()


# ------------------------------------------------- proposal report (Phase 8)
# POST /api/reports/proposal/pdf — full proposal report. The existing
# generate_brief_pdf above (and main.py's /api/brief/pdf route) are
# unchanged.

from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from reportlab.platypus import HRFlowable, Table, TableStyle

router = APIRouter(prefix="/api", tags=["reports"])


class ProposalPdfRequest(BaseModel):
    project: dict[str, Any] = Field(default_factory=dict)
    proposal: dict[str, Any] | None = None
    boardroom: dict[str, Any] | None = None


def _proposal_sections(project: dict[str, Any],
                       proposal: dict[str, Any] | None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if isinstance(proposal, dict) and proposal.get("sections"):
        return proposal["sections"], proposal
    stored = project.get("proposal")
    if isinstance(stored, dict) and stored.get("sections"):
        return stored["sections"], stored
    from . import proposal as proposal_module  # lazy: avoids import cycles

    sections = proposal_module.build_sections_deterministic(project)
    return sections, {"version": "draft (deterministic, not yet generated/saved)",
                      "approval_status": "Pending", "sections": sections}


def generate_proposal_pdf(project: dict[str, Any],
                          proposal: dict[str, Any] | None = None,
                          boardroom: dict[str, Any] | None = None) -> bytes:
    """Render the full proposal report PDF (starts with ``%PDF``).

    Project info, executive summary, requirements, missing items,
    clarifications, all proposal sections, boardroom findings,
    decisions, acceptance criteria, approval info, version, timestamp.
    Unknowns are Pending/TBD; approval is never shown as granted
    unless a human recorded it in the proposal payload.
    """
    data = _normalise(project)
    sections, proposal_meta = _proposal_sections(data, proposal)
    reqs = [r for r in data.get("requirements") or [] if isinstance(r, dict)]
    questions = [q for q in data.get("questions") or [] if isinstance(q, dict)]
    counts = data.get("counts") or intelligence.counts_of(reqs)
    if boardroom is None:
        candidate = data.get("boardroom") or (
            (data.get("boardroom_sessions") or [None])[-1]
            if isinstance(data.get("boardroom_sessions"), list) else None)
        boardroom = candidate if isinstance(candidate, dict) else None
    timestamp = datetime.now(timezone.utc).isoformat()
    version = proposal_meta.get("version", "Pending/TBD")
    approval = proposal_meta.get("approval_status", "Pending")

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ProposalTitle", parent=styles["Title"], fontSize=24, leading=28,
        textColor=ACCENT, alignment=0, spaceAfter=4)
    heading = ParagraphStyle(
        "ProposalHeading", parent=styles["Heading2"], fontSize=14, leading=17,
        textColor=ACCENT, spaceBefore=14, spaceAfter=6)
    subheading = ParagraphStyle(
        "ProposalSub", parent=styles["Heading3"], fontSize=11.5, leading=14,
        spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle(
        "ProposalBody", parent=styles["BodyText"], fontSize=10.5, leading=15,
        spaceAfter=3)
    small = ParagraphStyle(
        "ProposalSmall", parent=body, fontSize=9, leading=12, textColor=MUTED)

    def lines_to_flowables(text: Any) -> list[Any]:
        out = []
        for line in str(text or "").split("\n"):
            if line.strip():
                out.append(Paragraph(_esc(line.strip()), body))
        return out or [Paragraph("Pending/TBD", body)]

    story: list[Any] = [
        Paragraph(_esc(data.get("title") or "Untitled project"), title_style),
        Paragraph("BriefBuddy proposal report", small),
        Paragraph(
            f"Generated: {_esc(timestamp)} &nbsp;|&nbsp; Proposal version: "
            f"{_esc(version)} &nbsp;|&nbsp; Human approval: {_esc(approval)}"
            + (f" by {_esc(proposal_meta['approved_by'])}"
               if proposal_meta.get("approved_by") else "")
            + f" &nbsp;|&nbsp; {counts.get('confirmed', 0)} confirmed · "
              f"{counts.get('unclear', 0)} unclear · {counts.get('missing', 0)} "
              f"missing · {counts.get('assumed', 0)} assumed · "
              f"{counts.get('out_of_scope', 0)} out of scope", small),
        Spacer(1, 3 * mm), HRFlowable(width="100%", color=ACCENT),
    ]

    story.append(Paragraph("Project information", heading))
    story += lines_to_flowables(
        f"Title: {data.get('title') or 'Untitled project'}\n"
        f"Summary: {data.get('summary') or 'Pending/TBD'}\n"
        f"Features: {', '.join(str(f) for f in data.get('features') or []) or 'Pending/TBD'}\n"
        f"Original client request: {data.get('request') or 'Pending/TBD'}\n"
        f"Analysis source: {data.get('source') or 'Pending/TBD'}")

    by_key = {str(s.get("key")): s for s in sections if isinstance(s, dict)}
    if "executive_summary" in by_key:
        story.append(Paragraph("Executive summary", heading))
        story += lines_to_flowables(by_key["executive_summary"].get("content"))

    story.append(Paragraph("Requirements", heading))
    if reqs:
        rows = [[Paragraph("<b>ID</b>", small), Paragraph("<b>Type</b>", small),
                 Paragraph("<b>Requirement</b>", small),
                 Paragraph("<b>Evidence</b>", small)]]
        for req in reqs:
            rows.append([Paragraph(_esc(req.get("id", "")), small),
                         Paragraph(_esc(req.get("type", "")), small),
                         Paragraph(_esc(req.get("title", "")), small),
                         Paragraph(_esc(req.get("evidence") or "—"), small)])
        table = Table(rows, colWidths=[14 * mm, 24 * mm, 62 * mm, 62 * mm],
                      repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
            ("GRID", (0, 0), (-1, -1), 0.4, MUTED),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(table)
    else:
        story.append(Paragraph("No requirements recorded — Pending/TBD.", body))

    missing = [r for r in reqs if r.get("type") == "missing"]
    story.append(Paragraph("Missing information", heading))
    story += lines_to_flowables(
        "\n".join(f"- [{r.get('id')}] {r.get('title', '')}" for r in missing)
        or "None recorded.")

    contradictory = [r for r in reqs if r.get("type") == "contradictory"]
    story.append(Paragraph("Contradictory items", heading))
    story += lines_to_flowables(
        "\n".join(
            f"- [{r.get('id')}] {r.get('title', '')}"
            + (f' Evidence: "{r["evidence"]}"' if r.get("evidence") else "")
            + (f' Conflicting evidence: "{r["conflicts_with_evidence"]}"'
               if r.get("conflicts_with_evidence") else "")
            for r in contradictory)
        or "None recorded.")
    suggested = [r for r in reqs if r.get("type") == "suggested"]
    story.append(Paragraph("Suggested items (not client scope)", heading))
    story += lines_to_flowables(
        "\n".join(f"- [{r.get('id')}] {r.get('title', '')} — "
                  "BriefBuddy suggestion; adopt explicitly or reject."
                  for r in suggested)
        or "None recorded.")

    story.append(Paragraph("Clarifications", heading))
    story += lines_to_flowables(
        "\n".join(f"- [{q.get('id')}] {q.get('question', '')} "
                  f"Answer: {q.get('answer') or 'unanswered (Pending/TBD)'}"
                  for q in questions) or "No clarification questions recorded.")

    story.append(Paragraph("Proposal sections", heading))
    for section in sections:
        if not isinstance(section, dict):
            continue
        story.append(Paragraph(
            f"{section.get('number', '')}. {_esc(section.get('title', ''))} "
            f"<font color='#64748b' size='8'>(source: "
            f"{_esc(section.get('source', 'deterministic'))})</font>", subheading))
        story += lines_to_flowables(section.get("content"))

    story.append(Paragraph("Boardroom findings", heading))
    if boardroom and boardroom.get("verdict"):
        story += lines_to_flowables(
            f"Verdict: {boardroom['verdict']} (advisory; source: "
            f"{boardroom.get('source', 'deterministic')})\n"
            f"{(boardroom.get('supervisor') or {}).get('summary', '')}")
        for agent in boardroom.get("agents") or []:
            if isinstance(agent, dict):
                story += lines_to_flowables(
                    f"- {agent.get('agent', '')}: {agent.get('score', '')}/100 "
                    f"({agent.get('source', 'deterministic')}) — concerns: "
                    f"{'; '.join(agent.get('concerns') or []) or 'none'}")
        unresolved = boardroom.get("unresolved_issues") or []
        if unresolved:
            story += lines_to_flowables(
                "Unresolved issues:\n" + "\n".join(f"- {u}" for u in unresolved))
        story.append(Paragraph(_esc(boardroom.get("disclaimer", "")), small))
    else:
        story.append(Paragraph(
            "Pending/TBD — Virtual Boardroom review not run yet.", body))

    story.append(Paragraph("Decisions", heading))
    decisions = [f"- {str(r.get('status')).capitalize()}: [{r.get('id')}] "
                 f"{r.get('title', '')}" for r in reqs
                 if r.get("status") in ("approved", "rejected")]
    ledger = [e for e in data.get("ledger") or [] if isinstance(e, dict)]
    decisions += [f"- Ledger #{e.get('index')} {e.get('action', '')} — "
                  f"{e.get('detail', '')}" for e in ledger]
    story += lines_to_flowables("\n".join(decisions)
                                or "No human decisions recorded yet.")

    story.append(Paragraph("Acceptance criteria", heading))
    criteria_section = by_key.get("acceptance_criteria") or {}
    story += lines_to_flowables(criteria_section.get("content")
                                or "Pending/TBD")

    story.append(Paragraph("Approval information", heading))
    story += lines_to_flowables(
        f"Human approval status: {approval}\n"
        f"Approved by: {proposal_meta.get('approved_by') or 'Pending/TBD — no human approval recorded'}\n"
        f"Proposal version: {version}\nReport generated: {timestamp}\n"
        "AI and Virtual Boardroom output is advisory and never grants "
        "human approval.")

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=str(data.get("title") or "BriefBuddy proposal report"),
        author="BriefBuddy")
    doc.build(story)
    return buffer.getvalue()


@router.post("/reports/proposal/pdf")
async def proposal_pdf(body: ProposalPdfRequest, request: Request) -> Response:
    from . import access

    access.guard_project(request.headers, body.project)
    pdf_bytes = generate_proposal_pdf(body.project, body.proposal, body.boardroom)
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition":
                             'attachment; filename="briefbuddy-proposal.pdf"'})


# ------------------------------------------------- boardroom report
# POST /api/reports/boardroom/pdf — Virtual Boardroom review report.
# The frontend (src/lib/api.js downloadBoardroomPdf) assumes this
# endpoint; it reuses the same ReportLab styling/escaping as above.


class BoardroomPdfRequest(BaseModel):
    project: dict[str, Any] = Field(default_factory=dict)
    boardroom: dict[str, Any] | None = None


def generate_boardroom_pdf(project: dict[str, Any],
                           boardroom: dict[str, Any] | None = None) -> bytes:
    """Render the boardroom review PDF (starts with ``%PDF``).

    Verdict, supervisor summary, conditions, unresolved issues, all
    seven agent reviews (scores, strengths, concerns, missing
    decisions, evidence refs, source), challenges/responses and the
    timeline. Advisory labelling and human-approval status are always
    shown; a missing boardroom session renders Pending/TBD, never a
    fabricated verdict.
    """
    data = _normalise(project)
    if boardroom is None:
        candidate = data.get("boardroom") or (
            (data.get("boardroom_sessions") or [None])[-1]
            if isinstance(data.get("boardroom_sessions"), list) else None)
        boardroom = candidate if isinstance(candidate, dict) else None
    timestamp = datetime.now(timezone.utc).isoformat()

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BoardroomTitle", parent=styles["Title"], fontSize=24, leading=28,
        textColor=ACCENT, alignment=0, spaceAfter=4)
    heading = ParagraphStyle(
        "BoardroomHeading", parent=styles["Heading2"], fontSize=14,
        leading=17, textColor=ACCENT, spaceBefore=14, spaceAfter=6)
    subheading = ParagraphStyle(
        "BoardroomSub", parent=styles["Heading3"], fontSize=11.5,
        leading=14, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle(
        "BoardroomBody", parent=styles["BodyText"], fontSize=10.5,
        leading=15, spaceAfter=3)
    small = ParagraphStyle(
        "BoardroomSmall", parent=body, fontSize=9, leading=12,
        textColor=MUTED)

    def lines_to_flowables(text: Any) -> list[Any]:
        out = []
        for line in str(text or "").split("\n"):
            if line.strip():
                out.append(Paragraph(_esc(line.strip()), body))
        return out or [Paragraph("Pending/TBD", body)]

    story: list[Any] = [
        Paragraph(_esc(data.get("title") or "Untitled project"), title_style),
        Paragraph("BriefBuddy Virtual Boardroom report — advisory only", small),
        Paragraph(
            f"Generated: {_esc(timestamp)} &nbsp;|&nbsp; Human approval: "
            f"{_esc((boardroom or {}).get('human_approval_status', 'Pending'))}"
            f" &nbsp;|&nbsp; Source: "
            f"{_esc((boardroom or {}).get('source', 'not run'))}", small),
        Spacer(1, 3 * mm), HRFlowable(width="100%", color=ACCENT),
    ]

    if not boardroom or not boardroom.get("verdict"):
        story.append(Paragraph("Boardroom review", heading))
        story.append(Paragraph(
            "Pending/TBD — Virtual Boardroom review not run yet. "
            "No verdict is claimed.", body))
    else:
        supervisor = boardroom.get("supervisor") or {}
        story.append(Paragraph("Verdict", heading))
        story += lines_to_flowables(
            f"Verdict: {boardroom['verdict']} (advisory; source: "
            f"{boardroom.get('source', 'deterministic')}; average score: "
            f"{boardroom.get('average_score', 'Pending/TBD')}/100)\n"
            f"{supervisor.get('summary', '')}")
        conditions = boardroom.get("conditions") or []
        if conditions:
            story.append(Paragraph("Conditions", subheading))
            story += lines_to_flowables(
                "\n".join(f"- {c}" for c in conditions))
        unresolved = boardroom.get("unresolved_issues") or []
        story.append(Paragraph("Unresolved issues", subheading))
        story += lines_to_flowables(
            "\n".join(f"- {u}" for u in unresolved) or "None recorded.")

        story.append(Paragraph("Agent reviews", heading))
        for agent in boardroom.get("agents") or []:
            if not isinstance(agent, dict):
                continue
            story.append(Paragraph(
                f"{_esc(agent.get('agent') or agent.get('name') or 'Agent')} "
                f"— {_esc(agent.get('score', ''))}/100 "
                f"<font color='#64748b' size='8'>(source: "
                f"{_esc(agent.get('source', 'deterministic'))})</font>",
                subheading))
            if agent.get("focus"):
                story.append(Paragraph(_esc(agent["focus"]), small))
            for label, key in (("Strengths", "strengths"),
                               ("Concerns", "concerns"),
                               ("Missing decisions", "missing_decisions")):
                items = agent.get(key) or []
                story += lines_to_flowables(
                    f"{label}: " + ("; ".join(str(i) for i in items)
                                     or "none"))
            refs = agent.get("evidence_refs") or []
            if refs:
                story += lines_to_flowables("Evidence: " + "; ".join(
                    f"[{r.get('requirement_id', '?')}] {r.get('quote', '')}"
                    for r in refs if isinstance(r, dict)))

        challenges = boardroom.get("challenges") or []
        story.append(Paragraph("Challenges & responses", heading))
        if challenges:
            for challenge in challenges:
                if not isinstance(challenge, dict):
                    continue
                story += lines_to_flowables(
                    f"{challenge.get('from_agent', '')} -> "
                    f"{challenge.get('to_agent', '')}: "
                    f"{challenge.get('challenge', '')}\n"
                    f"Response: {challenge.get('response', '')}")
        else:
            story.append(Paragraph("No challenges recorded.", body))

        timeline = boardroom.get("timeline") or []
        if timeline:
            story.append(Paragraph("Timeline", heading))
            story += lines_to_flowables("\n".join(
                f"{e.get('seq', '')}. [{e.get('phase', '')}] "
                f"{e.get('agent', '')}: {e.get('event', '')}"
                for e in timeline if isinstance(e, dict)))

        story.append(Paragraph("Approval information", heading))
        story += lines_to_flowables(
            f"Human approval status: "
            f"{boardroom.get('human_approval_status', 'Pending')}\n"
            f"{boardroom.get('disclaimer', '')}\n"
            "AI and Virtual Boardroom output is advisory and never grants "
            "human approval.")

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=str(data.get("title") or "BriefBuddy boardroom report"),
        author="BriefBuddy")
    doc.build(story)
    return buffer.getvalue()


@router.post("/reports/boardroom/pdf")
async def boardroom_pdf(body: BoardroomPdfRequest, request: Request) -> Response:
    from . import access

    access.guard_project(request.headers, body.project)
    pdf_bytes = generate_boardroom_pdf(body.project, body.boardroom)
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition":
                             'attachment; filename="briefbuddy-boardroom.pdf"'})
