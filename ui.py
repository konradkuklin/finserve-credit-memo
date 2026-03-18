"""
Streamlit web UI for the finserve-credit-memo pipeline.

Provides a structured, validated data-entry form matching the CreditApplication
JSON schema.  Analysts can either fill the form interactively or upload a
pre-existing JSON file.  On submission, the pipeline runs in-process and the
generated .docx is served as a browser download.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import date
from typing import Optional

import streamlit as st
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
load_dotenv()

from data_loader import (
    CreditApplication, Applicant, LoanRequest, Financials, Qualitative,
    compute_ratios,
)
from prompt_builder import build_prompt
from llm_client import generate_memo_text, _MODEL
from doc_renderer import render_docx

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="FinServe · Credit Memo Generator",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Sector lists ───────────────────────────────────────────────────────────────
BUSINESS_SECTORS = [
    "Agriculture, Forestry & Fishing",
    "Automotive & Motor Vehicles",
    "Construction & Infrastructure",
    "Education & Training",
    "Energy & Utilities",
    "Financial Services & Insurance",
    "Food & Beverage",
    "Healthcare & Pharmaceuticals",
    "Hospitality & Tourism",
    "Information Technology — Hardware",
    "Manufacturing — General",
    "Manufacturing — Machinery & Equipment",
    "Professional & Business Services",
    "Real Estate",
    "Retail Trade",
    "Software as a Service (B2B SaaS)",
    "Telecommunications",
    "Transport & Logistics",
    "Wholesale Trade",
    "Other",
]

EMPLOYMENT_SECTORS = [
    "Agriculture",
    "Construction",
    "Education",
    "Financial Services",
    "Healthcare",
    "Information Technology",
    "Manufacturing",
    "Public Administration",
    "Retail & Commerce",
    "Transport & Logistics",
    "Other",
]

# ── CSS ────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* ── Chrome ── */
header[data-testid="stHeader"] { display: none !important; }
#MainMenu, footer, .stDeployButton { visibility: hidden; }
.block-container {
    padding-top: 0 !important;
    padding-bottom: 3rem;
    max-width: 1200px;
}

/* ── Header banner ── */
.fs-header {
    background: linear-gradient(135deg, #0c1f3a 0%, #17448c 100%);
    padding: 20px 32px;
    border-radius: 0 0 14px 14px;
    display: flex;
    align-items: center;
    gap: 16px;
    margin-bottom: 28px;
    box-shadow: 0 4px 24px rgba(12,31,58,0.22);
}
.fs-logo {
    width: 46px; height: 46px;
    background: rgba(255,255,255,0.13);
    border: 1.5px solid rgba(255,255,255,0.28);
    border-radius: 10px;
    display: flex; align-items: center; justify-content: center;
    font-size: 18px; font-weight: 800; color: white;
    flex-shrink: 0;
    letter-spacing: -1px;
}
.fs-title    { color: white;   font-size: 20px; font-weight: 700; letter-spacing: -0.3px; }
.fs-subtitle { color: #90b6d8; font-size: 12.5px; margin-top: 2px; }
.fs-header-badges { margin-left: auto; display: flex; align-items: center; gap: 8px; }
.fs-badge {
    padding: 5px 13px; border-radius: 20px; font-size: 11.5px; font-weight: 600;
}
.fs-badge-model { background: rgba(255,255,255,0.11); border: 1px solid rgba(255,255,255,0.2); color: #b8d4f0; }
.fs-badge-ok    { background: rgba(34,197,94,0.16);   border: 1px solid rgba(34,197,94,0.3);   color: #86efac; }
.fs-badge-warn  { background: rgba(251,191,36,0.16);  border: 1px solid rgba(251,191,36,0.3);  color: #fde68a; }

/* ── Section labels ── */
.fs-label {
    font-size: 11px; font-weight: 700; letter-spacing: 1px;
    text-transform: uppercase; color: #1a3e7a;
    margin-bottom: 14px; padding-bottom: 9px;
    border-bottom: 2px solid #dbeafe;
}

/* ── Ratio grid ── */
.ratio-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin-top: 18px; }
.ratio-card {
    background: white; border: 1px solid #e2e8f0; border-radius: 10px;
    padding: 14px 10px; text-align: center;
    box-shadow: 0 1px 3px rgba(0,0,0,0.05);
}
.ratio-card .rl { font-size: 10.5px; color: #64748b; font-weight: 500; margin-bottom: 6px; letter-spacing: 0.2px; }
.ratio-card .rv { font-size: 22px; font-weight: 700; color: #0f2744; line-height: 1.1; }
.ratio-card .rb { margin-top: 6px; font-size: 10.5px; font-weight: 600; padding: 3px 10px; border-radius: 10px; display: inline-block; }
.bh { background: #dcfce7; color: #15803d; }
.bb { background: #fef9c3; color: #854d0e; }
.bc { background: #fee2e2; color: #b91c1c; }
.bn { background: #f1f5f9; color: #94a3b8; }

/* ── Success box ── */
.fs-success {
    background: #f0fdf4; border: 1.5px solid #bbf7d0;
    border-radius: 10px; padding: 18px 24px;
    display: flex; align-items: center; gap: 14px; margin-top: 12px;
}
.fs-success-icon { font-size: 28px; }
.fs-success-title { font-weight: 700; color: #15803d; font-size: 15px; }
.fs-success-sub   { color: #166534; font-size: 12.5px; margin-top: 2px; }

/* ── Buttons ── */
div[data-testid="stButton"] > button {
    border-radius: 8px !important;
    font-weight: 600 !important;
    font-size: 14px !important;
    transition: all 0.18s !important;
}
div[data-testid="stDownloadButton"] > button {
    background: #15803d !important;
    color: white !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
    font-size: 14px !important;
    padding: 10px 0 !important;
}
</style>
""", unsafe_allow_html=True)

# ── Helpers ────────────────────────────────────────────────────────────────────

def _slugify(name: str) -> str:
    return re.sub(r"[^\w]+", "_", name).strip("_")


def _badge(value: Optional[float], low: float, high: float, higher_better: bool = True) -> tuple[str, str]:
    """Return (css_class, label) for a ratio value."""
    if value is None:
        return "bn", "N/A"
    if higher_better:
        if value >= high:  return "bh", "Healthy"
        if value >= low:   return "bb", "Borderline"
        return "bc", "Concerning"
    else:
        if value <= low:   return "bh", "Healthy"
        if value <= high:  return "bb", "Borderline"
        return "bc", "Concerning"


def _ratio_card(label: str, value: Optional[float], display: str,
                low: float, high: float, higher_better: bool = True) -> str:
    cls, txt = _badge(value, low, high, higher_better)
    dv = display if value is not None else "N/A"
    return (f'<div class="ratio-card"><div class="rl">{label}</div>'
            f'<div class="rv">{dv}</div>'
            f'<div class="rb {cls}">{txt}</div></div>')


def _ratio_cards_html(ratios: dict) -> str:
    de  = ratios.get("debt_to_equity")
    em  = ratios.get("ebitda_margin")
    cr  = ratios.get("current_ratio")
    ic  = ratios.get("interest_coverage")
    ds  = ratios.get("dscr")
    cards = (
        _ratio_card("Debt / Equity",   de, f"{de}"  if de  is not None else "N/A", 1.5,  3.0,  higher_better=False) +
        _ratio_card("EBITDA Margin",   em, f"{round(em*100,1)}%" if em is not None else "N/A", 0.10, 0.20) +
        _ratio_card("Current Ratio",   cr, f"{cr}"  if cr  is not None else "N/A", 1.0,  1.5) +
        _ratio_card("Interest Cov.",   ic, f"{ic}×" if ic  is not None else "N/A", 2.0,  4.0) +
        _ratio_card("DSCR",            ds, f"{ds}×" if ds  is not None else "N/A", 1.0,  1.25)
    )
    return f'<div class="ratio-grid">{cards}</div>'


def _run_pipeline(application: CreditApplication) -> tuple[bytes, str]:
    """Run full pipeline, write to output/, return (bytes, filename)."""
    ratios   = compute_ratios(application.financials)
    prompt   = build_prompt(application, ratios)
    sections = generate_memo_text(prompt)
    os.makedirs("output", exist_ok=True)
    slug     = _slugify(application.applicant.company_name)
    today    = date.today().strftime("%Y-%m-%d")
    filename = f"{slug}_{today}_credit_memo.docx"
    path     = os.path.join("output", filename)
    render_docx(sections, application, ratios, path)
    with open(path, "rb") as fh:
        return fh.read(), filename


# ── Session state init ─────────────────────────────────────────────────────────
if "last_result" not in st.session_state:
    st.session_state.last_result = None   # (bytes, filename) | None

# ── Header ────────────────────────────────────────────────────────────────────
api_ok = any(os.getenv(k) for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY"))
badge_key = (f'<span class="fs-badge fs-badge-ok">✓ API Key Set</span>'
             if api_ok else
             '<span class="fs-badge fs-badge-warn">⚠ No API Key</span>')
st.markdown(f"""
<div class="fs-header">
  <div class="fs-logo">FS</div>
  <div>
    <div class="fs-title">FinServe Credit Memo Generator</div>
    <div class="fs-subtitle">AI-Powered Credit Committee Documentation System</div>
  </div>
  <div class="fs-header-badges">
    <span class="fs-badge fs-badge-model">⚡ {_MODEL}</span>
    {badge_key}
  </div>
</div>
""", unsafe_allow_html=True)

# ── Input mode ─────────────────────────────────────────────────────────────────
input_mode = st.radio(
    "Input method", ["📋  Fill Form", "📂  Upload JSON"],
    horizontal=True, label_visibility="collapsed",
)

st.markdown("<br>", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# MODE A — JSON UPLOAD
# ══════════════════════════════════════════════════════════════════════════════
if input_mode == "📂  Upload JSON":
    uploaded = st.file_uploader(
        "Upload a credit application JSON file",
        type=["json"],
        help="File must match the CreditApplication schema — see README for the full format.",
    )

    if uploaded:
        try:
            raw = json.loads(uploaded.read().decode("utf-8"))
            raw.pop("_comment", None)   # strip dev comments from sample files
        except Exception as exc:
            st.error(f"Cannot parse JSON: {exc}")
            st.stop()

        with st.expander("📄 Raw file preview", expanded=False):
            st.json(raw)

        try:
            app_obj = CreditApplication(**raw)
        except Exception as exc:
            st.error(f"Schema validation error — {exc}")
            st.stop()

        ratios_prev = compute_ratios(app_obj.financials)

        col_info, col_ratio = st.columns([1, 2])
        with col_info:
            st.markdown('<p class="fs-label">Application Summary</p>', unsafe_allow_html=True)
            st.markdown(f"**Applicant:** {app_obj.applicant.company_name}")
            st.markdown(f"**Sector:** {app_obj.applicant.sector}")
            st.markdown(f"**Loan amount:** PLN {app_obj.loan_request.amount_pln:,.0f}")
            st.markdown(f"**Term:** {app_obj.loan_request.term_months} months")
        with col_ratio:
            st.markdown('<p class="fs-label">Computed Credit Ratios</p>', unsafe_allow_html=True)
            st.markdown(_ratio_cards_html(ratios_prev), unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            if st.button("🚀  Generate Credit Memo", type="primary", use_container_width=True):
                with st.spinner(f"Calling {_MODEL} and rendering document — ~20 s…"):
                    try:
                        result_bytes, filename = _run_pipeline(app_obj)
                        st.session_state.last_result = (result_bytes, filename)
                    except (ValueError, RuntimeError) as exc:
                        st.error(f"Pipeline error: {exc}")

# ══════════════════════════════════════════════════════════════════════════════
# MODE B — FORM
# ══════════════════════════════════════════════════════════════════════════════
else:
    borrower_type = st.radio(
        "Borrower type",
        ["🏢  Business / Corporate", "👤  Individual / Retail"],
        horizontal=True,
    )
    is_retail = "Individual" in borrower_type

    tab1, tab2, tab3, tab4 = st.tabs(
        ["👤  Applicant", "💰  Loan Request", "📊  Financials", "🔍  Qualitative"]
    )

    # ── TAB 1 — Applicant ────────────────────────────────────────────────────
    with tab1:
        st.markdown('<p class="fs-label">Applicant Profile</p>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            company_name = st.text_input(
                "Full Legal Name *" if not is_retail else "Full Name *",
                placeholder="Nova Tech Solutions Sp. z o.o." if not is_retail else "Jan Kowalski",
            )
            sector = st.selectbox(
                "Sector *",
                ["— select —"] + (BUSINESS_SECTORS if not is_retail else EMPLOYMENT_SECTORS),
            )
            years_operating = st.number_input(
                "Years Since Incorporation *" if not is_retail else "Years Employed *",
                min_value=0, max_value=200, value=3, step=1,
            )
        with c2:
            if is_retail:
                nip = None
                pesel = st.text_input("PESEL (National ID) *", placeholder="85041512345", max_chars=11)
            else:
                nip = st.text_input("NIP (Tax ID) *", placeholder="5213987654", max_chars=10)
                pesel = None

            employees: Optional[int] = None
            if not is_retail:
                employees = int(st.number_input(
                    "Number of Employees *", min_value=1, max_value=500_000, value=20, step=1,
                ))

            registered_address = st.text_input(
                "Registered Office Address *" if not is_retail else "Home Address *",
                placeholder="ul. Złota 59, 00-120 Warszawa, Poland",
            )

    # ── TAB 2 — Loan Request ─────────────────────────────────────────────────
    with tab2:
        st.markdown('<p class="fs-label">Credit Facility Details</p>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            amount_pln = st.number_input(
                "Loan Amount (PLN) *",
                min_value=1_000.0, max_value=500_000_000.0,
                value=400_000.0, step=10_000.0, format="%.2f",
            )
        with c2:
            term_months = int(st.number_input(
                "Term (months) *", min_value=1, max_value=360, value=36, step=6,
            ))
        with c3:
            st.markdown("<br>", unsafe_allow_html=True)
            st.metric("Years", f"{term_months / 12:.1f}")

        purpose = st.text_area(
            "Purpose / Use of Proceeds *",
            placeholder="Describe the intended use of funds in detail…",
            height=110,
        )

    # ── TAB 3 — Financials ───────────────────────────────────────────────────
    with tab3:
        if not is_retail:
            st.markdown(
                '<p class="fs-label">Business Financials — most recent full-year figures (PLN)</p>',
                unsafe_allow_html=True,
            )
            c1, c2, c3 = st.columns(3)
            with c1:
                revenue    = st.number_input("Revenue",    min_value=0.0, value=1_600_000.0, step=50_000.0, format="%.2f")
                ebitda     = st.number_input("EBITDA",     min_value=0.0, value=480_000.0,   step=10_000.0, format="%.2f")
                net_profit = st.number_input("Net Profit", min_value=0.0, value=318_000.0,   step=10_000.0, format="%.2f")
            with c2:
                total_debt   = st.number_input("Total Debt *",   min_value=0.0, value=200_000.0, step=10_000.0, format="%.2f")
                total_equity = st.number_input("Total Equity",   min_value=0.0, value=580_000.0, step=10_000.0, format="%.2f")
            with c3:
                current_assets = st.number_input("Current Assets",      min_value=0.0, value=720_000.0, step=10_000.0, format="%.2f")
                current_liab   = st.number_input("Current Liabilities", min_value=0.0, value=190_000.0, step=10_000.0, format="%.2f")
            annual_income = monthly_expenses = personal_assets = None

        else:
            st.markdown(
                '<p class="fs-label">Personal Finances (PLN)</p>',
                unsafe_allow_html=True,
            )
            c1, c2, c3 = st.columns(3)
            with c1:
                annual_income    = st.number_input("Annual Income *",     min_value=0.0, value=78_000.0,  step=5_000.0,  format="%.2f")
            with c2:
                monthly_expenses = st.number_input("Monthly Expenses *",  min_value=0.0, value=3_200.0,   step=200.0,    format="%.2f")
            with c3:
                personal_assets  = st.number_input("Personal Net Assets", min_value=0.0, value=245_000.0, step=10_000.0, format="%.2f")
            total_debt = st.number_input("Total Existing Debt *",         min_value=0.0, value=35_000.0,  step=5_000.0,  format="%.2f")
            revenue = ebitda = net_profit = total_equity = current_assets = current_liab = None

        # ── Live ratio preview ─────────────────────────────────────────────
        try:
            fin_prev = Financials(
                revenue=revenue or None, ebitda=ebitda or None,
                net_profit=net_profit or None, total_debt=float(total_debt),
                total_equity=total_equity or None,
                current_assets=current_assets or None,
                current_liabilities=current_liab or None,
                annual_income=annual_income or None,
                monthly_expenses=monthly_expenses or None,
                personal_assets=personal_assets or None,
            )
            ratios_live = compute_ratios(fin_prev)
            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown('<p class="fs-label">Live Ratio Preview</p>', unsafe_allow_html=True)
            st.markdown(_ratio_cards_html(ratios_live), unsafe_allow_html=True)
        except Exception:
            pass

    # ── TAB 4 — Qualitative ──────────────────────────────────────────────────
    with tab4:
        st.markdown('<p class="fs-label">Qualitative Credit Factors</p>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            existing_client = st.toggle("Existing Bank Client", value=False)
            repayment_history = st.text_area(
                "Repayment History *",
                placeholder="Describe past repayment behaviour, late payments, defaults…",
                height=130,
            )
        with c2:
            collateral = st.text_area(
                "Collateral / Security *",
                placeholder="Describe proposed security, estimated value, priority ranking…",
                height=85,
            )
            guarantor = st.text_input(
                "Guarantor",
                placeholder="Full name and relationship, or 'None'",
                value="None",
            )

    # ── Generate button ───────────────────────────────────────────────────────
    st.markdown("---")
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        generate_clicked = st.button(
            "🚀  Generate Credit Memo", type="primary", use_container_width=True,
        )

    if generate_clicked:
        # Client-side validation
        errors: list[str] = []
        if not (company_name or "").strip():
            errors.append("Applicant name is required.")
        if sector == "— select —":
            errors.append("Sector must be selected.")
        if not (purpose or "").strip():
            errors.append("Loan purpose is required.")
        if not (registered_address or "").strip():
            errors.append("Address is required.")
        if not (repayment_history or "").strip():
            errors.append("Repayment history is required.")
        if not (collateral or "").strip():
            errors.append("Collateral is required.")
        if is_retail and not (pesel or "").strip():
            errors.append("PESEL is required for retail borrowers.")
        if not is_retail and not (nip or "").strip():
            errors.append("NIP is required for business borrowers.")

        if errors:
            for err in errors:
                st.error(err)
        else:
            try:
                app_obj = CreditApplication(
                    applicant=Applicant(
                        company_name=company_name.strip(),
                        nip=nip.strip() if nip else None,
                        pesel=pesel.strip() if pesel else None,
                        sector=sector,
                        years_operating=int(years_operating),
                        employees=employees,
                        registered_address=registered_address.strip(),
                    ),
                    loan_request=LoanRequest(
                        amount_pln=float(amount_pln),
                        purpose=purpose.strip(),
                        term_months=int(term_months),
                    ),
                    financials=Financials(
                        revenue=float(revenue) if revenue is not None else None,
                        ebitda=float(ebitda) if ebitda is not None else None,
                        net_profit=float(net_profit) if net_profit is not None else None,
                        total_debt=float(total_debt),
                        total_equity=float(total_equity) if total_equity is not None else None,
                        current_assets=float(current_assets) if current_assets is not None else None,
                        current_liabilities=float(current_liab) if current_liab is not None else None,
                        annual_income=float(annual_income) if annual_income is not None else None,
                        monthly_expenses=float(monthly_expenses) if monthly_expenses is not None else None,
                        personal_assets=float(personal_assets) if personal_assets is not None else None,
                    ),
                    qualitative=Qualitative(
                        existing_client=bool(existing_client),
                        repayment_history=repayment_history.strip(),
                        collateral=collateral.strip(),
                        guarantor=(guarantor or "None").strip(),
                    ),
                )
                with st.spinner(f"Calling {_MODEL} and rendering document — ~20 s…"):
                    result_bytes, filename = _run_pipeline(app_obj)
                    st.session_state.last_result = (result_bytes, filename)
            except Exception as exc:
                st.error(f"Pipeline error: {exc}")

# ── Download section ───────────────────────────────────────────────────────────
if st.session_state.last_result:
    result_bytes, filename = st.session_state.last_result
    st.markdown(f"""
    <div class="fs-success">
      <div class="fs-success-icon">✅</div>
      <div>
        <div class="fs-success-title">Credit memo generated successfully</div>
        <div class="fs-success-sub">{filename}</div>
      </div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.download_button(
            label="⬇️  Download Credit Memo (.docx)",
            data=result_bytes,
            file_name=filename,
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
        )
