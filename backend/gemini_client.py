"""Async Google Gemini client (structured JSON output).

The API key comes ONLY from the ``GEMINI_API_KEY`` environment
variable — it is never hardcoded, logged or returned. The model comes
from ``GEMINI_MODEL`` (default ``gemini-2.5-flash``) with
``gemini-2.0-flash`` as a fallback when the primary model is
unavailable (HTTP 404/400).

Every failure mode raises :class:`GeminiUnavailable`, so callers (the
LangGraph agent nodes) can fall back to the deterministic engine and
the workflow never breaks.
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional

import httpx

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-2.5-flash"
FALLBACK_MODEL = "gemini-2.0-flash"
TIMEOUT_SECONDS = 60.0

_last_model_used: Optional[str] = None
_last_usage: dict[str, Any] = {}


class GeminiUnavailable(Exception):
    """Gemini is not configured or the call failed; use the fallback."""


def is_configured() -> bool:
    """True when a Gemini API key is present in the environment."""
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def current_model() -> str:
    """Configured model name (env ``GEMINI_MODEL`` or the default)."""
    return os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL


def last_model_used() -> str:
    """Model that last answered successfully (or the configured one)."""
    return _last_model_used or current_model()


def last_usage() -> dict[str, Any]:
    """Token usage reported by the last successful Gemini response.

    Keys mirror the API's ``usageMetadata`` (promptTokenCount,
    candidatesTokenCount, totalTokenCount); empty when the provider
    did not report usage — callers must not invent numbers.
    """
    return dict(_last_usage)


def _candidate_models() -> list[str]:
    models = [current_model(), FALLBACK_MODEL]
    seen: list[str] = []
    for model in models:
        if model and model not in seen:
            seen.append(model)
    return seen


async def _call_model(
    client: httpx.AsyncClient,
    model: str,
    api_key: str,
    system: str,
    user: str,
    schema: dict[str, Any],
) -> dict[str, Any]:
    response = await client.post(
        f"{API_BASE}/{model}:generateContent",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        json={
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
                "responseSchema": schema,
            },
        },
    )
    if response.status_code != 200:
        error = GeminiUnavailable(f"Gemini API error {response.status_code}")
        error.status_code = response.status_code  # type: ignore[attr-defined]
        raise error
    data = response.json()
    usage = data.get("usageMetadata")
    if isinstance(usage, dict):
        _last_usage.clear()
        _last_usage.update(
            {k: usage[k] for k in
             ("promptTokenCount", "candidatesTokenCount", "totalTokenCount")
             if isinstance(usage.get(k), (int, float))}
        )
    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    text = "".join(part.get("text", "") for part in parts)
    if not text.strip():
        raise GeminiUnavailable("Gemini returned an empty response")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GeminiUnavailable("Gemini returned invalid JSON") from exc
    if not isinstance(parsed, dict):
        raise GeminiUnavailable("Gemini returned a non-object JSON payload")
    return parsed


async def call_json(system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Call Gemini with a system/user prompt and a JSON response schema.

    Returns the parsed JSON object. Raises :class:`GeminiUnavailable`
    when no key is configured or every candidate model fails.
    """
    global _last_model_used
    _last_usage.clear()  # never attribute a previous call's usage
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiUnavailable("GEMINI_API_KEY is not configured")

    last_error: Optional[Exception] = None
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
        for model in _candidate_models():
            try:
                result = await _call_model(client, model, api_key, system, user, schema)
                _last_model_used = model
                return result
            except GeminiUnavailable as exc:
                last_error = exc
                # Only try the next model if this one does not exist /
                # is unavailable for this key.
                if getattr(exc, "status_code", None) not in (404, 400):
                    break
            except Exception as exc:  # network, timeout, malformed payload…
                last_error = GeminiUnavailable(f"Gemini call failed: {exc.__class__.__name__}")
                break
    raise last_error or GeminiUnavailable("Gemini unavailable")
