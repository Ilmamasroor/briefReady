"""Extraction through Groq. Same prompt and output shape as extract.py (Gemini)."""
import json
import os

import httpx

from extract import SYSTEM_INSTRUCTION, _build_prompt, _normalize_missing_items
from models import ModelOutput

URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"
TIMEOUT_SECONDS = 20


def extract_groq(request_text: str) -> ModelOutput:
    """Return validated items from Groq, or raise so the caller can try something else."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not set")
    model = os.getenv("GROQ_MODEL") or DEFAULT_MODEL
    schema = json.dumps(ModelOutput.model_json_schema(), separators=(",", ":"))
    body = {
        "model": model,
        "messages": [
            {"role": "system",
             "content": f"{SYSTEM_INSTRUCTION}\nReply with one JSON object matching this JSON schema:\n{schema}"},
            {"role": "user", "content": _build_prompt(request_text)},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
        "max_completion_tokens": 3500,
    }
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"  # faster, and uses fewer tokens
    response = httpx.post(URL, json=body, timeout=TIMEOUT_SECONDS,
                          headers={"Authorization": f"Bearer {api_key}"})
    if response.status_code != 200:
        raise RuntimeError(f"Groq {response.status_code}: {response.text[:200]}")
    content = response.json()["choices"][0]["message"]["content"]
    output = ModelOutput.model_validate_json(content)
    if not output.items:  # valid JSON but nothing extracted: let the backup answer
        raise RuntimeError("Groq returned no items")
    return _normalize_missing_items(output)
