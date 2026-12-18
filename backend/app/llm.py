"""Optional OpenAI-compatible chat completions transport.

Works with OpenAI, OpenRouter, Groq and local servers such as Ollama's
``/v1`` endpoint by changing ``OPENAI_BASE_URL`` and ``OPENAI_MODEL``.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from .config import settings

logger = logging.getLogger("vega.llm")


async def complete(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.6,
    max_tokens: int = 800,
) -> str | None:
    if not settings.llm_configured:
        return None

    payload: dict[str, Any] = {
        "model": settings.openai_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    url = f"{settings.openai_base_url}/chat/completions"

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
        content = data["choices"][0]["message"]["content"]
        return str(content).strip() if content else None
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        logger.warning("LLM request failed: %s", exc)
        return None
