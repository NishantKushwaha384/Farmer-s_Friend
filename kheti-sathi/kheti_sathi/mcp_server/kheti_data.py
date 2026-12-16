"""FastMCP data server for crop guidance and market prices."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CROP_GUIDE_PATH = PROJECT_ROOT / "data" / "crop_guide.csv"
PRICES_PATH = PROJECT_ROOT / "data" / "prices.csv"

CROP_GUIDE_ALIASES = {
    "aubergine": "brinjal",
    "bhindi": "okra",
    "cauli": "cauliflower",
    "chili": "chilli",
    "chillies": "chilli",
    "corn": "maize",
    "eggplant": "brinjal",
    "paddy": "rice",
    "pea": "peas",
    "potatoes": "potato",
    "tomatoes": "tomato",
}

mcp = FastMCP("kheti-data")


def _read_csv(path: Path) -> list[dict[str, str]]:
    """Read a CSV file while skipping comment lines."""
    try:
        with path.open("r", encoding="utf-8") as csv_file:
            data_lines = (line for line in csv_file if not line.startswith("#"))
            return list(csv.DictReader(data_lines))
    except (OSError, csv.Error, KeyError):
        return []


@mcp.tool()
def lookup_crop_problem(crop: str, symptom: str) -> list[dict]:
    """Look up crop guidance rows matching words from a symptom description."""
    if not symptom or not symptom.strip():
        return []

    raw_crop = crop.strip().lower().replace(" ", "_")
    normalized_crop = CROP_GUIDE_ALIASES.get(raw_crop, raw_crop)
    symptom_words = {
        word.lower()
        for word in symptom.replace(",", " ").replace("/", " ").split()
        if len(word) >= 3
    }
    matches: list[dict[str, Any]] = []

    for row in _read_csv(CROP_GUIDE_PATH):
        if row.get("crop", "").strip().lower() != normalized_crop:
            continue
        symptoms = row.get("symptoms", "").lower()
        if any(word in symptoms for word in symptom_words):
            matches.append(dict(row))
    return matches


@mcp.tool()
def get_market_price(crop: str) -> dict:
    """Return the latest available Kalimati snapshot rows for a crop."""
    normalized_crop = crop.strip().lower().replace(" ", "_")
    if not normalized_crop:
        return {
            "error": "Unknown crop",
            "message": "Crop name is required.",
        }

    matching_rows: list[dict[str, str]] = []
    for row in _read_csv(PRICES_PATH):
        if row.get("crop", "").strip().lower().replace(" ", "_") == normalized_crop:
            matching_rows.append(row)

    if not matching_rows:
        return {
            "error": "Unknown crop",
            "message": f"No market price found for crop: {crop}",
        }

    newest_date = max(row.get("date", "") for row in matching_rows)
    newest_rows = [
        row for row in matching_rows if row.get("date", "") == newest_date
    ]
    return {
        "crop": normalized_crop,
        "market": newest_rows[0]["market"],
        "date": newest_date,
        "prices": [
            {
                "variant": row["variant"],
                "origin": row["origin"],
                "price": float(row["price"]),
                "unit": row["unit"],
                "minimum": float(row["minimum"]),
                "maximum": float(row["maximum"]),
            }
            for row in newest_rows
        ],
        "source": newest_rows[0]["source"],
        "source_url": newest_rows[0]["source_url"],
        "dataset_updated": newest_rows[0]["dataset_updated"],
    }


def list_guide_crops() -> list[str]:
    """Return crop names available in the local crop guide."""
    return sorted(
        {
            row["crop"].strip().lower().replace(" ", "_")
            for row in _read_csv(CROP_GUIDE_PATH)
            if row.get("crop", "").strip()
        }
    )


def list_market_crops() -> list[str]:
    """Return crop names available in the local Kalimati snapshot."""
    return sorted(
        {
            row["crop"].strip().lower().replace(" ", "_")
            for row in _read_csv(PRICES_PATH)
            if row.get("crop", "").strip()
        }
    )


if __name__ == "__main__":
    mcp.run()
