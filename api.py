"""
FastAPI REST API for the finserve-credit-memo pipeline.

Exposes a POST /generate endpoint that accepts a CreditApplication JSON body,
runs the full pipeline, and returns the generated .docx as a file download.
Useful for programmatic access and future system integrations.

Run with:
    uvicorn api:app --reload --port 8000

Interactive docs available at: http://localhost:8000/docs
"""

from __future__ import annotations

import io
import os
import re
from datetime import date

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

load_dotenv()

from data_loader import CreditApplication, compute_ratios
from prompt_builder import build_prompt
from llm_client import generate_memo_text, _MODEL
from doc_renderer import render_docx

app = FastAPI(
    title="FinServe Credit Memo API",
    description=(
        "AI-powered credit memo generation pipeline. "
        "Submit a structured CreditApplication JSON body and receive "
        "a formatted Word document ready for credit committee review."
    ),
    version="1.0.0",
)


def _slugify(name: str) -> str:
    return re.sub(r"[^\w]+", "_", name).strip("_")


@app.get("/health", tags=["System"])
def health() -> dict:
    """Liveness check — returns service name and active model."""
    return {"status": "ok", "service": "finserve-credit-memo", "model": _MODEL}


@app.post(
    "/generate",
    tags=["Memo"],
    summary="Generate a credit memo",
    response_description="A formatted .docx Word document",
)
def generate(application: CreditApplication) -> StreamingResponse:
    """
    Run the full credit memo pipeline for the provided application data.

    Accepts a complete `CreditApplication` JSON body, derives credit ratios,
    calls the configured LLM to produce the five narrative sections, renders
    a formatted Word document, and streams it back as a file download.
    """
    try:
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
            content = fh.read()

        return StreamingResponse(
            io.BytesIO(content),
            media_type=(
                "application/vnd.openxmlformats-officedocument"
                ".wordprocessingml.document"
            ),
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
