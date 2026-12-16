"""Weather lookup with Open-Meteo, mock mode, and cache fallback."""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DISTRICTS_PATH = PROJECT_ROOT / "data" / "districts.csv"
CACHE_PATH = PROJECT_ROOT / "data" / "weather_cache.json"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


def _is_mock_mode() -> bool:
    """Return whether weather mocks are enabled."""
    return os.getenv("USE_MOCKS", "true").strip().lower() in {"1", "true", "yes", "on"}


def _load_district_coordinates(district: str) -> tuple[float, float] | None:
    """Load approximate coordinates for a district."""
    try:
        with DISTRICTS_PATH.open("r", encoding="utf-8") as districts_file:
            data_lines = (line for line in districts_file if not line.startswith("#"))
            reader = csv.DictReader(data_lines)
            for row in reader:
                if row["district"].strip().lower() == district.strip().lower():
                    return float(row["latitude"]), float(row["longitude"])
    except (OSError, csv.Error, KeyError, TypeError, ValueError):
        return None


def find_district(text: str) -> str | None:
    """Return a supported Nepal district name mentioned in text."""
    lowered = text.casefold()
    try:
        with DISTRICTS_PATH.open("r", encoding="utf-8") as districts_file:
            data_lines = (line for line in districts_file if not line.startswith("#"))
            reader = csv.DictReader(data_lines)
            districts = [
                row["district"].strip()
                for row in reader
                if row.get("district")
            ]
    except (OSError, csv.Error, KeyError, TypeError):
        return None

    for district in sorted(districts, key=len, reverse=True):
        if district.casefold() in lowered:
            return district
    return None


def _utc_timestamp() -> str:
    """Return a UTC timestamp in ISO format."""
    return datetime.now(timezone.utc).isoformat()


def _write_cache(result: dict[str, Any]) -> None:
    """Write a successful live forecast to the cache."""
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = CACHE_PATH.with_suffix(".json.tmp")
        temporary_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        temporary_path.replace(CACHE_PATH)
    except OSError:
        return


def _read_cache() -> dict[str, Any] | None:
    """Read and validate the cached forecast."""
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        required = {"max_rain_probability_pct", "avg_temp_c", "fetched_at", "source"}
        if not required.issubset(data):
            return None
        return data
    except (OSError, json.JSONDecodeError):
        return None


def get_weather(district: str) -> dict:
    """Get a 24-hour weather forecast for a Nepal district.

    Live Open-Meteo data is preferred; failures fall back to a local cache.
    """
    coordinates = _load_district_coordinates(district)
    if coordinates is None:
        return {
            "error": "Unknown district",
            "message": f"No coordinates found for district: {district}",
        }

    if _is_mock_mode():
        return {
            "max_rain_probability_pct": 45.0,
            "avg_temp_c": 18.5,
            "fetched_at": _utc_timestamp(),
            "source": "mock",
        }

    latitude, longitude = coordinates
    try:
        response = httpx.get(
            FORECAST_URL,
            params={
                "latitude": latitude,
                "longitude": longitude,
                "hourly": "precipitation_probability,temperature_2m",
                "forecast_days": 1,
                "timezone": "auto",
            },
            timeout=10.0,
        )
        response.raise_for_status()
        payload = response.json()
        hourly = payload.get("hourly", {})
        rain_values = hourly.get("precipitation_probability", [])[:24]
        temperature_values = hourly.get("temperature_2m", [])[:24]
        if not rain_values or not temperature_values:
            raise ValueError("Open-Meteo returned incomplete hourly data")

        result = {
            "max_rain_probability_pct": round(max(float(value) for value in rain_values), 1),
            "avg_temp_c": round(
                sum(float(value) for value in temperature_values) / len(temperature_values),
                1,
            ),
            "fetched_at": _utc_timestamp(),
            "source": "live",
        }
        _write_cache(result)
        return result
    except (httpx.HTTPError, httpx.RequestError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        cached = _read_cache()
        if cached is not None:
            return {
                "max_rain_probability_pct": cached["max_rain_probability_pct"],
                "avg_temp_c": cached["avg_temp_c"],
                "fetched_at": cached["fetched_at"],
                "source": "cache",
                "warning": "Forecast may be outdated",
            }
        return {
            "error": "Weather unavailable",
            "message": "The weather service failed and no cached forecast is available.",
        }
