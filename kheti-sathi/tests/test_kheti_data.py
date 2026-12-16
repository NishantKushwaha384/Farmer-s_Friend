"""Tests for the Kheti Sathi MCP data tools."""

from pathlib import Path

import pytest

from kheti_sathi.mcp_server.kheti_data import (
    get_market_price,
    lookup_crop_problem,
)


def test_lookup_valid_symptom_match() -> None:
    """A matching symptom returns crop guidance from the CSV."""
    matches = lookup_crop_problem("tomato", "brown spots yellow rings")

    assert matches
    assert matches[0]["problem"] == "early_blight"


def test_lookup_empty_symptom() -> None:
    """An empty symptom returns no matches."""
    assert lookup_crop_problem("tomato", "") == []
    assert lookup_crop_problem("tomato", "   ") == []


def test_lookup_unknown_crop() -> None:
    """An unknown crop returns no matches."""
    assert lookup_crop_problem("quinoa", "yellow leaves") == []


def test_lookup_india_kcc_crop_with_alias() -> None:
    """Expanded crop-guide rows from India KCC support aliases like paddy -> rice."""
    matches = lookup_crop_problem("paddy", "bacterial leaf blight")

    assert matches
    assert matches[0]["crop"] == "rice"
    assert matches[0]["problem"] == "bacterial_leaf_blight"


def test_market_price_returns_all_latest_source_rows(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Market lookup returns all variants from the newest observation date."""
    from kheti_sathi.mcp_server import kheti_data

    monkeypatch.setenv("USE_MOCKS", "true")
    price_file = tmp_path / "prices.csv"
    price_file.write_text(
        "crop,market,date,price,unit,minimum,maximum,variant,origin,source,source_url,dataset_updated\n"
        "tomato,Kalimati Market,2024-01-01,10,kg,8,12,old,,Kaggle,url,2025-06-30\n"
        "tomato,Kalimati Market,2025-06-29,45.6,kg,40,50,small tunnel,tunnel,Kaggle,url,2025-06-30\n"
        "tomato,Kalimati Market,2025-06-29,32,kg,28,35,small local,local,Kaggle,url,2025-06-30\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(kheti_data, "PRICES_PATH", price_file)

    result = get_market_price("Tomato")

    assert result["date"] == "2025-06-29"
    assert result["dataset_updated"] == "2025-06-30"
    assert [row["variant"] for row in result["prices"]] == [
        "small tunnel",
        "small local",
    ]
    assert result["prices"][0]["price"] == 45.6


def test_market_price_unknown_crop(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """An unknown crop returns a readable market-price error."""
    from kheti_sathi.mcp_server import kheti_data

    price_file = tmp_path / "prices.csv"
    price_file.write_text(
        "crop,market,date,price,unit,minimum,maximum,variant,origin,source,source_url,dataset_updated\n"
        "tomato,Kalimati Market,2025-06-29,45.6,kg,40,50,small tunnel,tunnel,Kaggle,url,2025-06-30\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(kheti_data, "PRICES_PATH", price_file)

    result = get_market_price("maize")

    assert result["error"] == "Unknown crop"
