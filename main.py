"""
Entry point for the finserve-credit-memo application.

Orchestrates the end-to-end pipeline: reads a JSON input file provided by a credit
analyst, coordinates data loading, prompt construction, LLM inference, and Word
document rendering, then writes the final credit memo to the output directory.
"""

import argparse
import os
import re
import sys
from datetime import date

from dotenv import load_dotenv

from data_loader import load_application, compute_ratios
from prompt_builder import build_prompt
from llm_client import generate_memo_text, _MODEL, _ENV_KEY
from doc_renderer import render_docx

# Load environment variables from .env (no-op if the file doesn't exist)
load_dotenv()


def _slugify(name: str) -> str:
    """Replace spaces and non-alphanumeric characters with underscores."""
    return re.sub(r"[^\w]+", "_", name).strip("_")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="finserve-credit-memo",
        description="AI-powered credit memo generator for credit committee review.",
    )
    parser.add_argument(
        "--input",
        required=True,
        metavar="FILE",
        help="Path to the analyst-supplied JSON credit application file.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the full credit memo generation pipeline."""
    args = _parse_args()

    try:
        # ── Step 1: Load and validate the application ──────────────────────────
        print(f"[1/5] Loading application from: {args.input}")
        application = load_application(args.input)
        print(f"      Applicant: {application.applicant.company_name}")

        # ── Step 2: Compute credit ratios ──────────────────────────────────────
        print("[2/5] Computing credit ratios …")
        ratios = compute_ratios(application.financials)
        print(f"      Ratios: {ratios}")

        # ── Step 3: Build LLM prompt ───────────────────────────────────────────
        print("[3/5] Building prompt …")
        prompt = build_prompt(application, ratios)
        print(f"      Prompt length: {len(prompt):,} characters")

        # ── Step 4: Call the LLM ───────────────────────────────────────────────
        print(f"[4/5] Calling {_ENV_KEY.replace('_API_KEY', '')} API ({_MODEL}) …")
        sections = generate_memo_text(prompt)
        print(f"      Received {len(sections)} sections: {', '.join(sections.keys())}")

        # ── Step 5: Render the Word document ───────────────────────────────────
        print("[5/5] Rendering Word document …")
        os.makedirs("output", exist_ok=True)
        company_slug = _slugify(application.applicant.company_name)
        today = date.today().strftime("%Y-%m-%d")
        output_filename = f"{company_slug}_{today}_credit_memo.docx"
        output_path = os.path.join("output", output_filename)
        render_docx(sections, application, ratios, output_path)

        print()
        print("✓ Credit memo generated successfully.")
        print(f"  Output: {os.path.abspath(output_path)}")

    except ValueError as exc:
        print(f"\n[ERROR] Validation failed: {exc}", file=sys.stderr)
        sys.exit(1)
    except RuntimeError as exc:
        print(f"\n[ERROR] Runtime error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

