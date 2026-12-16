"""Tests for sending identical market context to both language models."""

import json

import httpx
import pytest

from kheti_sathi.tools import model_comparison


@pytest.mark.asyncio
async def test_gemini_reports_missing_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gemini configuration failures are explicit and make no network call."""
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    answer = await model_comparison._ask_gemini("test prompt")

    assert answer == "Unavailable: GOOGLE_API_KEY is not configured."


@pytest.mark.asyncio
async def test_compare_market_answers_calls_both_models_with_same_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gemini and Ollama receive the same question and source data."""
    prompts: list[str] = []

    async def fake_gemini(prompt: str) -> str:
        prompts.append(prompt)
        return "Gemini result"

    async def fake_ollama(prompt: str) -> str:
        prompts.append(prompt)
        return "Ollama result"

    monkeypatch.setattr(model_comparison, "_ask_gemini", fake_gemini)
    monkeypatch.setattr(model_comparison, "_ask_ollama", fake_ollama)
    market_data = {
        "crop": "tomato",
        "date": "2025-06-29",
        "prices": [{"price": 32, "unit": "kg"}],
    }

    results = await model_comparison.compare_market_answers(
        "What is the tomato price?",
        market_data,
    )

    assert results == {"gemini": "Gemini result", "ollama": "Ollama result"}
    assert len(prompts) == 2
    assert prompts[0] == prompts[1]
    assert "What is the tomato price?" in prompts[0]
    assert "2025-06-29" in prompts[0]
    assert "Format prices as 'NPR <amount> per <unit>'" in prompts[0]


@pytest.mark.asyncio
async def test_gemini_search_returns_grounding_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unknown-data research enables Google Search and deduplicates citations."""
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    original_client = httpx.AsyncClient

    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["tools"] == [{"google_search": {}}]
        assert request.headers["x-goog-api-key"] == "test-key"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"parts": [{"text": "Search-backed answer."}]},
                        "groundingMetadata": {
                            "groundingChunks": [
                                {
                                    "web": {
                                        "title": "Official source",
                                        "uri": "https://example.com",
                                    }
                                },
                                {"web": {"title": "Duplicate", "uri": "https://example.com"}},
                            ]
                        },
                    }
                ]
            },
            request=request,
        )

    monkeypatch.setattr(
        model_comparison.httpx,
        "AsyncClient",
        lambda **kwargs: original_client(
            transport=httpx.MockTransport(handler),
            **kwargs,
        ),
    )

    answer, sources = await model_comparison._request_gemini(
        "Current question",
        google_search=True,
    )

    assert answer == "Search-backed answer."
    assert sources == [{"title": "Official source", "url": "https://example.com"}]


@pytest.mark.asyncio
async def test_unknown_answer_comparison_queries_both_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A local-data gap sends the question to both independent model paths."""
    prompts: list[str] = []

    async def fake_gemini(prompt: str) -> dict[str, object]:
        prompts.append(prompt)
        return {"answer": "Gemini", "sources": []}

    async def fake_ollama(prompt: str) -> str:
        prompts.append(prompt)
        return "Ollama"

    monkeypatch.setattr(model_comparison, "_ask_gemini_with_search", fake_gemini)
    monkeypatch.setattr(model_comparison, "_ask_ollama", fake_ollama)

    results = await model_comparison.compare_unknown_answers(
        "What is the latest crop disease guidance?"
    )

    assert results == {
        "gemini": {"answer": "Gemini", "sources": []},
        "ollama": "Ollama",
    }
    assert len(prompts) == 2
    assert prompts[0] == prompts[1]
    assert "latest crop disease guidance" in prompts[0]
