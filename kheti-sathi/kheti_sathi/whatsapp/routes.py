"""Meta WhatsApp Cloud API webhook routes and opt-in onboarding flow."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from kheti_sathi.chat_service import run_root_agent_async
from kheti_sathi.whatsapp.client import ConfigError, load_config, send_text
from kheti_sathi.whatsapp.optin_store import add_optin, is_optedin


router = APIRouter()
ONBOARDING: dict[str, dict[str, str]] = {}


def _extract_message(payload: dict[str, Any]) -> tuple[str, str] | None:
    """Extract a text sender and body from a Meta webhook payload."""
    try:
        entry = payload["entry"][0]
        change = entry["changes"][0]
        message = change["value"]["messages"][0]
        sender = message["from"]
        if "text" not in message:
            return sender, ""
        return sender, message["text"].get("body", "").strip()
    except (KeyError, IndexError, TypeError):
        return None


def _onboarding_reply(phone: str, text: str) -> str | None:
    """Handle opt-in onboarding and return a response, if applicable."""
    if is_optedin(phone):
        ONBOARDING.pop(phone, None)
        return None

    state = ONBOARDING.get(phone)
    normalized = text.strip().lower()

    if state is None:
        ONBOARDING[phone] = {}
        return (
            "Please reply with your district and crop, for example "
            "'Kathmandu, tomato'."
        )

    if "district" not in state:
        parts = [part.strip() for part in text.split(",", 1)]
        if len(parts) != 2 or not all(parts):
            return "Please reply as 'district, crop', for example 'Kathmandu, tomato'."
        state["district"], state["crop"] = parts
        return "Reply 'yes' to confirm opt-in for Kheti Sathi morning alerts."

    if normalized not in {"yes", "येस", "हो"}:
        ONBOARDING.pop(phone, None)
        return "Opt-in cancelled. Reply anytime to start again."

    result = add_optin(phone, state["district"], state["crop"])
    ONBOARDING.pop(phone, None)
    if result.get("ok"):
        return "You are opted in for Kheti Sathi messages."
    return "Could not complete opt-in. Please try again."


@router.get("/webhook")
async def verify_webhook(request: Request) -> dict[str, str] | str:
    """Verify the Meta webhook subscription challenge."""
    params = request.query_params
    try:
        config = load_config()
    except ConfigError:
        return "Webhook verification configuration is missing"

    if (
        params.get("hub.mode") == "subscribe"
        and params.get("hub.verify_token") == config.verify_token
        and params.get("hub.challenge")
    ):
        return params["hub.challenge"]
    return "Forbidden"


@router.post("/webhook")
async def receive_webhook(payload: dict[str, Any]) -> dict[str, str]:
    """Process an incoming Meta WhatsApp text message."""
    extracted = _extract_message(payload)
    if extracted is None:
        return {"status": "ignored"}

    phone, text = extracted
    if not text:
        send_text(phone, "Please send a text message so I can help.")
        return {"status": "ok"}

    onboarding_reply = _onboarding_reply(phone, text)
    if onboarding_reply is not None:
        send_text_result = send_text(phone, onboarding_reply)
        if send_text_result.get("error") and is_optedin(phone):
            send_text(phone, onboarding_reply)
        return {"status": "ok"}

    reply = await run_root_agent_async(phone, text)
    send_text(phone, reply)
    return {"status": "ok"}
