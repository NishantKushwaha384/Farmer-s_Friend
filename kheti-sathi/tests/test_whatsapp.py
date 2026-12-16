"""Tests for WhatsApp opt-in, sending, webhook handling, and web chat."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from kheti_sathi import chat_service
from kheti_sathi.web import app as web_app
from kheti_sathi.whatsapp import client as whatsapp_client
from kheti_sathi.whatsapp import optin_store
from kheti_sathi.whatsapp.routes import receive_webhook


PHONE = "+9779812345678"


@pytest.fixture
def optin_db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Use an isolated SQLite database for each test."""
    database = tmp_path / "whatsapp.sqlite3"
    monkeypatch.setattr(optin_store, "DB_PATH", database)
    return database


def test_opt_in_and_out(optin_db: Path) -> None:
    """A valid E.164 farmer can opt in and out."""
    assert optin_store.add_optin(PHONE, "Kathmandu", "tomato")["ok"]
    assert optin_store.is_optedin(PHONE)
    assert optin_store.remove_optin(PHONE)["ok"]
    assert not optin_store.is_optedin(PHONE)


def test_phone_validation(optin_db: Path) -> None:
    """Invalid phone numbers are rejected."""
    result = optin_store.add_optin("9812345678", "Kathmandu", "tomato")

    assert result["error"] == "Opt-in failed"


def test_blocked_send_to_unknown_number(
    monkeypatch: pytest.MonkeyPatch,
    optin_db: Path,
) -> None:
    """Sending is blocked before API configuration or network use."""
    monkeypatch.setattr(whatsapp_client, "is_optedin", lambda phone: False)

    result = whatsapp_client.send_text(PHONE, "Hello")

    assert result["error"] == "Blocked"


def test_api_error_is_readable(
    monkeypatch: pytest.MonkeyPatch,
    optin_db: Path,
) -> None:
    """A Meta API HTTP error becomes a readable dictionary."""
    monkeypatch.setattr(whatsapp_client, "is_optedin", lambda phone: True)
    monkeypatch.setattr(
        whatsapp_client,
        "load_config",
        lambda: type(
            "Config",
            (),
            {"token": "test", "phone_number_id": "123", "verify_token": "verify"},
        )(),
    )
    monkeypatch.setattr(
        whatsapp_client.httpx,
        "post",
        lambda *args, **kwargs: httpx.Response(
            401,
            json={"error": {"message": "invalid token"}},
        ),
    )

    result = whatsapp_client.send_text(PHONE, "Hello")

    assert result["error"] == "WhatsApp API error"
    assert "HTTP 401" in result["message"]


@pytest.mark.asyncio
async def test_posted_webhook_runs_agent_once(
    monkeypatch: pytest.MonkeyPatch,
    optin_db: Path,
) -> None:
    """A text payload runs the root agent once for an opted-in farmer."""
    optin_store.add_optin(PHONE, "Kathmandu", "tomato")
    monkeypatch.setattr(
        "kheti_sathi.whatsapp.routes.send_text",
        lambda phone, text: {"ok": True},
    )
    agent_call = Mock()

    async def fake_agent(phone: str, text: str) -> str:
        agent_call(phone, text)
        return "Please improve airflow."

    monkeypatch.setattr("kheti_sathi.whatsapp.routes.run_root_agent_async", fake_agent)
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": PHONE,
                                    "text": {"body": "My tomato leaves have spots"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }

    result = await receive_webhook(payload)

    assert result["status"] == "ok"
    agent_call.assert_called_once_with(PHONE, "My tomato leaves have spots")


def test_web_chat_endpoint(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The web API returns a reply, session ID, and prints the exchange to terminal."""
    async def fake_run(text: str, session_id: str | None):
        return chat_service.ChatResponse(
            reply="Remove affected tomato leaves.",
            session_id=session_id or "web-test",
            tool_calls=["lookup_crop_problem"],
        )

    monkeypatch.setattr(web_app, "run_web_agent_async", fake_run)
    client = TestClient(web_app.app)

    response = client.post(
        "/api/chat",
        json={"text": "Tomato leaves have brown spots"},
    )

    captured = capsys.readouterr().out
    assert response.status_code == 200
    assert response.json()["reply"] == "Remove affected tomato leaves."
    assert response.json()["tool_calls"] == ["lookup_crop_problem"]
    assert "Tomato leaves have brown spots" in captured
    assert "Remove affected tomato leaves." in captured


def test_market_question_compares_gemini_and_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Market questions return both model answers with the source record date."""
    async def fake_compare(question: str, market_data: dict):
        assert question == "What is the tomato price at Kalimati?"
        assert market_data["date"] == "2025-06-29"
        return {"gemini": "Gemini result", "ollama": "Ollama result"}

    monkeypatch.setattr(chat_service, "compare_market_answers", fake_compare)
    client = TestClient(web_app.app)

    response = client.post(
        "/api/chat",
        json={"text": "What is the tomato price at Kalimati?"},
    )

    assert response.status_code == 200
    assert "Gemini result" in response.json()["reply"]
    assert "Ollama result" in response.json()["reply"]
    assert "2025-06-29" in response.json()["reply"]
    assert response.json()["tool_calls"] == ["get_market_price"]


@pytest.mark.parametrize(
    ("model_answer", "warning"),
    [
        (
            "**Price:** 45.6 **kg**",
            "model attached a unit directly to a price amount",
        ),
        (
            "Price: NPR 999.0 per kg",
            "model returned an amount that does not match",
        ),
    ],
)
def test_market_comparison_hides_inaccurate_model_prices(
    model_answer: str,
    warning: str,
) -> None:
    """Model summaries with invalid units or prices are not shown to farmers."""
    price_data = chat_service.get_market_price("tomato")
    reply = chat_service._format_market_comparison(
        price_data,
        {
            "gemini": "Price NPR 45.6 per kg.",
            "ollama": model_answer,
        },
    )

    assert "Price NPR 45.6 per kg." in reply
    assert warning in reply
    assert model_answer not in reply


@pytest.mark.parametrize(
    ("question", "expected_crop"),
    [
        ("What is the price for tomatoes?", "tomato"),
        ("price of tamato", "tomato"),
        ("How much are potatoes today?", "potato"),
        ("What is the eggplant rate?", "brinjal"),
        ("What is the cauliflower market price?", "cauli"),
    ],
)
def test_market_crop_matching_handles_common_names(
    question: str,
    expected_crop: str,
) -> None:
    """Common plural and alternate crop names match available price rows."""
    assert chat_service._find_market_crop(question) == expected_crop


@pytest.mark.asyncio
async def test_misspelled_tamato_price_uses_local_tomato_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A common tomato typo still routes through the verified local price rows."""
    async def fake_compare(question: str, market_data: dict):
        assert question == "price of tamato"
        assert market_data["crop"] == "tomato"
        return {
            "gemini": "Unavailable: Gemini API returned HTTP 429.",
            "ollama": "Unavailable: could not connect to Ollama.",
        }

    monkeypatch.setattr(chat_service, "compare_market_answers", fake_compare)

    response = await chat_service.run_market_comparison_async(
        "price of tamato",
        "web-test",
    )

    assert "Latest available Kalimati record for tomato (2025-06-29)" in response.reply
    assert "NPR 45.6 per kg" in response.reply
    assert response.tool_calls == ["get_market_price"]


@pytest.mark.asyncio
async def test_other_market_question_uses_search_comparison_without_kalimati_prices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A named non-Kalimati market must not receive Kalimati prices as its answer."""
    async def fake_compare(question: str):
        assert question == "What is the latest tomato market price in Pokhara?"
        return {
            "gemini": {"answer": "Pokhara prices need a local source.", "sources": []},
            "ollama": "No verified Pokhara price is available.",
        }

    monkeypatch.setattr(chat_service, "compare_unknown_answers", fake_compare)

    response = await chat_service.run_market_comparison_async(
        "What is the latest tomato market price in Pokhara?",
        "web-test",
    )

    assert "Latest available Kalimati record" not in response.reply
    assert "could not verify which answer is newest" in response.reply
    assert "Pokhara prices need a local source." in response.reply
    assert "No verified Pokhara price is available." in response.reply
    assert response.tool_calls == ["compare_unknown_answers"]


def test_deterministic_weather_fallback_accepts_all_supported_districts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The offline weather path recognizes Sarlahi instead of a short district list."""
    monkeypatch.setenv("USE_MOCKS", "true")

    response = chat_service.run_deterministic_web_fallback(
        "Weather in sarlahi.",
        "web-test",
    )

    assert "Forecast for Sarlahi" in response.reply
    assert "mock" in response.reply
    assert response.tool_calls == ["get_weather"]


def test_deterministic_market_fallback_does_not_mislabel_another_market() -> None:
    """Offline replies explain the Kalimati-only limitation for another market."""
    response = chat_service.run_deterministic_web_fallback(
        "What is the tomato price at Pokhara market?",
        "web-test",
    )

    assert "only covers Kalimati Market" in response.reply
    assert "no records for Pokhara" in response.reply
    assert "NPR" not in response.reply
    assert response.tool_calls == []


@pytest.mark.asyncio
async def test_web_agent_compares_models_when_no_local_data_tool_is_used(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unanswered non-local questions are sent to both model providers."""
    class FakeSessionService:
        def get_session_sync(self, **_kwargs):
            return SimpleNamespace(id="web-test")

    class FakeRunner:
        def run_async(self, **_kwargs):
            async def events():
                yield SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[
                            SimpleNamespace(
                                text="I do not have a supported answer.",
                                function_call=None,
                            )
                        ]
                    )
                )

            return events()

    async def fake_compare(question: str):
        assert question == "What is the latest crop disease guidance?"
        return {
            "gemini": {
                "answer": "Recent guidance from Gemini.",
                "sources": [
                    {"title": "Agriculture office", "url": "https://example.com"}
                ],
            },
            "ollama": "Ollama comparison.",
        }

    monkeypatch.setattr(chat_service, "SESSION_SERVICE", FakeSessionService())
    monkeypatch.setattr(chat_service, "RUNNER", FakeRunner())
    monkeypatch.setattr(chat_service, "compare_unknown_answers", fake_compare)

    response = await chat_service.run_web_agent_async(
        "What is the latest crop disease guidance?",
        "web-test",
    )

    assert "Selected as the freshest source-backed answer" in response.reply
    assert "Recent guidance from Gemini." in response.reply
    assert "Ollama comparison." in response.reply
    assert "https://example.com" in response.reply
    assert response.tool_calls == ["compare_unknown_answers", "google_search"]


@pytest.mark.asyncio
async def test_web_agent_keeps_answers_from_local_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A successful local-data tool answer does not trigger model fallback."""
    class FakeSessionService:
        def get_session_sync(self, **_kwargs):
            return SimpleNamespace(id="web-test")

    class FakeRunner:
        def run_async(self, **_kwargs):
            async def events():
                yield SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[
                            SimpleNamespace(
                                text="Forecast for Kathmandu: low rain probability.",
                                function_call=None,
                            ),
                            SimpleNamespace(
                                text=None,
                                function_call=SimpleNamespace(name="get_weather"),
                            ),
                        ]
                    )
                )

            return events()

    async def fail_compare(_question: str):
        raise AssertionError("A local data answer must not trigger comparison.")

    monkeypatch.setattr(chat_service, "SESSION_SERVICE", FakeSessionService())
    monkeypatch.setattr(chat_service, "RUNNER", FakeRunner())
    monkeypatch.setattr(chat_service, "compare_unknown_answers", fail_compare)

    response = await chat_service.run_web_agent_async(
        "What is the weather in Kathmandu?",
        "web-test",
    )

    assert response.reply == "Forecast for Kathmandu: low rain probability."
    assert response.tool_calls == ["get_weather"]


@pytest.mark.asyncio
async def test_arbitrary_unknown_question_shows_both_provider_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A general question outside local data is answered by both providers."""
    class FakeSessionService:
        def get_session_sync(self, **_kwargs):
            return SimpleNamespace(id="web-test")

    class FakeRunner:
        def run_async(self, **_kwargs):
            async def events():
                yield SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[
                            SimpleNamespace(
                                text="I do not have a verified local answer.",
                                function_call=None,
                            )
                        ]
                    )
                )

            return events()

    async def fake_compare(question: str):
        assert question == "How do satellites help agriculture?"
        return {
            "gemini": {"answer": "Gemini satellite answer.", "sources": []},
            "ollama": "Ollama satellite answer.",
        }

    monkeypatch.setattr(chat_service, "SESSION_SERVICE", FakeSessionService())
    monkeypatch.setattr(chat_service, "RUNNER", FakeRunner())
    monkeypatch.setattr(chat_service, "compare_unknown_answers", fake_compare)

    response = await chat_service.run_web_agent_async(
        "How do satellites help agriculture?",
        "web-test",
    )

    assert "Gemini satellite answer." in response.reply
    assert "Ollama satellite answer." in response.reply
    assert "could not verify which answer is newest" in response.reply


def test_unknown_comparison_does_not_claim_freshness_without_search_sources() -> None:
    """Uncited model answers are compared without selecting one as newest."""
    reply = chat_service._format_unknown_comparison(
        {
            "gemini": {"answer": "Gemini answer.", "sources": []},
            "ollama": "Ollama answer.",
        }
    )

    assert "could not verify which answer is newest" in reply
    assert "Selected as the freshest" not in reply


def test_unrecognized_district_falls_through_to_model_comparison() -> None:
    """A district unsupported by local weather records is treated as a data gap."""
    assert chat_service._should_compare_unknown_answer(
        "Weather in Sarlahi",
        "Sarlahi is not recognized in our weather database.",
        ["get_weather"],
    )


@pytest.mark.asyncio
async def test_unavailable_market_crop_uses_unknown_data_comparison(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Market questions outside the local crop catalog use live-search fallback."""
    async def fake_compare(question: str):
        assert question == "What is the market price of dragon fruit?"
        return {
            "gemini": {"answer": "Search answer.", "sources": []},
            "ollama": "Local model answer.",
        }

    monkeypatch.setattr(chat_service, "compare_unknown_answers", fake_compare)

    response = await chat_service.run_market_comparison_async(
        "What is the market price of dragon fruit?",
        "web-test",
    )

    assert "Search answer." in response.reply
    assert "Local model answer." in response.reply
    assert "could not verify which answer is newest" in response.reply


@pytest.mark.asyncio
async def test_crop_timing_question_uses_gemini_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Questions about planting seasons bypass weather-only local data."""
    async def fake_compare(question: str):
        assert question == "Is it rice time to plant rice?"
        return {
            "gemini": {
                "answer": "Search-backed rice planting guidance.",
                "sources": [
                    {"title": "Agriculture office", "url": "https://example.com"}
                ],
            },
            "ollama": "Ollama planting guidance.",
        }

    monkeypatch.setattr(chat_service, "compare_unknown_answers", fake_compare)

    response = await chat_service.run_web_agent_async(
        "Is it rice time to plant rice?",
        "web-test",
    )

    assert "Search-backed rice planting guidance." in response.reply
    assert response.tool_calls == ["compare_unknown_answers", "google_search"]


@pytest.mark.asyncio
async def test_crop_timing_question_uses_ollama_with_warning_when_gemini_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Gemini outage leaves the Ollama answer visible with a freshness warning."""
    async def fake_compare(_question: str):
        return {
            "gemini": {
                "answer": "Unavailable: Gemini API returned HTTP 429.",
                "sources": [],
            },
            "ollama": "Plant rice from March to April.",
        }

    monkeypatch.setattr(chat_service, "compare_unknown_answers", fake_compare)

    response = await chat_service.run_web_agent_async(
        "Is it rice time to plant rice in Dhanusha?",
        "web-test",
    )

    assert "HTTP 429" not in response.reply
    assert "could not verify which answer is newest" in response.reply
    assert "Plant rice from March to April." in response.reply
    assert "Ollama answer (not live-search grounded)" in response.reply
    assert response.tool_calls == ["compare_unknown_answers"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("ollama_answer", "expected_answer", "unexpected_answer"),
    [
        (
            "I can't verify today's rice price without a local market source.",
            "I can't verify today's rice price without a local market source.",
            "Ollama could not verify a current market price.",
        ),
        (
            'As of [insert date], rice may cost $0.50 to $2.00 per kilogram.',
            "Ollama could not verify a current market price.",
            "$0.50",
        ),
    ],
)
async def test_rice_price_uses_ollama_when_gemini_fails_without_fake_prices(
    monkeypatch: pytest.MonkeyPatch,
    ollama_answer: str,
    expected_answer: str,
    unexpected_answer: str,
) -> None:
    """Use Ollama after Gemini fails, but never show its invented price figures."""
    async def fake_compare(_question: str):
        return {
            "gemini": {
                "answer": "Unavailable: Gemini API returned HTTP 429.",
                "sources": [],
            },
            "ollama": ollama_answer,
        }

    monkeypatch.setattr(chat_service, "compare_unknown_answers", fake_compare)

    response = await chat_service.run_market_comparison_async(
        "ho gimme price of rice",
        "web-test",
    )

    assert expected_answer in response.reply
    assert unexpected_answer not in response.reply
    assert "could not verify which answer is newest" in response.reply
    assert "HTTP 429" not in response.reply


def test_web_frontend_is_served() -> None:
    """The FastAPI app serves the browser UI."""
    client = TestClient(web_app.app)
    response = client.get("/")
    script_response = client.get("/app.js")
    favicon_response = client.get("/favicon.svg")
    legacy_favicon_response = client.get("/favicon.ico")

    assert response.status_code == 200
    assert "FF (Farmer's Friend)" in response.text
    assert 'href="/favicon.svg?v=2"' in response.text
    assert script_response.status_code == 200
    assert 'window.location.replace("http://127.0.0.1:8002/")' in script_response.text
    assert favicon_response.status_code == 200
    assert "<svg" in favicon_response.text
    assert legacy_favicon_response.status_code == 200
    assert legacy_favicon_response.content == (
        web_app.FRONTEND_DIR / "favicon.ico"
    ).read_bytes()
