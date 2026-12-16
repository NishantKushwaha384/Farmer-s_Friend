"""Scheduled morning weather and market alerts."""

from __future__ import annotations

from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler

from kheti_sathi.mcp_server.kheti_data import get_market_price
from kheti_sathi.tools.safety import check_reply
from kheti_sathi.tools.weather import get_weather
from kheti_sathi.whatsapp.client import load_config, send_template
from kheti_sathi.whatsapp.optin_store import list_optedin_farmers


TEMPLATE_NAME = "kheti_morning_alert"


def _format_weather(weather: dict) -> str:
    """Format only tool-returned weather values."""
    if "error" in weather:
        return weather["message"]
    text = (
        f"Rain chance {weather['max_rain_probability_pct']}%, "
        f"average temperature {weather['avg_temp_c']}C "
        f"(source: {weather['source']}, fetched: {weather['fetched_at']})."
    )
    if weather["source"] == "cache":
        text += " Forecast may be outdated."
    return text


def _format_price(price: dict) -> str:
    """Format only tool-returned market values."""
    if "error" in price:
        return price["message"]
    variants = "; ".join(
        f"{row['variant']}: NPR {row['price']} per {row['unit']}"
        for row in price["prices"]
    )
    return (
        f"{price['crop']} at {price['market']}: {variants} "
        f"(observed {price['date']}; historical snapshot)."
    )


def send_morning_alerts() -> dict:
    """Send one safe morning template per opted-in farmer."""
    sent = 0
    failed = 0

    for farmer in list_optedin_farmers():
        phone = str(farmer["phone"])
        district = str(farmer["district"])
        crop = str(farmer["crop"])
        try:
            weather = get_weather(district)
            price = get_market_price(crop)
            weather_text = _format_weather(weather)
            price_text = _format_price(price)
            message = f"{weather_text} {price_text}"
            checked = check_reply(message)
            if not checked["allowed"]:
                params = ["Farmer", checked["reply"], "Agriculture office referral"]
            else:
                params = ["Farmer", weather_text, price_text]

            result = send_template(phone, TEMPLATE_NAME, params)
            if result.get("ok"):
                sent += 1
            else:
                failed += 1
        except Exception:
            failed += 1

    return {"sent": sent, "failed": failed}


def schedule_morning_alerts() -> BackgroundScheduler:
    """Schedule the morning alert with the configured timezone."""
    config = load_config()
    hour, minute = (int(part) for part in config.morning_alert_time.split(":"))
    timezone = ZoneInfo(config.timezone)
    scheduler = BackgroundScheduler(timezone=timezone)
    scheduler.add_job(
        send_morning_alerts,
        trigger="cron",
        hour=hour,
        minute=minute,
        id="kheti_morning_alerts",
        replace_existing=True,
    )
    return scheduler


if __name__ == "__main__":
    print(send_morning_alerts())
