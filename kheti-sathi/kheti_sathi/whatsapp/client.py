"""WhatsApp configuration and Meta Graph API text/template sender."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import httpx
from dotenv import load_dotenv

from kheti_sathi.tools.safety import check_reply
from kheti_sathi.whatsapp.optin_store import is_optedin


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

GRAPH_API_VERSION = "v23.0"


class ConfigError(ValueError):
    """Raised when required WhatsApp configuration is missing."""


@dataclass(frozen=True)
class WhatsAppConfig:
    """Validated WhatsApp configuration."""

    token: str
    phone_number_id: str
    verify_token: str
    morning_alert_time: str
    timezone: str


def load_config() -> WhatsAppConfig:
    """Load configuration and fail clearly for missing required values."""
    values = {
        "WHATSAPP_TOKEN": os.getenv("WHATSAPP_TOKEN", "").strip(),
        "WHATSAPP_PHONE_NUMBER_ID": os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        "WHATSAPP_VERIFY_TOKEN": os.getenv("WHATSAPP_VERIFY_TOKEN", "").strip(),
    }
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ConfigError(
            "Missing required WhatsApp environment values: " + ", ".join(missing)
        )
    return WhatsAppConfig(
        token=values["WHATSAPP_TOKEN"],
        phone_number_id=values["WHATSAPP_PHONE_NUMBER_ID"],
        verify_token=values["WHATSAPP_VERIFY_TOKEN"],
        morning_alert_time=os.getenv("MORNING_ALERT_TIME", "06:30").strip(),
        timezone=os.getenv("TIMEZONE", "Asia/Kathmandu").strip(),
    )


def _post_message(payload: dict) -> dict:
    """Send a validated payload to the Meta Graph API messages endpoint."""
    try:
        config = load_config()
        url = (
            f"https://graph.facebook.com/{GRAPH_API_VERSION}/"
            f"{config.phone_number_id}/messages"
        )
        response = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {config.token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=10.0,
        )
        if response.is_success:
            return {"ok": True, "messages": response.json()}
        return {
            "error": "WhatsApp API error",
            "message": f"Meta API returned HTTP {response.status_code}",
        }
    except (ConfigError, httpx.HTTPError, ValueError) as error:
        return {"error": "Send failed", "message": str(error)}


def send_text(phone: str, text: str) -> dict:
    """Send text only to an opted-in phone number."""
    if not is_optedin(phone):
        return {"error": "Blocked", "message": "Phone number is not opted in"}

    checked = check_reply(text)
    safe_text = checked["reply"]
    return _post_message(
        {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "text",
            "text": {"body": safe_text},
        }
    )


def send_template(phone: str, template_name: str, params: list[str]) -> dict:
    """Send a WhatsApp template only to an opted-in phone number."""
    if not is_optedin(phone):
        return {"error": "Blocked", "message": "Phone number is not opted in"}

    checked = check_reply(" ".join(params))
    safe_params = params if checked["allowed"] else [checked["reply"] for _ in params]
    return _post_message(
        {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": "en"},
                "components": [
                    {
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": value}
                            for value in safe_params
                        ],
                    }
                ],
            },
        }
    )
