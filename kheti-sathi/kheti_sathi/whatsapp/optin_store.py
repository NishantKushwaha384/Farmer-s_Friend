"""SQLite storage for WhatsApp farmer opt-ins."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "whatsapp_farmers.sqlite3"
E164_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")


def _validate_phone(phone: str) -> str:
    """Validate and return an E.164 phone number."""
    normalized = phone.strip()
    if not E164_PATTERN.fullmatch(normalized):
        raise ValueError("Phone must use E.164 format, for example +9779812345678")
    return normalized


def _connect() -> sqlite3.Connection:
    """Open the opt-in database and ensure the table exists."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS farmers (
            phone TEXT PRIMARY KEY,
            district TEXT,
            crop TEXT,
            opted_in INTEGER,
            opted_in_at TEXT
        )
        """
    )
    return connection


def add_optin(phone: str, district: str, crop: str) -> dict:
    """Add or update an opted-in farmer."""
    try:
        normalized = _validate_phone(phone)
        with _connect() as connection:
            connection.execute(
                """
                INSERT INTO farmers(phone, district, crop, opted_in, opted_in_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(phone) DO UPDATE SET
                    district = excluded.district,
                    crop = excluded.crop,
                    opted_in = 1,
                    opted_in_at = excluded.opted_in_at
                """,
                (
                    normalized,
                    district.strip(),
                    crop.strip(),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
        return {"ok": True, "phone": normalized}
    except (sqlite3.Error, ValueError) as error:
        return {"error": "Opt-in failed", "message": str(error)}


def remove_optin(phone: str) -> dict:
    """Remove a farmer's opt-in."""
    try:
        normalized = _validate_phone(phone)
        with _connect() as connection:
            connection.execute(
                "UPDATE farmers SET opted_in = 0, opted_in_at = NULL WHERE phone = ?",
                (normalized,),
            )
        return {"ok": True, "phone": normalized}
    except (sqlite3.Error, ValueError) as error:
        return {"error": "Opt-out failed", "message": str(error)}


def is_optedin(phone: str) -> bool:
    """Return whether a farmer is currently opted in."""
    try:
        normalized = _validate_phone(phone)
        with _connect() as connection:
            row = connection.execute(
                "SELECT opted_in FROM farmers WHERE phone = ?",
                (normalized,),
            ).fetchone()
        return bool(row and row[0] == 1)
    except (sqlite3.Error, ValueError):
        return False


def list_optedin_farmers() -> list[dict[str, str | int]]:
    """List all currently opted-in farmers."""
    try:
        with _connect() as connection:
            rows = connection.execute(
                """
                SELECT phone, district, crop, opted_in, opted_in_at
                FROM farmers
                WHERE opted_in = 1
                """
            ).fetchall()
        return [
            {
                "phone": row[0],
                "district": row[1],
                "crop": row[2],
                "opted_in": row[3],
                "opted_in_at": row[4],
            }
            for row in rows
        ]
    except sqlite3.Error:
        return []
