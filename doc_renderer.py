"""
Renders the LLM-generated credit memo content into a formatted Word document.

Applies company-standard heading styles, tables, and typography via python-docx
and writes the final .docx file to the output directory, ready for credit
committee review.
"""

import os
from datetime import date
from typing import Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

from data_loader import CreditApplication

# ── Layout / style constants ───────────────────────────────────────────────────
_FONT_NAME = "Calibri"
_BODY_SIZE = Pt(11)
_TITLE_SIZE = Pt(28)
_SUBTITLE_SIZE = Pt(14)
_CONFIDENTIAL_COLOR = RGBColor(0xC0, 0x00, 0x00)   # deep red
_HEADER_SHADE = "D9E1F2"                             # soft blue-grey (hex, no #)
_SEPARATOR_SHADE = "BDD7EE"                          # slightly darker for separator rows

# Mapping from dict keys → human-readable section titles (insertion-order = output order)
_SECTION_TITLES = {
    "executive_summary": "Executive Summary",
    "applicant_profile": "Applicant Profile",
    "financial_analysis": "Financial Analysis",
    "risk_assessment": "Risk Assessment",
    "recommendation": "Recommendation",
}


# ── Internal helpers ───────────────────────────────────────────────────────────

def _set_font(run, size: Pt = _BODY_SIZE, bold: bool = False, italic: bool = False,
              color: Optional[RGBColor] = None) -> None:
    """Apply Calibri font + size + style attributes to a Run."""
    run.font.name = _FONT_NAME
    run.font.size = size
    run.font.bold = bold
    run.font.italic = italic
    if color:
        run.font.color.rgb = color


def _para_font(paragraph, size: Pt = _BODY_SIZE, bold: bool = False,
               italic: bool = False, color: Optional[RGBColor] = None) -> None:
    """Apply font defaults to every run already in a paragraph, or to the
    paragraph's default run format when there are no runs yet."""
    for run in paragraph.runs:
        _set_font(run, size=size, bold=bold, italic=italic, color=color)


def _centered(paragraph) -> None:
    """Centre-align a paragraph."""
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _add_page_break(doc: Document) -> None:
    """Append a paragraph containing a hard page-break."""
    para = doc.add_paragraph()
    run = para.add_run()
    run.add_break(__import__("docx.enum.text", fromlist=["WD_BREAK"]).WD_BREAK.PAGE)


def _shade_cell(cell, hex_color: str) -> None:
    """Apply a solid background fill to a table cell (OOXML shading)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _add_horizontal_rule(doc: Document) -> None:
    """Append a paragraph with a bottom-border that renders as a horizontal line."""
    para = doc.add_paragraph()
    p_pr = para._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "4472C4")   # branded blue line
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _apply_heading1_font(paragraph) -> None:
    """Override the built-in Heading 1 style font to Calibri so it matches the
    rest of the document regardless of the default template."""
    for run in paragraph.runs:
        run.font.name = _FONT_NAME


def _format_pln(value: Optional[float]) -> str:
    """Return a PLN-formatted string or 'N/A'."""
    if value is None:
        return "N/A"
    return f"PLN {value:,.2f}"


def _format_ratio(value: Optional[float]) -> str:
    return str(value) if value is not None else "N/A"


# ── Public API ─────────────────────────────────────────────────────────────────

def render_docx(
    sections: dict,
    application: CreditApplication,
    ratios: dict,
    output_path: str,
) -> None:
    """
    Render a fully formatted credit memo Word document and write it to disk.

    The document is structured as three logical parts, separated by hard page
    breaks:

    1. **Title page** — document title, company name, confidentiality notice,
       and generation date followed by a decorative horizontal rule.
    2. **Key data table** — two-column summary of applicant details, loan
       parameters, and the five computed credit ratios.
    3. **Narrative sections** — the five LLM-generated sections (executive
       summary, applicant profile, financial analysis, risk assessment,
       recommendation) each preceded by a Word Heading 1.

    Parameters
    ----------
    sections:
        Dict mapping section keys to LLM-generated text content.  Expected keys:
        ``executive_summary``, ``applicant_profile``, ``financial_analysis``,
        ``risk_assessment``, ``recommendation``.
    application:
        Validated :class:`~data_loader.CreditApplication` instance.
    ratios:
        Dict of computed credit ratios as returned by
        :func:`~data_loader.compute_ratios`.
    output_path:
        Absolute or relative file path where the ``.docx`` file will be
        written.  Parent directories must already exist.

    Raises
    ------
    OSError
        If the output file cannot be written (permissions, missing directory,
        etc.).
    """
    a = application.applicant
    lr = application.loan_request

    doc = Document()

    # ── Global default font for the Normal style ───────────────────────────────
    normal_style = doc.styles["Normal"]
    normal_style.font.name = _FONT_NAME
    normal_style.font.size = _BODY_SIZE

    # ── Page margins (2 cm all round for a compact professional look) ──────────
    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(2.8)
        section.right_margin = Cm(2.8)

    # ══════════════════════════════════════════════════════════════════════════
    # PAGE 1 — TITLE PAGE
    # ══════════════════════════════════════════════════════════════════════════

    # Spacer so title sits roughly in the upper-centre of the page
    for _ in range(4):
        doc.add_paragraph()

    # Main title
    title_para = doc.add_paragraph()
    _centered(title_para)
    title_run = title_para.add_run("CREDIT MEMORANDUM")
    _set_font(title_run, size=_TITLE_SIZE, bold=True)

    doc.add_paragraph()   # breathing room

    # Company name
    company_para = doc.add_paragraph()
    _centered(company_para)
    company_run = company_para.add_run(a.company_name)
    _set_font(company_run, size=_SUBTITLE_SIZE, bold=True)

    doc.add_paragraph()

    # Confidential notice
    conf_para = doc.add_paragraph()
    _centered(conf_para)
    conf_run = conf_para.add_run("CONFIDENTIAL — CREDIT COMMITTEE USE ONLY")
    _set_font(conf_run, size=Pt(11), bold=True, color=_CONFIDENTIAL_COLOR)

    doc.add_paragraph()

    # Date generated
    date_para = doc.add_paragraph()
    _centered(date_para)
    date_run = date_para.add_run(f"Date Generated: {date.today().strftime('%d %B %Y')}")
    _set_font(date_run, size=Pt(10), italic=True)

    doc.add_paragraph()

    # Horizontal rule
    _add_horizontal_rule(doc)

    # Page break → data table page
    _add_page_break(doc)

    # ══════════════════════════════════════════════════════════════════════════
    # PAGE 2 — KEY DATA TABLE
    # ══════════════════════════════════════════════════════════════════════════

    table_heading = doc.add_paragraph("Key Application Data", style="Heading 1")
    _apply_heading1_font(table_heading)
    doc.add_paragraph()   # small spacer

    # Build row data
    id_label = "NIP" if a.nip else "PESEL"
    id_value = a.nip or a.pesel or "N/A"
    employees_value = str(a.employees) if a.employees is not None else "N/A (Individual)"

    data_rows = [
        # (label, value, is_separator)
        ("Company", a.company_name, False),
        (id_label, id_value, False),
        ("Sector", a.sector, False),
        ("Years Operating", str(a.years_operating), False),
        ("Employees", employees_value, False),
        ("Loan Amount", _format_pln(lr.amount_pln), False),
        ("Loan Purpose", lr.purpose, False),
        ("Term", f"{lr.term_months} months ({lr.term_months / 12:.1f} years)", False),
        ("─── Credit Ratios ───", "", True),   # separator row
        ("Debt-to-Equity", _format_ratio(ratios.get("debt_to_equity")), False),
        ("EBITDA Margin", _format_ratio(ratios.get("ebitda_margin")), False),
        ("Current Ratio", _format_ratio(ratios.get("current_ratio")), False),
        ("Interest Coverage", _format_ratio(ratios.get("interest_coverage")), False),
        ("DSCR", _format_ratio(ratios.get("dscr")), False),
    ]

    # 2-column table: label | value
    tbl = doc.add_table(rows=1, cols=2)
    tbl.style = "Table Grid"

    # Header row
    hdr_cells = tbl.rows[0].cells
    for idx, text in enumerate(("Field", "Value")):
        hdr_cells[idx].text = text
        _shade_cell(hdr_cells[idx], _HEADER_SHADE)
        run = hdr_cells[idx].paragraphs[0].runs[0]
        _set_font(run, size=_BODY_SIZE, bold=True)

    # Data rows
    for label, value, is_sep in data_rows:
        row_cells = tbl.add_row().cells
        if is_sep:
            # Merge cells and shade as a section-separator band
            row_cells[0].merge(row_cells[1])
            row_cells[0].text = label
            _shade_cell(row_cells[0], _SEPARATOR_SHADE)
            run = row_cells[0].paragraphs[0].runs[0]
            _set_font(run, size=_BODY_SIZE, bold=True, italic=True)
        else:
            row_cells[0].text = label
            row_cells[1].text = value
            for cell in row_cells:
                run = cell.paragraphs[0].runs[0]
                _set_font(run, size=_BODY_SIZE)

    # Set column widths (label narrower, value wider)
    col_widths = [Cm(6), Cm(10)]
    for row in tbl.rows:
        for idx, cell in enumerate(row.cells):
            cell.width = col_widths[idx]

    # Page break → narrative sections
    _add_page_break(doc)

    # ══════════════════════════════════════════════════════════════════════════
    # PAGES 3+ — NARRATIVE SECTIONS
    # ══════════════════════════════════════════════════════════════════════════

    for i, (key, human_title) in enumerate(_SECTION_TITLES.items()):
        content = sections.get(key, "").strip()

        # Section heading (Word Heading 1)
        heading_para = doc.add_paragraph(human_title, style="Heading 1")
        _apply_heading1_font(heading_para)

        # Body text — split on double-newline to preserve paragraph breaks
        paragraphs = [p.strip() for p in content.split("\n\n") if p.strip()]
        if not paragraphs:
            paragraphs = [content]  # fallback: single block

        for para_text in paragraphs:
            body_para = doc.add_paragraph(para_text)
            body_para.style = doc.styles["Normal"]
            for run in body_para.runs:
                _set_font(run, size=_BODY_SIZE)

        # Page break after every section except the last
        if i < len(_SECTION_TITLES) - 1:
            _add_page_break(doc)

    # ── Write to disk ──────────────────────────────────────────────────────────
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    doc.save(output_path)
    print(f"[doc_renderer] Saved: {output_path}")
