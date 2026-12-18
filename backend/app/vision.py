"""Screen understanding through an OpenAI-compatible vision model."""

from __future__ import annotations

import base64
import logging
from typing import Any

import httpx

from .config import settings

logger = logging.getLogger("vega.vision")

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_TYPES = {"image/png", "image/jpeg", "image/webp"}


class VisionUnavailable(RuntimeError):
    """Raised when no vision-capable model is configured."""


class VisionError(RuntimeError):
    """Raised when the vision request fails."""


def _language_rule(lang: str) -> str:
    return {
        "ta": "Answer in Tamil, keeping product and technical names in English.",
        "en": "Answer in clear, professional English.",
        "mixed": "Answer in a natural Tamil-English mix: Tamil framing, English technical details.",
    }.get(lang, "Answer in clear, professional English.")


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            str(part.get("text", "")).strip()
            for part in content
            if isinstance(part, dict) and part.get("text")
        ]
        return "\n".join(part for part in parts if part).strip()
    return ""


async def analyze_image(data: bytes, mime: str, question: str, lang: str = "en") -> str:
    """Ask a vision model about a screenshot. Never logs image content."""
    if not settings.llm_api_key:
        raise VisionUnavailable(
            "Screen vision needs GEMINI_API_KEY or OPENAI_API_KEY. "
            "Add it to backend/.env and restart the backend."
        )
    if not data:
        raise VisionError("The screenshot was empty. Please try again.")
    if len(data) > MAX_IMAGE_BYTES:
        raise VisionError("The screenshot is larger than 8 MB. Please capture a smaller region.")
    if mime not in ALLOWED_TYPES:
        raise VisionError("Unsupported image type. Use PNG, JPEG or WebP.")

    question = question.strip()[:600] or "What's on my screen? Describe the main content."
    data_url = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    if settings.llm_provider == "gemini":
        system_instruction = (
            "You are VEGA, a calm, precise visual assistant for a bilingual English–Tamil user. "
            "Describe only what is actually visible in the screenshot. Do not invent windows, "
            "text, people or UI elements. If something is unreadable, say so. Transcribe important "
            "visible text when asked. Mention the app or window name when it is clear. Keep the reply "
            "under 180 words unless the user asks for detail. " + _language_rule(lang)
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{
                "role": "user",
                "parts": [
                    {"text": question},
                    {
                        "inline_data": {
                            "mime_type": mime,
                            "data": base64.b64encode(data).decode("ascii"),
                        }
                    },
                ],
            }],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 700},
        }
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.vision_model}:generateContent"
        )
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    url,
                    params={"key": settings.gemini_api_key},
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
            parts = body["candidates"][0]["content"]["parts"]
            text = "".join(str(part.get("text") or "") for part in parts).strip()
            return text
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            logger.warning("Gemini vision request failed: %s", exc)
            raise VisionError("The vision service could not analyse that screenshot. Please try again.") from exc

    messages = [
        {
            "role": "system",
            "content": (
                "You are VEGA, a calm, precise visual assistant for a bilingual English–Tamil user. "
                "Describe only what is actually visible in the screenshot. Do not invent windows, "
                "text, people or UI elements. If something is unreadable, say so. Transcribe important "
                "visible text when asked. Mention the app or window name when it is clear. Keep the reply "
                "under 180 words unless the user asks for detail. " + _language_rule(lang)
            ),
        },
        {
            "role": "user",
            "content": [
                {"type": "text", "text": question},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        },
    ]
    payload = {
        "model": settings.vision_model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": 700,
    }
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{settings.openai_base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            body = response.json()
        text = _content_text(body["choices"][0]["message"]["content"])
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        logger.warning("Vision request failed: %s", exc)
        raise VisionError("The vision service could not analyse that screenshot. Please try again.") from exc

    if not text:
        raise VisionError("The vision model returned an empty answer. Please try again.")
    return text
