# NOTE: In production this module would be replaced by a live CRM / Loan Origination
# System (LOS) integration that pulls application data directly from the bank's core
# banking platform (e.g. Salesforce Financial Services Cloud, nCino, or a bespoke
# internal API).  The JSON-file approach here is for POC / offline demonstration only.

"""
Responsible for reading, validating, and lightly enriching the analyst-supplied
JSON input file.

Uses Pydantic models to parse and enforce the expected schema for company profile
data, financial statements, and deal parameters before passing clean data to the
rest of the pipeline.  Also exposes ``compute_ratios`` for deriving standard credit
metrics from the validated financial data.
"""

import json
from typing import Optional

from pydantic import BaseModel, ValidationError


# ── Pydantic models ────────────────────────────────────────────────────────────


class Applicant(BaseModel):
    """Profile of the loan applicant — corporate or individual."""

    company_name: str            # Legal entity name; use full personal name for retail
    nip: Optional[str] = None    # Polish 10-digit tax ID; omit for retail borrowers
    pesel: Optional[str] = None  # Polish 11-digit national ID; retail borrowers only
    sector: str                  # Industry sector (business) or employment sector (retail)
    years_operating: int         # Years since incorporation; years employed for retail
    employees: Optional[int] = None  # Headcount; omit for individual borrowers
    registered_address: str      # Registered office or home address


class LoanRequest(BaseModel):
    """Details of the credit facility being requested."""

    amount_pln: float   # Requested facility size in Polish złoty
    purpose: str        # Stated use of proceeds
    term_months: int    # Repayment term in months


class Financials(BaseModel):
    """
    Annual financial data for the applicant.

    For **business** borrowers populate the standard business fields.
    For **retail / personal** borrowers use the personal income fields
    (``annual_income``, ``monthly_expenses``, ``personal_assets``) and map
    existing personal liabilities to ``total_debt``; leave business fields as
    ``None``.
    """

    # ── Business financials ───────────────────────────────────────────────────
    revenue: Optional[float] = None             # Annual turnover (PLN)
    ebitda: Optional[float] = None              # Earnings before interest, tax, D&A (PLN)
    net_profit: Optional[float] = None          # Net profit after tax (PLN)
    total_debt: float                           # Total interest-bearing debt (PLN)
    total_equity: Optional[float] = None        # Book equity / shareholders' funds (PLN)
    current_assets: Optional[float] = None      # Current assets (PLN)
    current_liabilities: Optional[float] = None # Current liabilities (PLN)

    # ── Personal / retail fields ──────────────────────────────────────────────
    annual_income: Optional[float] = None       # Gross annual income — retail borrowers
    monthly_expenses: Optional[float] = None    # Total monthly living costs — retail
    personal_assets: Optional[float] = None     # Net personal asset value — retail


class Qualitative(BaseModel):
    """Qualitative credit factors captured during origination."""

    existing_client: bool    # Is the applicant an existing bank customer?
    repayment_history: str   # Free-text summary of past repayment behaviour
    collateral: str          # Description of proposed collateral / security
    guarantor: str           # Guarantor name, or "None"


class CreditApplication(BaseModel):
    """Root model representing a complete credit application package."""

    applicant: Applicant
    loan_request: LoanRequest
    financials: Financials
    qualitative: Qualitative


# ── Public functions ───────────────────────────────────────────────────────────


def load_application(file_path: str) -> CreditApplication:
    """
    Read a JSON file from *file_path* and return a validated
    :class:`CreditApplication`.

    Parameters
    ----------
    file_path:
        Absolute or relative path to the analyst-supplied JSON input file.

    Returns
    -------
    CreditApplication
        A fully validated application object ready for downstream processing.

    Raises
    ------
    FileNotFoundError
        If the file does not exist at the given path.
    ValueError
        If the JSON is malformed or any required field is missing or has the
        wrong type.  The error message lists each offending field and the
        reason for rejection so the analyst can fix the input file directly.
    """
    try:
        with open(file_path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        raise FileNotFoundError(f"Input file not found: {file_path}")
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Cannot parse JSON from '{file_path}': {exc}"
        ) from exc

    try:
        return CreditApplication(**raw)
    except ValidationError as exc:
        # Reformat pydantic's error list into a single human-readable message
        problems = "; ".join(
            f"[{' → '.join(str(loc) for loc in err['loc'])}] {err['msg']}"
            for err in exc.errors()
        )
        raise ValueError(
            f"Credit application in '{file_path}' failed validation — {problems}"
        ) from exc


def compute_ratios(financials: Financials) -> dict:
    """
    Derive key credit ratios from a validated :class:`Financials` object.

    For business borrowers ratios are computed from standard P&L and
    balance-sheet figures.  For retail borrowers ``annual_income`` is used
    as a proxy for revenue / EBITDA where the business fields are absent.

    **Assumptions** (inputs lack data to derive these precisely):

    * Annual interest expense  = ``total_debt`` × 5 % (assumed blended rate).
    * Annual debt-service      = (``total_debt`` ÷ 5 years) + annual interest
      (5-year standard amortisation assumed for the existing debt portfolio).

    Parameters
    ----------
    financials:
        Validated financial data from a :class:`CreditApplication`.

    Returns
    -------
    dict
        Keys: ``debt_to_equity``, ``ebitda_margin``, ``current_ratio``,
        ``interest_coverage``, ``dscr``.  Any ratio that cannot be computed
        (missing inputs or zero denominator) is returned as ``None``.
    """
    # Earnings proxy: prefer EBITDA → net_profit → annual_income
    earnings = financials.ebitda or financials.net_profit or financials.annual_income

    # Revenue proxy: prefer revenue → annual_income
    top_line = financials.revenue or financials.annual_income

    # Equity / net-worth proxy
    equity = financials.total_equity or financials.personal_assets

    # Current liabilities proxy: balance-sheet figure → annualised monthly expenses
    curr_liab = financials.current_liabilities or (
        financials.monthly_expenses * 12 if financials.monthly_expenses else None
    )

    # Current assets proxy: balance-sheet figure → personal assets
    current_assets = financials.current_assets or financials.personal_assets

    # ── Assumption-based intermediaries ──────────────────────────────────────
    annual_interest = financials.total_debt * 0.05          # 5 % blended rate
    annual_principal = financials.total_debt / 5.0          # 5-year amortisation
    annual_debt_service = annual_principal + annual_interest

    # ── Ratios (with zero-division guard) ─────────────────────────────────────
    debt_to_equity = (
        round(financials.total_debt / equity, 2) if equity else None
    )
    ebitda_margin = (
        round(earnings / top_line, 2)
        if (earnings is not None and top_line) else None
    )
    current_ratio = (
        round(current_assets / curr_liab, 2)
        if (current_assets is not None and curr_liab) else None
    )
    interest_coverage = (
        round(earnings / annual_interest, 2)
        if (earnings is not None and annual_interest) else None
    )
    dscr = (
        round(earnings / annual_debt_service, 2)
        if (earnings is not None and annual_debt_service) else None
    )

    return {
        "debt_to_equity": debt_to_equity,
        "ebitda_margin": ebitda_margin,
        "current_ratio": current_ratio,
        "interest_coverage": interest_coverage,
        "dscr": dscr,
    }

