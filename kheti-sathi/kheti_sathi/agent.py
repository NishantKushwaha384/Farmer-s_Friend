"""Root Kheti Sathi agent, specialist sub-agents, and Gemini reference agent."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.models.llm_response import LlmResponse
import mcp.types as mcp_types

if not hasattr(mcp_types, "CacheableResult"):
    mcp_types.CacheableResult = mcp_types.CallToolResult

from google.adk.models.lite_llm import LiteLlm
from google.adk.tools.mcp_tool.mcp_session_manager import (
    StdioConnectionParams,
    StdioServerParameters,
)
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from google.genai.types import Content, Part

from .tools.safety import check_reply
from .tools.weather import get_weather


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

MCP_SERVER_PATH = PROJECT_ROOT / "kheti_sathi" / "mcp_server" / "kheti_data.py"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


def _model() -> str | LiteLlm:
    """Select the configured Gemini or Ollama model."""
    mode = os.getenv("MODEL_MODE", "gemini").strip().lower()
    if mode == "ollama":
        model_name = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
        api_base = os.getenv("OLLAMA_API_BASE", "http://localhost:11434")
        os.environ["OLLAMA_API_BASE"] = api_base
        return LiteLlm(model=f"ollama_chat/{model_name}")
    return os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)


def apply_safety_gate(
    _context: Any,
    llm_response: LlmResponse,
) -> LlmResponse | None:
    """Run every model text response through the reply safety gate."""
    content = getattr(llm_response, "content", None)
    if content is None:
        return None

    text_parts = [
        part.text
        for part in getattr(content, "parts", [])
        if getattr(part, "text", None)
    ]
    if not text_parts:
        return None

    original = "".join(text_parts)
    checked = check_reply(original)
    if checked["reply"] == original:
        return None

    llm_response.content = Content(
        role="model",
        parts=[Part(text=checked["reply"])],
    )
    return llm_response


MCP_CONNECTION = StdioConnectionParams(
    server_params=StdioServerParameters(
        command=sys.executable,
        args=[str(MCP_SERVER_PATH)],
        cwd=str(PROJECT_ROOT),
    ),
    timeout=10.0,
)

DATA_TOOLSET = McpToolset(
    connection_params=MCP_CONNECTION,
    tool_filter=["lookup_crop_problem", "get_market_price"],
)

diagnosis_agent = Agent(
    name="diagnosis",
    model=_model(),
    description="Diagnoses crop symptoms using CSV data.",
    instruction=(
        "Use lookup_crop_problem for crop diagnosis. Report the database result "
        "clearly, and end chemical or treatment replies with: "
        "'Consult agriculture office for chemical options.' "
        "If nothing matches, prefix the reply with [LOCAL_DATA_NOT_FOUND] and "
        "recommend the local agriculture office."
    ),
    tools=[DATA_TOOLSET],
    after_model_callback=apply_safety_gate,
)

market_agent = Agent(
    name="market",
    model=_model(),
    description="Provides the latest available Kalimati snapshot prices.",
    instruction=(
        "Use get_market_price. Report every returned variant with its exact price, "
        "unit, and observation date. Identify the source as a historical snapshot, "
        "not a live feed. Never estimate or invent a price."
    ),
    tools=[DATA_TOOLSET],
    after_model_callback=apply_safety_gate,
)

weather_agent = Agent(
    name="weather",
    model=_model(),
    description="Checks weather for spray or harvest decisions.",
    instruction=(
        "Before any weather answer, ask for the farmer's district if it is missing. "
        "Call get_weather only after a district is known. Give a practical spray or "
        "harvest recommendation, and state the forecast source and fetched_at time. "
        "If source is cache, include: 'Forecast may be outdated'."
    ),
    tools=[get_weather],
    after_model_callback=apply_safety_gate,
)

root_agent = Agent(
    name="kheti_sathi",
    model=_model(),
    description="Routes Nepali and English farming questions to specialist agents.",
    instruction=(
        "Reply in the farmer's language. Route crop symptoms to diagnosis, market "
        "and price questions to market, and weather or spraying or harvesting "
        "questions to weather. For prices, report the dated Kalimati snapshot as "
        "historical, not live. Ask for a district before any weather answer."
    ),
    sub_agents=[diagnosis_agent, market_agent, weather_agent],
    after_model_callback=apply_safety_gate,
)

reference_gemini_agent = Agent(
    name="kheti_sathi_gemini",
    model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
    description="Gemini-only reference farming assistant.",
    instruction=(
        "Help Nepali farmers with tomato and potato diagnosis, market questions, "
        "and weather decisions. Never invent weather values or prices."
    ),
    tools=[get_weather],
    after_model_callback=apply_safety_gate,
)
