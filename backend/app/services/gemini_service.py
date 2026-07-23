from __future__ import annotations

import json
import time
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.core.config import settings

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _extract_text_from_response(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gemini returned no candidates.",
        )
    first = candidates[0]
    content = first.get("content") if isinstance(first, dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gemini returned an unexpected response shape.",
        )
    text_parts: list[str] = []
    for part in parts:
        if isinstance(part, dict) and isinstance(part.get("text"), str):
            text_parts.append(part["text"])
    out = "\n".join(text_parts).strip()
    if not out:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Gemini returned empty content.",
        )
    return out


def _call_model(model: str, prompt: str) -> str:
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Gemini API key is not configured.",
        )
    url = f"{GEMINI_API_BASE}/{model}:generateContent"
    params = {"key": settings.gemini_api_key}
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    with httpx.Client(timeout=settings.gemini_timeout_seconds) as client:
        response = client.post(url, params=params, json=body)
        response.raise_for_status()
        payload = response.json()
    return _extract_text_from_response(payload)


def _run_with_retry(model: str, prompt: str) -> str:
    last_error: Exception | None = None
    for attempt in range(1, settings.gemini_retry_attempts + 1):
        try:
            return _call_model(model, prompt)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt >= settings.gemini_retry_attempts:
                break
            sleep_seconds = 0.8 * (2 ** (attempt - 1))
            time.sleep(sleep_seconds)
    assert last_error is not None
    raise last_error


def generate_json_text(prompt: str) -> tuple[str, str]:
    """
    Returns: (raw_json_like_text, model_used)
    Tries primary model first, then fallback.
    """
    errors: list[str] = []
    for model in [settings.gemini_model, settings.gemini_fallback_model]:
        if not model:
            continue
        try:
            return _run_with_retry(model, prompt), model
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{model}: {exc}")
            continue
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Gemini request failed on primary and fallback models.",
    )


def repair_json_text(raw_output: str) -> tuple[str, str]:
    repair_prompt = (
        "You are a JSON repair assistant.\n"
        "Convert the following content into strict JSON only.\n"
        "Output exactly one JSON object with keys: target_profile, buying_signals, search_queries, notes.\n"
        "No markdown fences, no extra text.\n\n"
        f"Input:\n{raw_output}"
    )
    return generate_json_text(repair_prompt)


def parse_json_from_text(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    try:
        obj = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError("Gemini output is not valid JSON.") from exc
    if not isinstance(obj, dict):
        raise ValueError("Gemini output must be a JSON object.")
    return obj

