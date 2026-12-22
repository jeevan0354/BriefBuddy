"""ReportLab PDF brief generation.

``generate_brief_pdf(project)`` renders the structured brief —
title, summary, original request, confirmed requirements, clarified
decisions (with the client's answers), still-to-decide items, the
tech-stack table and the SHA-256 ledger hash — as a styled A4 PDF.
All user text is XML-escaped before it reaches ReportLab paragraphs.
"""

from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ACCENT = colors.HexColor("#4f46e5")
MUTED = colors.HexColor("#64748b")
LIGHT = colors.HexColor("#eef2ff")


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
    """Render ``project`` as PDF bytes (starts with ``%PDF``)."""
    data = _normalise(project)
    requirements = [r for r in data.get("requirements") or [] if isinstance(r, dict)]
    questions = [q for q in data.get("questions") or [] if isinstance(q, dict)]
    answers = {
        str(q.get("requirementId")): str(q.get("answer") or "").strip()
        for q in questions
        if str(q.get("answer") or "").strip()
    }
    confirmed = [r for r in requirements if r.get("type") == "confirmed"]
    clarified = [
        r
        for r in requirements
        if r.get("type") in ("unclear", "missing")
        and (str(r.get("id")) in answers or r.get("status") in ("approved", "clarified", "answered"))
    ]
    clarified_ids = {id(r) for r in clarified}
    still_to_decide = [
        r
        for r in requirements
        if r.get("type") in ("unclear", "missing") and id(r) not in clarified_ids
    ]
    tech = [t for t in data.get("tech") or [] if isinstance(t, dict)]
    ledger = [e for e in data.get("ledger") or [] if isinstance(e, dict)]
    counts = data.get("counts") or {}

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
    )
    small = ParagraphStyle(
        "BriefSmall", parent=body, fontSize=9, leading=12, textColor=MUTED,
    )
    cell = ParagraphStyle("BriefCell", parent=body, fontSize=9.5, leading=13)
    cell_head = ParagraphStyle(
        "BriefCellHead", parent=cell, textColor=colors.white, fontName="Helvetica-Bold",
    )

    story: list[Any] = [
        Paragraph(_esc(data.get("title") or "Untitled project"), title_style),
        Paragraph("BriefBuddy project brief", small),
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
            f"{counts.get('missing', 0)} missing"
        )
    if meta_bits:
        story.append(Paragraph(" &nbsp;|&nbsp; ".join(meta_bits), small))
    story.append(Spacer(1, 4 * mm))

    if data.get("summary"):
        story.append(Paragraph("Summary", heading))
        story.append(Paragraph(_esc(data["summary"]), body))

    features = [str(f) for f in data.get("features") or [] if str(f).strip()]
    if features:
        story.append(Paragraph("Detected scope", heading))
        story.append(Paragraph(_esc(", ".join(features)), body))

    original = data.get("request") or data.get("originalRequest") or ""
    if original:
        story.append(Paragraph("Original client request", heading))
        story.append(Paragraph(_esc(original), body))

    def requirement_block(heading_text: str, items: list[dict[str, Any]], empty: str) -> None:
        story.append(Paragraph(heading_text, heading))
        if not items:
            story.append(Paragraph(empty, body))
            return
        for req in items:
            story.append(
                Paragraph(
                    f"<b>{_esc(req.get('id', ''))}. {_esc(req.get('title', ''))}</b>",
                    body,
                )
            )
            if req.get("detail") and req.get("detail") != req.get("title"):
                story.append(Paragraph(_esc(req["detail"]), body))
            if req.get("evidence"):
                story.append(
                    Paragraph(f"Evidence: “{_esc(req['evidence'])}”", small)
                )
            answer = answers.get(str(req.get("id")))
            if answer:
                story.append(Paragraph(f"<b>Client answer:</b> {_esc(answer)}", body))
            story.append(Spacer(1, 2 * mm))

    requirement_block(
        "Confirmed requirements", confirmed, "No confirmed requirements yet."
    )
    requirement_block(
        "Clarified decisions", clarified, "No clarification questions answered yet."
    )
    requirement_block(
        "Still to decide", still_to_decide, "Nothing outstanding — the brief is locked."
    )

    if tech:
        story.append(Paragraph("Recommended tech stack", heading))
        rows = [
            [
                Paragraph("Area", cell_head),
                Paragraph("Choice", cell_head),
                Paragraph("Reason", cell_head),
            ]
        ]
        for item in tech:
            rows.append(
                [
                    Paragraph(_esc(item.get("area", "")), cell),
                    Paragraph(f"<b>{_esc(item.get('choice', ''))}</b>", cell),
                    Paragraph(_esc(item.get("reason", "")), cell),
                ]
            )
        table = Table(rows, colWidths=[32 * mm, 52 * mm, 86 * mm], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c7d2fe")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(table)

    story.append(Paragraph("Audit ledger (SHA-256 hash chain)", heading))
    if ledger:
        last = ledger[-1]
        story.append(
            Paragraph(
                f"{len(ledger)} ledger entr{'y' if len(ledger) == 1 else 'ies'} · "
                f"latest hash: <font face='Courier' size='8'>{_esc(last.get('hash', ''))}</font>",
                body,
            )
        )
        for entry in ledger:
            story.append(
                Paragraph(
                    f"#{_esc(entry.get('index', ''))} {_esc(entry.get('action', ''))} — "
                    f"{_esc(entry.get('detail', ''))} "
                    f"<font color='#64748b'>({_esc(entry.get('ts', ''))})</font>",
                    small,
                )
            )
    else:
        story.append(Paragraph("No ledger entries recorded for this project.", body))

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
