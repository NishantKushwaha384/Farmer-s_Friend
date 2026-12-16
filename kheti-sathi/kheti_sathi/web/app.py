"""FastAPI application hosting the web chat API, frontend, WhatsApp webhook, and scheduler."""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google.genai.errors import APIError as GoogleAPIError
from litellm.exceptions import APIConnectionError, APIError

from kheti_sathi.chat_service import (
    WEB_SESSION_PREFIX,
    ChatRequest,
    ChatResponse,
    _should_compare_unknown_answer,
    run_deterministic_web_fallback,
    run_unknown_answer_comparison_async,
    run_web_agent_async,
)
from kheti_sathi.whatsapp.alerts import schedule_morning_alerts
from kheti_sathi.whatsapp.client import ConfigError
from kheti_sathi.whatsapp.routes import router as whatsapp_router


MORNING_SCHEDULER = None
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

app = FastAPI(title="Kheti Sathi")
app.include_router(whatsapp_router)


def _print_terminal(text: str) -> None:
    """Print chat messages to the terminal without failing on console encoding."""
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        encoding = sys.stdout.encoding or "utf-8"
        safe_text = text.encode(encoding, errors="replace").decode(
            encoding,
            errors="replace",
        )
        print(safe_text, flush=True)


@app.get("/api/health")
async def health() -> dict[str, str]:
    """Report backend and local Ollama reachability."""
    ollama_status = "unknown"
    try:
        ollama_base = os.getenv("OLLAMA_API_BASE", "http://localhost:11434").rstrip("/")
        async with httpx.AsyncClient(timeout=2.0) as client:
            response = await client.get(f"{ollama_base}/api/tags")
        ollama_status = "ok" if response.is_success else "unavailable"
    except (httpx.HTTPError, OSError):
        ollama_status = "unavailable"
    return {
        "status": "ok",
        "service": "kheti-sathi",
        "ollama": ollama_status,
    }


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """Send a web chat message through the root ADK agent and log to terminal."""
    text = request.text.strip()
    session_id = request.session_id or f"{WEB_SESSION_PREFIX}{uuid.uuid4().hex}"
    if not text:
        return ChatResponse(
            reply="Please enter a crop, weather, or market question.",
            session_id=session_id,
            tool_calls=[],
        )

    _print_terminal(f"[User | {session_id}] {text}")
    try:
        response = await run_web_agent_async(text, session_id)
    except (
        ValueError,
        RuntimeError,
        ConnectionError,
        OSError,
        APIConnectionError,
        APIError,
        GoogleAPIError,
    ):
        fallback = run_deterministic_web_fallback(text, session_id)
        if _should_compare_unknown_answer(text, fallback.reply, fallback.tool_calls):
            response = await run_unknown_answer_comparison_async(text, session_id)
        else:
            response = fallback

    tools = ", ".join(response.tool_calls) if response.tool_calls else "none"
    _print_terminal(
        f"[Kheti Sathi | {response.session_id} | tools: {tools}]\n"
        f"{response.reply}\n"
    )
    return response


if FRONTEND_DIR.exists():
    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> FileResponse:
        """Serve the legacy favicon path."""
        return FileResponse(FRONTEND_DIR / "favicon.ico")

    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


@app.on_event("startup")
async def start_morning_scheduler() -> None:
    """Start the morning WhatsApp alert schedule."""
    global MORNING_SCHEDULER
    try:
        MORNING_SCHEDULER = schedule_morning_alerts()
        MORNING_SCHEDULER.start()
    except (ConfigError, KeyError, ValueError):
        MORNING_SCHEDULER = None
