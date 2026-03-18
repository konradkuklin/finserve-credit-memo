"""
Constructs the structured prompt sent to the LLM.

Transforms validated company and financial data into a detailed, role-specific
prompt that instructs the model to produce all required sections of a credit memo
in a consistent, XML-tagged format.
"""

from data_loader import CreditApplication

# ── Section tags expected in the LLM response ─────────────────────────────────
SECTION_TAGS = [
    "executive_summary",
    "applicant_profile",
    "financial_analysis",
    "risk_assessment",
    "recommendation",
]


def build_prompt(application: CreditApplication, ratios: dict) -> str:
    """
    Construct the full prompt string to be submitted to the LLM.

    The prompt provides all applicant, loan, financial, ratio, and qualitative
    data in clearly labelled sections and gives the model precise instructions
    on tone, structure, and output format.

    Parameters
    ----------
    application:
        Validated :class:`~data_loader.CreditApplication` object.
    ratios:
        Dict of computed credit ratios as returned by
        :func:`~data_loader.compute_ratios`.

    Returns
    -------
    str
        A complete prompt ready to be passed as the ``user`` message to the
        OpenAI chat completion endpoint.
    """
    a = application.applicant
    lr = application.loan_request
    f = application.financials
    q = application.qualitative

    # ── Helper: format optional float as PLN string or "N/A" ──────────────────
    def pln(val):
        return f"PLN {val:,.2f}" if val is not None else "N/A"

    def ratio_str(val):
        return str(val) if val is not None else "N/A"

    # ── Applicant block ────────────────────────────────────────────────────────
    id_field = f"NIP: {a.nip}" if a.nip else f"PESEL: {a.pesel or 'N/A'}"
    employees_line = f"Employees: {a.employees}" if a.employees is not None else "Borrower type: Individual (retail)"

    applicant_block = f"""
APPLICANT DETAILS
-----------------
Name/Entity      : {a.company_name}
{id_field}
Sector           : {a.sector}
Years operating  : {a.years_operating}
{employees_line}
Registered address: {a.registered_address}
""".strip()

    # ── Loan request block ─────────────────────────────────────────────────────
    loan_block = f"""
LOAN REQUEST
------------
Amount requested : {pln(lr.amount_pln)}
Purpose          : {lr.purpose}
Term             : {lr.term_months} months ({lr.term_months / 12:.1f} years)
""".strip()

    # ── Financials block ───────────────────────────────────────────────────────
    if f.revenue is not None:
        fin_block = f"""
FINANCIAL DATA (most recent annual figures)
-------------------------------------------
Revenue          : {pln(f.revenue)}
EBITDA           : {pln(f.ebitda)}
Net Profit       : {pln(f.net_profit)}
Total Debt       : {pln(f.total_debt)}
Total Equity     : {pln(f.total_equity)}
Current Assets   : {pln(f.current_assets)}
Current Liab.    : {pln(f.current_liabilities)}
""".strip()
    else:
        fin_block = f"""
FINANCIAL DATA (personal / retail borrower)
-------------------------------------------
Annual Income    : {pln(f.annual_income)}
Monthly Expenses : {pln(f.monthly_expenses)}
Personal Assets  : {pln(f.personal_assets)}
Total Debt       : {pln(f.total_debt)}
""".strip()

    # ── Ratios block ───────────────────────────────────────────────────────────
    ratios_block = f"""
COMPUTED CREDIT RATIOS
  (Assumptions: interest = 5% of total debt p.a.; debt service = total debt ÷ 5 yrs + interest)
----------------------
Debt-to-Equity   : {ratio_str(ratios.get('debt_to_equity'))}
EBITDA Margin    : {ratio_str(ratios.get('ebitda_margin'))} ({(ratios.get('ebitda_margin') or 0) * 100:.1f}%)
Current Ratio    : {ratio_str(ratios.get('current_ratio'))}
Interest Coverage: {ratio_str(ratios.get('interest_coverage'))}×
DSCR             : {ratio_str(ratios.get('dscr'))}×
""".strip()

    # ── Qualitative block ──────────────────────────────────────────────────────
    qual_block = f"""
QUALITATIVE FACTORS
-------------------
Existing client      : {"Yes" if q.existing_client else "No"}
Repayment history    : {q.repayment_history}
Collateral / security: {q.collateral}
Guarantor            : {q.guarantor}
""".strip()

    # ── Full prompt ────────────────────────────────────────────────────────────
    prompt = f"""You are a senior credit analyst at a Polish commercial bank preparing a formal credit memo for the Credit Committee. Write in a precise, professional financial register. Do not use bullet points unless they are nested inside a section — prefer concise prose paragraphs.

Below is the complete data for this credit application. Use ALL of it.

{applicant_block}

{loan_block}

{fin_block}

{ratios_block}

{qual_block}

─────────────────────────────────────────────────────────────────────────────
OUTPUT INSTRUCTIONS
─────────────────────────────────────────────────────────────────────────────
Produce exactly the following five sections. Each section must be wrapped in its XML tag with NO whitespace between the tag and content. Do not output anything outside the tags.

<executive_summary>
2–3 paragraph narrative. Introduce the applicant, the nature of the request, and your headline credit view. Include the loan amount, purpose, and tenor in the first sentence.
</executive_summary>

<applicant_profile>
Describe the company or individual: legal form, sector, operating history, size, and any strategic context relevant to the lending decision.
</applicant_profile>

<financial_analysis>
Analyse the applicant's financial position using the data provided. You MUST comment individually on each of the five ratios below, stating clearly whether each is healthy, borderline, or concerning for a lender and explaining why:
  1. Debt-to-Equity  — benchmark: ≤1.5× healthy, 1.5–3.0× borderline, >3.0× concerning
  2. EBITDA Margin   — benchmark: >20% healthy, 10–20% borderline, <10% concerning
  3. Current Ratio   — benchmark: >1.5 healthy, 1.0–1.5 borderline, <1.0 concerning
  4. Interest Coverage — benchmark: >4× healthy, 2–4× borderline, <2× concerning
  5. DSCR            — benchmark: >1.25× healthy, 1.0–1.25× borderline, <1.0× concerning (lender red flag)
Conclude with an overall view of financial strength.
</financial_analysis>

<risk_assessment>
Identify between 3 and 5 material credit risks specific to this applicant and transaction. For each risk, provide a mitigant. Format as a numbered list: "Risk N: [title] — [description]. Mitigant: [mitigant]."
</risk_assessment>

<recommendation>
State your recommendation as exactly one of: Approve | Conditional Approve | Decline.
If Approve or Conditional Approve: propose specific terms including interest rate (reference Polish WIBOR + spread), repayment schedule, required covenants (at least two financial covenants with threshold values drawn from the ratio analysis), and any conditions precedent.
If Decline: state the primary reasons and whether the applicant could reapply and under what conditions.
</recommendation>

Return only the XML-tagged sections. No preamble, no commentary outside the tags."""

    return prompt
