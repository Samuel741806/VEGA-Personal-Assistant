"""FastAPI entry point for the VEGA backend."""

from __future__ import annotations

import asyncio
import base64
import logging
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import memory, planner, system_control, vision
from .brain import brain, save_message
from .config import env, settings
from .db import connect, init_db, rows_to_dicts
from .language import detect_language

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("vega.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info(
        "VEGA backend ready (LLM: %s, search: %s, computer control: %s)",
        "on" if settings.llm_configured else "demo",
        settings.search_provider,
        "on" if settings.computer_control_enabled else "off",
    )
    yield


app = FastAPI(
    title="VEGA API",
    description="VEGA — a bilingual English–Tamil personal AI agent with voice, memory, planning, vision and safe app control.",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------- schemas

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    lang_hint: Literal["auto", "en", "ta"] | None = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due_at: str | None = None
    priority: Literal["low", "normal", "high"] = "normal"
    notes: str = Field(default="", max_length=2000)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    due_at: str | None = None
    priority: Literal["low", "normal", "high"] | None = None
    status: Literal["todo", "done"] | None = None


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    goal: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=80)
    reply_style: Literal["auto", "en", "ta"] | None = None


class FactCreate(BaseModel):
    text: str = Field(min_length=3, max_length=500)


class OpenAppIn(BaseModel):
    target: str = Field(min_length=1, max_length=60)


# --------------------------------------------------------------------- helpers

def _request_is_local(request: Request) -> bool:
    if settings.computer_control_allow_remote:
        return True
    host = request.client.host if request.client else ""
    return host in {"127.0.0.1", "::1", "localhost", "testclient"}


# --------------------------------------------------------------------- routes

@app.get("/")
async def root() -> dict[str, str]:
    return {"name": "VEGA", "docs": "/docs", "frontend": "http://localhost:3000"}


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/status")
async def status() -> dict:
    profile = memory.get_profile()
    facts = memory.list_facts()
    return {
        "name": "VEGA",
        "version": "0.2.0",
        "demo_mode": not settings.llm_configured,
        "llm": {
            "configured": settings.llm_configured,
            "provider": settings.llm_provider,
            "model": settings.openai_model if settings.llm_configured else None,
        },
        "search": {
            "provider": settings.search_provider,
            "keyless": settings.search_provider in {"bing", "duckduckgo"},
        },
        "voice": {
            "stt": "gemini" if settings.llm_provider == "gemini" else (
                "whisper" if settings.openai_api_key else "browser"
            ),
            "tts": "browser",
            "whisper_ready": bool(settings.llm_api_key),
            "transcribe_model": (
                settings.openai_model
                if settings.llm_provider == "gemini"
                else settings.transcribe_model
            ),
        },
        "vision": {
            "configured": bool(settings.llm_api_key),
            "model": settings.vision_model if settings.llm_api_key else None,
        },
        "computer_control": {
            "enabled": settings.computer_control_enabled,
            "local_only": not settings.computer_control_allow_remote,
            "targets": system_control.available_targets(),
        },
        "languages": ["en", "ta"],
        "memory": {
            "facts": len(facts),
            "has_name": bool(profile.get("name")),
            "has_goal": bool(profile.get("goal")),
        },
    }


@app.post("/api/chat")
async def chat(payload: ChatIn) -> dict:
    result = await brain.process(payload.message, payload.lang_hint)
    return {
        "reply": result.reply,
        "lang": result.lang,
        "intent": result.intent,
        "actions": result.actions,
        "sources": result.sources,
        "used_llm": result.used_llm,
        "demo": result.demo,
    }


@app.get("/api/history")
async def history(limit: int = 50) -> dict:
    limit = max(1, min(limit, 200))
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, role, content, lang, intent, created_at FROM messages ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return {"messages": list(reversed(rows_to_dicts(rows)))}


@app.delete("/api/history")
async def clear_history() -> dict[str, bool]:
    with connect() as conn:
        conn.execute("DELETE FROM messages")
    return {"cleared": True}


@app.get("/api/tasks")
async def get_tasks(status: Literal["open", "completed", "all"] = "open") -> dict:
    if status == "all":
        with connect() as conn:
            rows = conn.execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()
        tasks = rows_to_dicts(rows)
    else:
        tasks = planner.list_tasks(status="open" if status == "open" else "completed")
    return {"tasks": tasks}


@app.post("/api/tasks", status_code=201)
async def create_task(payload: TaskCreate) -> dict:
    task = planner.add_task(payload.title, due_at=payload.due_at, priority=payload.priority, notes=payload.notes)
    return {"task": task}


@app.patch("/api/tasks/{task_id}")
async def patch_task(task_id: int, payload: TaskUpdate) -> dict:
    if planner.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="Task not found")
    changes = payload.model_dump(exclude_unset=True)
    task = planner.update_task(
        task_id,
        title=changes.get("title"),
        due_at=changes.get("due_at"),
        priority=changes.get("priority"),
        status=changes.get("status"),
    )
    return {"task": task}


@app.delete("/api/tasks/{task_id}")
async def remove_task(task_id: int) -> dict[str, bool]:
    if not planner.delete_task(task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return {"deleted": True}


@app.get("/api/memory")
async def get_memory() -> dict:
    return memory.summary()


@app.put("/api/memory/profile")
async def update_profile(payload: ProfileUpdate) -> dict:
    updates = {key: value for key, value in payload.model_dump(exclude_unset=True).items() if value is not None}
    profile = memory.set_profile(**updates)
    return {"profile": profile}


@app.post("/api/memory/facts", status_code=201)
async def create_fact(payload: FactCreate) -> dict:
    fact = memory.add_fact(payload.text)
    if fact is None:
        raise HTTPException(status_code=400, detail="Fact is too short")
    return {"fact": fact}


@app.delete("/api/memory/facts/{fact_id}")
async def remove_fact(fact_id: int) -> dict[str, bool]:
    if not memory.delete_fact(fact_id):
        raise HTTPException(status_code=404, detail="Fact not found")
    return {"deleted": True}


@app.post("/api/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    lang: str | None = Form(default=None),
) -> dict:
    """Optional Whisper transcription for mixed Tamil/English recordings.

    The browser's SpeechRecognition API remains the keyless default. This
    endpoint enables true code-switched input when an OpenAI key is configured.
    """
    if not settings.llm_api_key:
        raise HTTPException(
            status_code=503,
            detail="Transcription needs GEMINI_API_KEY or OPENAI_API_KEY.",
        )

    data = await file.read()
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio file must be under 20 MB")
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio file")
    if file.content_type and not (
        file.content_type.startswith("audio/") or file.content_type.startswith("video/")
    ):
        raise HTTPException(status_code=415, detail="Please send an audio recording")

    if settings.llm_provider == "gemini":
        language_instruction = " Transcribe in the language spoken."
        if lang in {"en", "ta"}:
            language_name = "English" if lang == "en" else "Tamil"
            language_instruction = f" Transcribe in {language_name}."
        prompt = env("VEGA_TRANSCRIBE_PROMPT")
        instruction = (
            "Transcribe the attached audio exactly. "
            f"{language_instruction}"
            " Preserve mixed English/Tamil words and return only the transcript."
            + (f" {prompt}" if prompt else "")
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": instruction},
                        {
                            "inline_data": {
                                "mime_type": file.content_type or "audio/webm",
                                "data": base64.b64encode(data).decode("ascii"),
                            }
                        },
                    ]
                }
            ]
        }
        model = settings.openai_model
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent"
        )
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    url,
                    params={"key": settings.gemini_api_key},
                    json=payload,
                )
                response.raise_for_status()
                result = response.json()
            parts = result["candidates"][0]["content"]["parts"]
            text = "".join(str(part.get("text") or "") for part in parts).strip()
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            logger.warning("Gemini transcription failed: %s", exc)
            raise HTTPException(status_code=502, detail="Transcription service failed") from exc
        return {"text": text, "model": model}

    form_data: dict[str, str] = {"model": settings.transcribe_model}
    if lang in {"en", "ta"}:
        form_data["language"] = lang
    prompt = env("VEGA_TRANSCRIBE_PROMPT")
    if prompt:
        form_data["prompt"] = prompt
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{settings.openai_base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                data=form_data,
                files={"file": (file.filename or "audio.webm", data, file.content_type or "audio/webm")},
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        logger.warning("Whisper transcription failed: %s", exc)
        raise HTTPException(status_code=502, detail="Transcription service failed") from exc
    return {"text": (payload.get("text") or "").strip(), "model": settings.transcribe_model}


@app.post("/api/vision")
async def analyze_screen(
    file: UploadFile = File(...),
    question: str = Form(default="What's on my screen? Describe the main content."),
    lang: str = Form(default="auto"),
) -> dict:
    """Analyse a screenshot with a vision model and save the exchange."""
    if not settings.llm_api_key:
        raise HTTPException(
            status_code=503,
            detail="Screen vision needs GEMINI_API_KEY or OPENAI_API_KEY.",
        )
    if lang not in {"auto", "en", "ta"}:
        lang = "auto"

    mime = (file.content_type or "image/png").lower()
    if mime not in vision.ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Screenshot must be PNG, JPEG or WebP")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty screenshot")
    if len(data) > vision.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Screenshot must be under 8 MB")

    resolved_lang = detect_language(question) if lang == "auto" else lang
    try:
        reply = await vision.analyze_image(data, mime, question, resolved_lang)
    except vision.VisionUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except vision.VisionError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    save_message("user", f"[screen] {question.strip()[:500]}", resolved_lang)
    save_message("assistant", reply, resolved_lang, "vision")
    return {"reply": reply, "lang": resolved_lang, "intent": "vision", "sources": []}


@app.post("/api/system/open")
async def open_app(payload: OpenAppIn, request: Request) -> dict:
    """Open an allowlisted local app. Loopback-only by default."""
    if not _request_is_local(request):
        raise HTTPException(status_code=403, detail="Computer control is available only from this machine")
    if not settings.computer_control_enabled:
        raise HTTPException(
            status_code=403,
            detail="Computer control is disabled. Set VEGA_COMPUTER_CONTROL=1 in backend/.env to enable it.",
        )
    try:
        result = await asyncio.to_thread(system_control.launch, payload.target)
    except system_control.SystemControlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"opened": True, **result}
