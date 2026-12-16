"""Tests for the weather tool."""

from pathlib import Path

import httpx
import pytest

from kheti_sathi.tools import weather


def test_mock_weather(monkeypatch: pytest.MonkeyPatch) -> None:
    """A successful mocked call returns a fixed forecast without network access."""
    monkeypatch.setenv("USE_MOCKS", "true")

    result = weather.get_weather("Kathmandu")

    assert result["source"] == "mock"
    assert result["max_rain_probability_pct"] == 45.0
    assert result["avg_temp_c"] == 18.5
    assert "fetched_at" in result


def test_network_failure_returns_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A network failure returns the cached result with an outdated warning."""
    monkeypatch.setenv("USE_MOCKS", "false")
    monkeypatch.setattr(weather, "CACHE_PATH", tmp_path / "weather_cache.json")
    weather.CACHE_PATH.write_text(
        (
            '{"max_rain_probability_pct": 30.0, "avg_temp_c": 20.0, '
            '"fetched_at": "2026-12-04T06:30:00+00:00", "source": "live"}'
        ),
        encoding="utf-8",
    )

    def fail_request(*args: object, **kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("network unavailable")

    monkeypatch.setattr(weather.httpx, "get", fail_request)

    result = weather.get_weather("Lalitpur")

    assert result["source"] == "cache"
    assert result["warning"] == "Forecast may be outdated"
    assert result["fetched_at"] == "2026-12-04T06:30:00+00:00"


def test_network_failure_without_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A network failure without a cache returns a readable error."""
    monkeypatch.setenv("USE_MOCKS", "false")
    monkeypatch.setattr(weather, "CACHE_PATH", tmp_path / "missing_cache.json")

    def fail_request(*args: object, **kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("network unavailable")

    monkeypatch.setattr(weather.httpx, "get", fail_request)

    result = weather.get_weather("Kaski")

    assert result["error"] == "Weather unavailable"
    assert "no cached forecast" in result["message"]


def test_unknown_district(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unknown district returns a readable error."""
    monkeypatch.setenv("USE_MOCKS", "false")

    result = weather.get_weather("Not A Nepal District")

    assert result["error"] == "Unknown district"
