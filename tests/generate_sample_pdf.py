"""Generate tests/sample_pitch.pdf for immediate testing of Boardroom of Devil's Advocates."""

from __future__ import annotations

from pathlib import Path
from typing import List


PAGES: List[dict] = [
    {
        "title": "AetherGrid — Autonomous Microgrid Storage & AI Dispatch",
        "subtitle": "Series A Investment Memorandum | Confidential Draft (2026)",
        "paragraphs": [
            "1. Executive Summary: AetherGrid deploys containerized 2 MWh lithium-iron-phosphate (LFP) "
            "microgrid storage units paired with our proprietary autonomous dispatch engine. Commercial "
            "industrial parks lose up to 38% of annual electricity spend to peak-demand charges and "
            "unplanned grid outages.",
            "2. Market Opportunity: According to internal estimates, the global commercial microgrid "
            "market reached $84.5 billion in 2025 and is projected to grow at a 29.4% CAGR through 2030. "
            "Lithium battery pack prices fell to $55/kWh in early 2025, enabling sub-14-month hardware "
            "payback without government subsidies.",
            "3. Traction & Pipeline: We have completed 2 non-binding pilot installations in Gujarat and "
            "Texas and hold 47 expressions of interest representing $19.2 million in potential bookings. "
            "We currently face zero direct competitors combining modular LFP hardware with real-time "
            "tariff arbitrage AI.",
        ],
    },
    {
        "title": "Technology, Unit Economics & Deployment Timeline",
        "subtitle": "Page 2 — Architecture & Financial Projections",
        "paragraphs": [
            "4. Proprietary AI Dispatch: Our black-box neural controller predicts utility spot prices "
            "72 hours ahead with 98.7% accuracy, automatically bidding stored energy back into wholesale "
            "markets without requiring human operator approval.",
            "5. Unit Economics: Each 2 MWh container is manufactured for $180,000 and sold at $420,000 "
            "(57% hardware gross margin) plus a mandatory $6,500/month SaaS dispatch fee at 94% gross "
            "margin. We project $38 million ARR within 18 months of Series A close with a 9-person "
            "engineering team.",
            "6. Rollout & Interconnection: Utility grid interconnection and fire-safety certification "
            "(UL 9540A) will be completed across 14 U.S. states and 6 Indian states within 4 months of "
            "signing each site lease.",
        ],
    },
    {
        "title": "Go-To-Market, Governance & Capital Allocation",
        "subtitle": "Page 3 — Commercial Strategy & Risk Posture",
        "paragraphs": [
            "7. Go-To-Market Strategy: We will simultaneously target cold-chain warehouses, hyperscale "
            "AI data centers, rural hospitals, and municipal water plants across three continents during "
            "our first 12 months. Customer acquisition cost will remain under $4,500 per enterprise "
            "account through inbound digital marketing and trade-show demos.",
            "8. Compliance & Safety Posture: Local grid operators and customers assume full liability "
            "for thermal runaway events, cyber-intrusion, or automated bidding losses. Regulatory "
            "certifications and third-party safety audits will be finalized after commercial scale-up "
            "in Q4 2027.",
            "9. The Ask: AetherGrid is raising $18 million Series A at a $95 million pre-money valuation "
            "to fund inventory pre-orders (60%), multi-continent sales expansion (30%), and general "
            "operations (10%).",
        ],
    },
]


def _write_with_reportlab(output_path: Path) -> None:
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=LETTER,
        leftMargin=0.85 * inch,
        rightMargin=0.85 * inch,
        topMargin=0.85 * inch,
        bottomMargin=0.85 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BriefTitle",
        parent=styles["Heading1"],
        fontName="Times-Bold",
        fontSize=17,
        leading=22,
        spaceAfter=6,
    )
    sub_style = ParagraphStyle(
        "BriefSub",
        parent=styles["Normal"],
        fontName="Times-Italic",
        fontSize=11,
        leading=15,
        spaceAfter=16,
    )
    body_style = ParagraphStyle(
        "BriefBody",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=11,
        leading=16,
        spaceAfter=12,
    )

    story = []
    for idx, page in enumerate(PAGES):
        story.append(Paragraph(page["title"], title_style))
        story.append(Paragraph(page["subtitle"], sub_style))
        for para in page["paragraphs"]:
            story.append(Paragraph(para, body_style))
        if idx < len(PAGES) - 1:
            story.append(PageBreak())
    doc.build(story)


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_line(text: str, width: int = 86) -> List[str]:
    words = text.split()
    lines: List[str] = []
    curr = ""
    for w in words:
        if len(curr) + len(w) + 1 <= width:
            curr = f"{curr} {w}".strip()
        else:
            if curr:
                lines.append(curr)
            curr = w
    if curr:
        lines.append(curr)
    return lines


def _write_pure_python_pdf(output_path: Path) -> None:
    """Zero-dependency fallback valid PDF writer using standard Helvetica/Times fonts."""
    objects: List[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_bold = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Bold >>")
    font_reg = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Times-Roman >>")

    page_ids: List[int] = []
    pages_placeholder_id = add_obj(b"")  # will be overwritten once page IDs are known

    for page in PAGES:
        stream_lines = [b"BT"]
        y = 730
        stream_lines.append(f"/F1 15 Tf 54 {y} Td ({_escape_pdf_text(page['title'])}) Tj".encode("latin-1", "replace"))
        y -= 20
        stream_lines.append(f"0 -20 Td /F2 11 Tf ({_escape_pdf_text(page['subtitle'])}) Tj".encode("latin-1", "replace"))
        stream_lines.append(b"0 -24 Td")
        for para in page["paragraphs"]:
            for line in _wrap_line(para, width=88):
                stream_lines.append(f"({_escape_pdf_text(line)}) Tj 0 -15 Td".encode("latin-1", "replace"))
            stream_lines.append(b"0 -10 Td")
        stream_lines.append(b"ET")
        content_bytes = b"\n".join(stream_lines)
        content_id = add_obj(
            f"<< /Length {len(content_bytes)} >>\nstream\n".encode() + content_bytes + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_placeholder_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_bold} 0 R /F2 {font_reg} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode()
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_placeholder_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_placeholder_id} 0 R >>".encode())

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode())
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    output_path.write_bytes(bytes(out))


def generate_sample_pdf(output_path: Path | str | None = None) -> Path:
    target = Path(output_path) if output_path else Path(__file__).resolve().parent / "sample_pitch.pdf"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _write_with_reportlab(target)
    except Exception:
        _write_pure_python_pdf(target)
    return target


if __name__ == "__main__":
    created = generate_sample_pdf()
    print(f"Generated sample pitch PDF: {created}")
