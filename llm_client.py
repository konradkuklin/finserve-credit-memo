"""
Handles all communication with the OpenAI API.

Loads credentials from environment variables (falling back to interactive input),
submits the constructed prompt to the gpt-4o-mini chat completion endpoint,
parses XML-tagged sections from the response, and returns them as a structured
dict ready for the document renderer.
"""

import os
import re

from openai import OpenAI

from prompt_builder import SECTION_TAGS


_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
_MODEL    = "gemini-2.5-flash"
_ENV_KEY  = "GEMINI_API_KEY"
_SYSTEM_MESSAGE = (
    "You are a senior credit analyst at a Polish commercial bank. "
    "You write precise, formal credit memoranda for internal Credit Committee review. "
    "You always follow the output format instructions exactly."
)


def generate_memo_text(prompt: str) -> dict:
    """
    Submit *prompt* to the OpenAI chat completion API and return the parsed
    credit memo sections as a dictionary.

    The function expects the model to return exactly five XML-tagged sections
    (see :data:`~prompt_builder.SECTION_TAGS`).  Each section's inner text is
    stripped of leading/trailing whitespace before being stored.

    Parameters
    ----------
    prompt:
        The fully constructed prompt string produced by
        :func:`~prompt_builder.build_prompt`.

    Returns
    -------
    dict
        Keys: ``executive_summary``, ``applicant_profile``,
        ``financial_analysis``, ``risk_assessment``, ``recommendation``.
        Values are the raw text content of each XML-tagged section.

    Raises
    ------
    ValueError
        If one or more expected XML sections are absent from the model response.
        The error message names every missing section.
    RuntimeError
        If the OpenAI API call fails for any reason (network error, auth error,
        rate-limit, etc.).  The original exception is chained for full context.
    """
    # ── Resolve API key ────────────────────────────────────────────────────────
    api_key = os.getenv(_ENV_KEY)
    if not api_key:
        print(
            f"{_ENV_KEY} is not set in the environment. "
            "Please enter it now (input will not be echoed)."
        )
        import getpass
        api_key = getpass.getpass(f"{_ENV_KEY}: ").strip()
        if not api_key:
            raise RuntimeError(
                f"No API key provided for {_ENV_KEY} — cannot call the API."
            )

    # ── Call the API ───────────────────────────────────────────────────────────
    masked_key = api_key[:8] + "..." + api_key[-4:]
    print(f"      [debug] env key : {_ENV_KEY}")
    print(f"      [debug] api key : {masked_key}")
    print(f"      [debug] model   : {_MODEL}")
    print(f"      [debug] base url: {_BASE_URL or 'https://api.openai.com (default)'}")
    client = OpenAI(api_key=api_key, base_url=_BASE_URL)

    try:
        response = client.chat.completions.create(
            model=_MODEL,
            messages=[
                {"role": "system", "content": _SYSTEM_MESSAGE},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,       # Low temperature for consistent, factual prose
            max_tokens=4096,
        )
    except Exception as exc:
        raise RuntimeError(
            f"OpenAI API request failed: {exc}"
        ) from exc

    raw_text: str = response.choices[0].message.content or ""

    # ── Parse XML-tagged sections ──────────────────────────────────────────────
    sections: dict = {}
    missing: list[str] = []

    for tag in SECTION_TAGS:
        pattern = rf"<{tag}>(.*?)</{tag}>"
        match = re.search(pattern, raw_text, re.DOTALL)
        if match:
            sections[tag] = match.group(1).strip()
        else:
            missing.append(tag)

    if missing:
        raise ValueError(
            f"The model response is missing the following required section(s): "
            f"{', '.join(missing)}. "
            f"Raw response snippet: {raw_text[:500]!r}"
        )

    return sections
