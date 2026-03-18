# finserve-credit-memo

## What this is

`finserve-credit-memo` is a Python proof-of-concept that automates the first draft of a bank credit memorandum. A credit analyst either fills a structured web form or drops a JSON file containing company profile data, loan parameters, financial statements, and qualitative factors into the tool; the application validates the input, derives key credit ratios, sends a structured prompt to a configurable LLM (currently `gemini-2.5-flash`), and renders a fully formatted multi-page Word document ready for credit committee review. For a financial services firm this eliminates 2–4 hours of manual memo-writing per application, standardises the analytical framework across all analysts, and creates a reproducible audit trail linking every memo back to its source data.

---

## Setup

```bash
# 1. Clone the repository
git clone https://github.com/your-org/finserve-credit-memo.git
cd finserve-credit-memo

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure your Gemini API key (free at aistudio.google.com/apikey)
cp .env.example .env
# Open .env and paste your key:
#   GEMINI_API_KEY=AIza...
```

---

## Web UI

Launch the Streamlit form interface — no JSON file required:

```bash
streamlit run ui.py
```

The UI opens at `http://localhost:8501` and provides:

- **Fill Form** mode — tabbed form with all schema fields, sector dropdowns, business/retail toggle, and live ratio cards that update as you type
- **Upload JSON** mode — drop an existing `.json` file, preview it, and generate in one click
- One-click **.docx download** after generation

A FastAPI REST endpoint is also available for programmatic access:

```bash
uvicorn api:app --reload --port 8000
# Interactive docs: http://localhost:8000/docs
```

---

## Running via CLI

```bash
python main.py --input samples/kowalski_logistics.json
```

The tool will print progress for each pipeline step and, on success, report the full path to the generated document:

```
[1/5] Loading application from: samples/kowalski_logistics.json
      Applicant: Kowalski Logistyka Sp. z o.o.
[2/5] Computing credit ratios …
      Ratios: {'debt_to_equity': 2.8, 'ebitda_margin': 0.1, ...}
[3/5] Building prompt …
      Prompt length: 4,275 characters
[4/5] Calling AI API …
      Received 5 sections: executive_summary, applicant_profile, ...
[5/5] Rendering Word document …

✓ Credit memo generated successfully.
  Output: /path/to/finserve-credit-memo/output/Kowalski_Logistyka_Sp_z_o_o_2026-03-17_credit_memo.docx
```

Output files are written to `output/` and follow the naming convention:

```
{Company_Name}_{YYYY-MM-DD}_credit_memo.docx
```

---

## Input format

The input is a JSON file with four top-level objects. All monetary values are in **Polish złoty (PLN)**.

```jsonc
{
    "applicant": {
        "company_name": "string  — Legal entity name (or full personal name for retail borrowers)",
        "nip": "string? — Polish 10-digit tax ID (business borrowers)",
        "pesel": "string? — Polish 11-digit national ID (retail borrowers only)",
        "sector": "string  — Industry sector (business) or employment sector (retail)",
        "years_operating": "int — Years since incorporation; years employed for retail",
        "employees": "int?   — Headcount; omit for individual borrowers",
        "registered_address": "string — Registered office or home address",
    },
    "loan_request": {
        "amount_pln": "float  — Requested facility size in PLN",
        "purpose": "string — Stated use of proceeds",
        "term_months": "int    — Repayment term in months",
    },
    "financials": {
        // Business borrowers — use these fields:
        "revenue": "float? — Annual turnover",
        "ebitda": "float? — Earnings before interest, tax, depreciation & amortisation",
        "net_profit": "float? — Net profit after tax",
        "total_debt": "float  — Total interest-bearing debt (REQUIRED for all borrower types)",
        "total_equity": "float? — Book equity / shareholders' funds",
        "current_assets": "float? — Current assets",
        "current_liabilities": "float? — Current liabilities",

        // Retail / personal borrowers — use these instead:
        "annual_income": "float? — Gross annual personal income",
        "monthly_expenses": "float? — Total monthly living costs",
        "personal_assets": "float? — Net personal asset value",
    },
    "qualitative": {
        "existing_client": "bool   — Is the applicant an existing bank customer?",
        "repayment_history": "string — Free-text summary of past repayment behaviour",
        "collateral": "string — Description of proposed collateral / security",
        "guarantor": "string — Guarantor name, or \"None\"",
    },
}
```

> **Note:** `total_debt` is the only required field in `financials`. For business borrowers populate the business fields; for retail borrowers populate the personal income fields. The tool will use whichever fields are present when computing ratios.

---

## Sample files

Three representative credit applications are included in `samples/`:

| File                      | Borrower                                                                      | Request                                              | Credit profile                                                                                                                         |
| ------------------------- | ----------------------------------------------------------------------------- | ---------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `kowalski_logistics.json` | Kowalski Logistyka Sp. z o.o. — 6-year-old Polish logistics SME, 42 employees | PLN 850,000 fleet expansion loan, 60 months          | Elevated leverage (D/E 2.8×), thin margins, DSCR below 1.0× — borderline case that stress-tests the recommendation logic               |
| `nova_tech.json`          | Nova Tech Solutions Sp. z o.o. — 3-year-old B2B SaaS company, 18 employees    | PLN 400,000 working capital facility, 36 months      | Strong margins (30% EBITDA), low leverage, short operating track record — tests the model's handling of high-growth early-stage credit |
| `retail_client.json`      | Jan Wiśniewski — individual employed borrower                                 | PLN 120,000 personal home renovation loan, 84 months | Clean repayment history, low debt, personal income fields used instead of business financials — tests the retail borrower schema path  |

---

## Architecture

```
finserve-credit-memo/
├── main.py           Entry point — CLI argument parsing and pipeline orchestration
├── ui.py             Streamlit web UI — form-based data entry and JSON upload
├── api.py            FastAPI REST server — POST /generate returns a .docx stream
├── data_loader.py    JSON ingestion, Pydantic schema validation, credit ratio computation
├── prompt_builder.py Transforms validated application data into a structured LLM prompt
├── llm_client.py     LLM API client — submits prompt, parses XML-tagged response sections
├── doc_renderer.py   python-docx renderer — produces the formatted multi-page Word document
├── samples/          Example JSON credit application input files
└── output/           Generated .docx credit memos (git-ignored)
```

---

## Production roadmap

- **Live CRM / LOS integration** — Replace the JSON file input with a direct API integration to the bank's Loan Origination System (e.g. nCino, Salesforce Financial Services Cloud) so analysts trigger memo generation from within their existing workflow with a single click, pulling verified data automatically rather than transcribing it manually.
- **Web UI for data entry** — Build a lightweight internal web form (e.g. FastAPI + React) that guides analysts through structured data entry with field-level validation, dropdown sector codes, and pre-population from existing customer records, eliminating the need to hand-craft JSON files.
- **PDF financial statement parser** — Integrate a document intelligence layer (e.g. Azure Document Intelligence or a fine-tuned extraction model) to automatically extract revenue, EBITDA, balance-sheet, and cash-flow figures from uploaded audited accounts, removing the manual transcription step for financial data.
- **Audit trail and approval workflow logging** — Persist every generated memo, its source data, computed ratios, and the full LLM prompt/response to a structured database; add a digital approval workflow so credit officers can annotate, approve, or request revisions within the system, creating a complete, regulator-ready audit trail for each credit decision.
