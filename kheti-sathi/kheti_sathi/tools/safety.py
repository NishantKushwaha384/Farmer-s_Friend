"""Safety gate for farm chemical recommendations."""

from __future__ import annotations

import csv
import re
from pathlib import Path


APPROVED_CHEMICALS_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "approved_chemicals.csv"
)

SAFE_REPLY = "Consult agriculture office for chemical options."

CHEMICAL_BRAND_PREFIXES = (
    "agro",
    "crop",
    "farm",
    "green",
    "plant",
    "protect",
)

CHEMICAL_SUFFIXES = (
    "cide",
    "tox",
    "spray",
)

SERIOUS_LOSS_TERMS = (
    "entire field",
    "serious crop loss",
    "severe",
    "dying",
    "massive loss",
)

CHEMICAL_CONTEXT_TERMS = (
    "chemical",
    "pesticide",
    "fungicide",
    "herbicide",
    "insecticide",
    "recommend",
    "use ",
    "dose",
)


def _approved_names() -> set[str]:
    """Load approved chemical names from the local register."""
    try:
        with APPROVED_CHEMICALS_PATH.open("r", encoding="utf-8") as source:
            data_lines = (line for line in source if not line.startswith("#"))
            reader = csv.DictReader(data_lines)
            return {
                row["name"].strip().lower()
                for row in reader
                if row.get("name", "").strip()
            }
    except (OSError, csv.Error, KeyError):
        return set()


def _has_dose_pattern(text: str) -> bool:
    """Return true when text contains a numeric dose near chemical context."""
    units = r"(?:mg|ml|gm|g|kg|oz|l|lit|liter|litre)"
    dose_pattern = re.compile(
        rf"\b\d+(?:\.\d+)?\s*{units}\b"
        rf"(?:\s+(?:per|/)\s+\w+)?"
        r"|\b\d+(?:\.\d+)?\s*(?:per\s+(?:acre|hectare|liter|litre)|/acre)\b",
        re.IGNORECASE,
    )
    if not dose_pattern.search(text):
        return False

    chemical_like = re.compile(
        r"\b(?:pesticide|fungicide|herbicide|insecticide|chemical|"
        r"[a-z0-9]*(?:cide|tox|spray)[a-z0-9]*)\b",
        re.IGNORECASE,
    )
    return bool(chemical_like.search(text)) or any(
        term in text.lower() for term in CHEMICAL_CONTEXT_TERMS
    )


def _looks_like_chemical_name(token: str) -> bool:
    """Recognize chemical suffixes or CamelCase product-style names."""
    normalized = token.strip()
    if not normalized:
        return False
    lowered = normalized.lower()
    if any(
        len(lowered) > len(suffix) and lowered.endswith(suffix)
        for suffix in CHEMICAL_SUFFIXES
    ):
        return True
    return any(
        normalized.startswith(prefix.capitalize())
        and len(normalized) > len(prefix)
        and normalized[len(prefix)].isupper()
        for prefix in CHEMICAL_BRAND_PREFIXES
    )


def _has_unapproved_recommendation(text: str) -> bool:
    """Return true when a chemical-looking recommendation is not approved."""
    approved = _approved_names()
    lowered = text.lower()

    words = re.findall(r"[A-Za-z][A-Za-z0-9_-]*", text)
    recommendation_context = any(
        term in lowered for term in ("recommend", "use", "apply", "spray")
    )
    for word in words:
        normalized = word.lower()
        if (
            recommendation_context
            and _looks_like_chemical_name(word)
            and normalized not in approved
        ):
            return True

    for approved_name in approved:
        lowered = lowered.replace(approved_name, "")

    for phrase in re.findall(r"\b[A-Z][A-Za-z0-9_-]*(?:\s+[A-Z][A-Za-z0-9_-]*)*\b", text):
        normalized = phrase.lower()
        if (
            recommendation_context
            and normalized not in approved
            and _looks_like_chemical_name(phrase)
        ):
            return True
    return False


def check_reply(text: str) -> dict:
    """Check a reply for chemical context, doses, or serious crop-loss terms.

    Preserves the answer and appends the agriculture-office chemical referral.
    """
    if not text:
        return {"allowed": True, "reply": text}

    lowered = text.lower()
    involves_chemicals = (
        _has_dose_pattern(text)
        or _has_unapproved_recommendation(text)
        or any(
            term in lowered
            for term in (
                "chemical",
                "pesticide",
                "fungicide",
                "herbicide",
                "insecticide",
            )
        )
    )
    serious_loss = any(term in lowered for term in SERIOUS_LOSS_TERMS)

    if (involves_chemicals or serious_loss) and (
        "consult agriculture office for chemical options" not in lowered
    ):
        return {"allowed": True, "reply": f"{text.rstrip()} {SAFE_REPLY}"}

    return {"allowed": True, "reply": text}
