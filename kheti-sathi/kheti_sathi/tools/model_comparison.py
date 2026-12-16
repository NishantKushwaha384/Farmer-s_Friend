"""Compare Gemini and Ollama answers against market or live-search sources."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import httpx


def _market_prompt(question: str, market_data: dict[str, Any]) -> str:
    """Build the same source-grounded prompt for both models."""
    return (
        "Answer the farmer in the language of their question. Use only the "
        "Kalimati data below for prices. List the exact variants, amounts, units, "
        "and observation date. Format prices as 'NPR <amount> per <unit>' and "
        "minimum/maximum values as NPR amounts; never append the unit directly "
        "to a price amount (for example, do not write '45.6 kg'). "
        "The data is a historical snapshot, not a live feed. "
        "Do not invent prices, dates, locations, or claim that your model knowledge "
        "is newer than the source.\n\n"
        f"Farmer question:\n{question}\n\n"
        f"Verified source data:\n{json.dumps(market_data, ensure_ascii=False)}"
    )


def _knowledge_gap_prompt(question: str) -> str:
    """Ask the models to answer a question missing from local data."""
    return (
        "Answer the farmer in the language of their question. Kheti Sathi's local "
        "data did not contain a verified answer. Use current authoritative sources "
        "when available, and state dates and sources accurately. Never invent "
        "citations, publication dates, or claim an answer is the newest without "
        "evidence. If current information cannot be verified, say so. For current "
        "market-price questions, do not guess a numeric price or provide example "
        "prices, placeholder dates, or hypothetical ranges; state that today's "
        "price cannot be verified and suggest checking a local market.\n\n"
        f"Farmer question:\n{question}"
    )


async def _request_gemini(
    prompt: str,
    *,
    google_search: bool = False,
) -> tuple[str, list[dict[str, str]]]:
    """Request Gemini text and any Google Search grounding sources."""
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        return "Unavailable: GOOGLE_API_KEY is not configured.", []

    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    if model.startswith("models/"):
        model = model.removeprefix("models/")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )
    request_body: dict[str, Any] = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 512, "temperature": 0.2},
    }
    if google_search:
        request_body["tools"] = [{"google_search": {}}]

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.post(
                url,
                headers={"x-goog-api-key": api_key},
                json=request_body,
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.TimeoutException:
        return "Unavailable: request timed out.", []
    except httpx.HTTPStatusError as error:
        return (
            f"Unavailable: Gemini API returned HTTP {error.response.status_code}.",
            [],
        )
    except httpx.RequestError:
        return "Unavailable: could not connect to Gemini API.", []
    except ValueError:
        return "Unavailable: Gemini API returned invalid JSON.", []

    if not isinstance(payload, dict) or not isinstance(payload.get("candidates"), list):
        return "Unavailable: Gemini API returned no answer text.", []
    try:
        candidate = payload["candidates"][0]
        parts = candidate["content"]["parts"]
    except (IndexError, KeyError, TypeError):
        return "Unavailable: Gemini API returned no answer text.", []
    if not isinstance(candidate, dict) or not isinstance(parts, list):
        return "Unavailable: Gemini API returned no answer text.", []

    answer = "\n".join(
        part["text"]
        for part in parts
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    )
    if not answer:
        return "Unavailable: Gemini API returned no answer text.", []

    sources: list[dict[str, str]] = []
    metadata = candidate.get("groundingMetadata")
    chunks = metadata.get("groundingChunks") if isinstance(metadata, dict) else None
    seen_urls: set[str] = set()
    if isinstance(chunks, list):
        for chunk in chunks:
            web = chunk.get("web") if isinstance(chunk, dict) else None
            if not isinstance(web, dict):
                continue
            uri = web.get("uri")
            if not isinstance(uri, str) or not uri.startswith(("https://", "http://")):
                continue
            if uri in seen_urls:
                continue
            seen_urls.add(uri)
            title = web.get("title")
            sources.append(
                {"title": title if isinstance(title, str) and title else uri, "url": uri}
            )

    return answer, sources


async def _ask_gemini(prompt: str) -> str:
    """Request a source-grounded answer from Gemini."""
    answer, _ = await _request_gemini(prompt)
    return answer


async def _ask_gemini_with_search(prompt: str) -> dict[str, Any]:
    """Request a live-search-grounded answer from Gemini."""
    answer, sources = await _request_gemini(prompt, google_search=True)
    return {"answer": answer, "sources": sources}


async def _ask_ollama(prompt: str) -> str:
    """Request a source-grounded answer from the configured local Ollama model."""
    api_base = os.getenv("OLLAMA_API_BASE", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(
                f"{api_base}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Answer from the supplied context. Do not invent "
                                "sources or dates. You have no live web access; "
                                "do not claim otherwise. Never use placeholder dates "
                                "or hypothetical prices. For current market prices "
                                "without a verified source in the prompt, say you "
                                "cannot verify today's price instead of guessing."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "options": {"num_predict": 256, "temperature": 0.2},
                },
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.TimeoutException:
        return "Unavailable: request timed out."
    except httpx.HTTPStatusError as error:
        return f"Unavailable: Ollama returned HTTP {error.response.status_code}."
    except httpx.RequestError:
        return "Unavailable: could not connect to Ollama."
    except ValueError:
        return "Unavailable: Ollama returned invalid JSON."

    if not isinstance(payload, dict):
        return "Unavailable: Ollama returned no answer text."
    try:
        message = payload["message"]
        content = message["content"]
    except (KeyError, TypeError):
        return "Unavailable: Ollama returned no answer text."
    if not isinstance(content, str):
        return "Unavailable: Ollama returned no answer text."
    answer = content.strip()
    return answer or "Unavailable: Ollama returned no answer text."


async def compare_market_answers(
    question: str,
    market_data: dict[str, Any],
) -> dict[str, str]:
    """Send the same market question and source rows to both models concurrently."""
    prompt = _market_prompt(question, market_data)
    gemini_answer, ollama_answer = await asyncio.gather(
        _ask_gemini(prompt),
        _ask_ollama(prompt),
    )
    return {"gemini": gemini_answer, "ollama": ollama_answer}


async def compare_unknown_answers(question: str) -> dict[str, Any]:
    """Compare Ollama with Gemini grounded in current Google Search results."""
    prompt = _knowledge_gap_prompt(question)
    gemini_answer, ollama_answer = await asyncio.gather(
        _ask_gemini_with_search(prompt),
        _ask_ollama(prompt),
    )
    return {"gemini": gemini_answer, "ollama": ollama_answer}
