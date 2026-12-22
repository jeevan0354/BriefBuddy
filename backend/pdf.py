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
            f"{counts.get('out_of_scope', 0)} out of scope"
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
