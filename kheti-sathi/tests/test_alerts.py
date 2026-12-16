"""Tests for scheduled morning WhatsApp alerts."""

from unittest.mock import Mock

import kheti_sathi.whatsapp.alerts as alerts


def test_morning_alerts_continue_after_one_failure(monkeypatch) -> None:
    """One farmer failure does not stop later opted-in farmers."""
    farmers = [
        {"phone": "+9779812345678", "district": "Kathmandu", "crop": "tomato"},
        {"phone": "+9779812345679", "district": "Lalitpur", "crop": "potato"},
    ]
    monkeypatch.setattr(
        alerts,
        "list_optedin_farmers",
        lambda: farmers,
    )
    monkeypatch.setattr(
        alerts,
        "get_weather",
        lambda district: {
            "max_rain_probability_pct": 45,
            "avg_temp_c": 18,
            "fetched_at": "2026-12-05T06:30:00+00:00",
            "source": "mock",
        },
    )
    monkeypatch.setattr(
        alerts,
        "get_market_price",
        lambda crop: {
            "crop": crop,
            "market": "Kalimati Market",
            "date": "2025-06-29",
            "prices": [
                {
                    "variant": "tomato local",
                    "price": 32,
                    "unit": "kg",
                }
            ],
        },
    )
    send_template = Mock(
        side_effect=[
            {"error": "Send failed"},
            {"ok": True},
        ]
    )
    monkeypatch.setattr(alerts, "send_template", send_template)

    result = alerts.send_morning_alerts()

    assert result == {"sent": 1, "failed": 1}
    assert send_template.call_count == 2


def test_morning_alert_safety_gate(monkeypatch) -> None:
    """Unsafe alert text is replaced before template sending."""
    monkeypatch.setattr(
        alerts,
        "list_optedin_farmers",
        lambda: [
            {"phone": "+9779812345678", "district": "Kaski", "crop": "tomato"}
        ],
    )
    monkeypatch.setattr(
        alerts,
        "get_weather",
        lambda district: {
            "max_rain_probability_pct": 20,
            "avg_temp_c": 17,
            "fetched_at": "2026-12-05T06:30:00+00:00",
            "source": "mock",
        },
    )
    monkeypatch.setattr(
        alerts,
        "get_market_price",
        lambda crop: {
            "crop": crop,
            "market": "Kalimati Market",
            "date": "2025-06-29",
            "prices": [
                {
                    "variant": "tomato local",
                    "price": 32,
                    "unit": "kg",
                }
            ],
        },
    )
    monkeypatch.setattr(
        alerts,
        "check_reply",
        lambda text: {
            "allowed": False,
            "reply": "I can't recommend chemical products or doses.",
        },
    )
    send_template = Mock(return_value={"ok": True})
    monkeypatch.setattr(alerts, "send_template", send_template)

    alerts.send_morning_alerts()

    params = send_template.call_args.args[2]
    assert "I can't recommend chemical products or doses." in params
