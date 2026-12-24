"""Optional OpenAI-compatible LLM fallback for messy Indian deal-room PDFs."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from india_dataroom_parser.models import Citation, ExtractedField
from india_dataroom_parser.utils import make_snippet

_FENCE = chr(96) * 3


@dataclass
class LLMConfig:
    """Configuration for optional OpenAI-compatible LLM extraction fallback."""

    enabled: bool = False
    base_url: str = "http://localhost:11434/v1"
    model: str = "qwen2.5:7b"
    api_key: str | None = None
    timeout_sec: float = 30.0


def extract_fields_with_llm(
    rel_path: str,
    doc_type: str,
    raw_text: str,
    config: LLMConfig,
) -> tuple[list[ExtractedField], list[str]]:
    """Call an OpenAI-compatible /chat/completions endpoint to extract fields with citations.

    Returns (fields, warnings). Never raises on network/rate-limit errors.
    """
    if not config.enabled:
        return [], []

    endpoint = config.base_url.rstrip("/") + "/chat/completions"
    prompt = (
        "Extract key financial diligence fields from this Indian deal-room document excerpt. "
        'Return ONLY valid JSON: {"fields": [{"name": str, "value": number|string, '
        '"unit": "INR"|"text", "page": int, "snippet": str}]}. '
        "Only extract values explicitly present in the text; never invent numbers.\n\n"
        f"Document type: {doc_type}\n"
        f"Text:\n{raw_text[:8000]}"
    )

    payload = json.dumps(
        {
            "model": config.model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": "You are a strict financial document extraction engine. Output JSON only."},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")

    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"

    req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=config.timeout_sec) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return [], [f"LLM fallback HTTP {exc.code} for {rel_path} (skipped)."]
    except Exception as exc:
        return [], [f"LLM fallback unavailable for {rel_path}: {exc}"]

    try:
        content = body["choices"][0]["message"]["content"]
        cleaned = content.strip()
        if cleaned.startswith(_FENCE):
            lines = cleaned.splitlines()
            cleaned = "\n".join(lines[1:-1] if lines[-1].startswith(_FENCE) else lines[1:])
        parsed = json.loads(cleaned)
    except Exception as exc:
        return [], [f"LLM fallback returned non-JSON for {rel_path}: {exc}"]

    fields: list[ExtractedField] = []
    for item in parsed.get("fields", []):
        if not isinstance(item, dict) or "name" not in item or "value" not in item:
            continue
        page = item.get("page")
        page_int = int(page) if isinstance(page, int) else None
        loc = f"page {page_int}" if page_int else "llm_extracted"
        snippet = make_snippet(str(item.get("snippet") or item["value"]))
        fields.append(
            ExtractedField(
                name=str(item["name"]),
                value=item["value"],
                unit=item.get("unit"),
                confidence=0.75,
                extractor="llm_fallback",
                citation=Citation(file=rel_path, location=loc, page=page_int, snippet=snippet),
            )
        )

    return fields, []
