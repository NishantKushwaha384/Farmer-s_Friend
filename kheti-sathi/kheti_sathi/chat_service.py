"""Chat orchestration, ADK session execution, comparison routing, and fallback."""

from __future__ import annotations

import re
import uuid
from typing import Any

from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai.types import Content, Part
from pydantic import BaseModel

from kheti_sathi.agent import root_agent
from kheti_sathi.mcp_server.kheti_data import (
    CROP_GUIDE_ALIASES,
    get_market_price,
    list_guide_crops,
    list_market_crops,
    lookup_crop_problem,
)
from kheti_sathi.tools.model_comparison import (
    compare_market_answers,
    compare_unknown_answers,
)
from kheti_sathi.tools.safety import check_reply
from kheti_sathi.tools.weather import find_district, get_weather


SESSION_SERVICE = InMemorySessionService()
RUNNER = Runner(
    app_name="kheti-sathi",
    agent=root_agent,
    session_service=SESSION_SERVICE,
)

WEB_SESSION_PREFIX = "web-"
MARKET_QUESTION_TERMS = (
    "price",
    "prices",
    "market",
    "rate",
    "rates",
    "how much",
    "भाउ",
    "बजार",
    "मूल्य",
)
MARKET_CROP_SYNONYMS = {
    "aubergine": "brinjal",
    "eggplant": "brinjal",
    "cauliflower": "cauli",
    "tamato": "tomato",
}
GENERIC_MARKET_LOCATION_WORDS = {
    "a",
    "an",
    "bazar",
    "bazaar",
    "farmers",
    "fresh",
    "market",
    "markets",
    "nearby",
    "produce",
    "retail",
    "the",
    "today",
    "vegetable",
    "wholesale",
}
LOCAL_DATA_TOOL_NAMES = {
    "get_market_price",
    "get_weather",
    "lookup_crop_problem",
}
LOCAL_DATA_NOT_FOUND_MARKER = "[LOCAL_DATA_NOT_FOUND]"


class ChatRequest(BaseModel):
    """A web chat request."""

    text: str
    session_id: str | None = None


class ChatResponse(BaseModel):
    """A web chat response."""

    reply: str
    session_id: str
    tool_calls: list[str]


def _is_market_question(text: str) -> bool:
    """Return whether a farmer is asking for market-price information."""
    lowered = text.casefold()
    return any(term in lowered for term in MARKET_QUESTION_TERMS)


def _is_crop_timing_question(text: str) -> bool:
    """Return whether the question needs a crop calendar absent from local data."""
    lowered = text.casefold()
    patterns = (
        r"\btime to (?:plant|sow)\b",
        r"\bwhen to (?:plant|sow)\b",
        r"\bwhen (?:should|can|do)\s+(?:i|we)\s+(?:plant|sow)\b",
        r"\b(?:should|can)\s+(?:i|we)\s+(?:plant|sow)\b",
        r"\b(?:planting|sowing)\s+(?:time|season|calendar|date)\b",
        r"\b(?:plant|sow)\b.{0,35}\b(?:now|today|this season)\b",
    )
    return any(re.search(pattern, lowered) for pattern in patterns) or any(
        phrase in lowered for phrase in ("रोप्ने समय", "छर्ने समय", "रोपाइँ कहिले")
    )


def _crop_name_forms(label: str) -> set[str]:
    """Return a crop name and its common English plural forms."""
    forms = {label}
    if label.endswith("y") and len(label) > 1 and label[-2] not in "aeiou":
        forms.add(f"{label[:-1]}ies")
    else:
        forms.add(f"{label}s")
        if label.endswith(("s", "x", "z", "ch", "sh")):
            forms.add(f"{label}es")
        if label.endswith("o"):
            forms.add(f"{label}es")
    return forms


def _market_crop_aliases() -> list[tuple[str, str]]:
    """Return crop phrases mapped to names present in the Kalimati data."""
    crops = list_market_crops()
    aliases = [
        (form, crop)
        for crop in crops
        for form in _crop_name_forms(crop.replace("_", " "))
    ]
    aliases.extend(
        (form, crop)
        for alias, crop in MARKET_CROP_SYNONYMS.items()
        if crop in crops
        for form in _crop_name_forms(alias)
    )
    return sorted(aliases, key=lambda item: (-len(item[0]), item[0]))


def _find_market_crop(text: str) -> str | None:
    """Match the question against crop names available in the price snapshot."""
    lowered = text.casefold()
    if "गोलभेड" in lowered or "गोलभेंडा" in lowered:
        return "tomato"
    if "आलु" in lowered or "आलू" in lowered:
        return "potato"

    for alias, crop in _market_crop_aliases():
        if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", lowered):
            return crop
    return None


def _requested_other_market(text: str) -> str | None:
    """Return an explicitly requested market outside the Kalimati dataset."""
    lowered = text.casefold()
    crop_terms = {
        word
        for alias, _crop in _market_crop_aliases()
        for word in alias.split()
    }
    location_patterns = (
        r"\b(?:in|at|near|around|from)\s+(?:(?:the|a|an)\s+)?([a-z][a-z-]*)\b",
        r"\b([a-z][a-z-]*)\s+(?:vegetable\s+)?(?:market|bazaar|bazar)\b",
    )
    for pattern in location_patterns:
        for match in re.finditer(pattern, lowered):
            location = match.group(1)
            if location == "kalimati":
                continue
            if location in GENERIC_MARKET_LOCATION_WORDS or location in crop_terms:
                continue
            if location == "local" and "kalimati" in lowered:
                continue
            return location.title()
    return None


def _is_unknown_data_reply(text: str) -> bool:
    """Detect an explicit local-data gap in an agent or deterministic reply."""
    lowered = text.casefold().replace("’", "'")
    unknown_phrases = (
        LOCAL_DATA_NOT_FOUND_MARKER.casefold(),
        "could not find",
        "couldn't find",
        "no matching",
        "not found in",
        "not available in the data",
        "not recognized",
        "not supported",
        "unknown district",
        "no data available",
        "no records",
        "temporarily unavailable",
        "भेटिएन",
        "फेला परेन",
    )
    return any(phrase in lowered for phrase in unknown_phrases)


def _is_clarifying_reply(text: str) -> bool:
    """Keep requests for required details, such as a weather district, local."""
    lowered = text.casefold()
    return (
        "district" in lowered
        and ("?" in text or "please tell" in lowered or "provide" in lowered)
    ) or "कुन जिल्ला" in text


def _is_smalltalk(text: str) -> bool:
    """Avoid sending greetings and acknowledgements to external models."""
    return text.casefold().strip(" !.,?") in {
        "hi",
        "hello",
        "hey",
        "namaste",
        "नमस्ते",
        "thanks",
        "thank you",
        "धन्यवाद",
    }


def _should_compare_unknown_answer(
    question: str,
    reply: str,
    tool_calls: list[str],
) -> bool:
    """Use both models when local data was not used or could not answer."""
    if not reply.strip() or _is_unknown_data_reply(reply):
        return True
    if _is_smalltalk(question) or _is_clarifying_reply(reply):
        return False
    return not any(name in LOCAL_DATA_TOOL_NAMES for name in tool_calls)


def _validated_market_model_answer(
    answer: str,
    price_data: dict[str, Any],
) -> str:
    """Hide model summaries with amounts or units that conflict with source rows."""
    if answer.startswith("Unavailable:"):
        return answer

    expected_amounts = {
        round(float(row[field]), 2)
        for row in price_data["prices"]
        for field in ("price", "minimum", "maximum")
    }
    amount_patterns = (
        r"\b(?:NPR|Rs\.?|रु\.?)\s*([\d,]+(?:\.\d+)?)",
        r"\b(?:price|minimum|maximum)\b\s*:\s*\*{0,2}\s*"
        r"(?:NPR|Rs\.?|रु\.?)?\s*([\d,]+(?:\.\d+)?)",
    )
    for pattern in amount_patterns:
        for match in re.finditer(pattern, answer, re.IGNORECASE):
            amount = round(float(match.group(1).replace(",", "")), 2)
            if amount not in expected_amounts:
                return (
                    "Not shown: the model returned an amount that does not "
                    "match the verified source rows above."
                )

    units = sorted(
        {str(row["unit"]).strip() for row in price_data["prices"] if row["unit"]},
        key=len,
        reverse=True,
    )
    if units:
        unit_pattern = "|".join(re.escape(unit) for unit in units)
        malformed_unit = re.compile(
            r"\b(?:price|minimum|maximum)\b\s*:\s*\*{0,2}\s*"
            r"(?:NPR|Rs\.?|रु\.?)?\s*[\d,]+(?:\.\d+)?\s*\*{0,2}\s*"
            rf"(?:{unit_pattern})\b",
            re.IGNORECASE,
        )
        if malformed_unit.search(answer):
            return (
                "Not shown: the model attached a unit directly to a price "
                "amount. Use the verified source rows above."
            )
    return answer


def _format_market_comparison(
    price_data: dict[str, Any],
    model_answers: dict[str, str],
) -> str:
    """Show source prices, validated model answers, and the freshness limitation."""
    variants = "\n".join(
        f"- {row['variant']}: NPR {row['price']} per {row['unit']} "
        f"(range NPR {row['minimum']}-{row['maximum']})"
        for row in price_data["prices"]
    )
    gemini_answer = _validated_market_model_answer(
        model_answers["gemini"],
        price_data,
    )
    ollama_answer = _validated_market_model_answer(
        model_answers["ollama"],
        price_data,
    )
    return (
        f"Latest available Kalimati record for {price_data['crop']} "
        f"({price_data['date']}):\n{variants}\n\n"
        f"Source: {price_data['source']} (dataset updated "
        f"{price_data['dataset_updated']}; historical snapshot, not live).\n"
        f"{price_data['source_url']}\n\n"
        f"Gemini:\n{gemini_answer}\n\n"
        f"Ollama:\n{ollama_answer}\n\n"
        "Freshness comparison: both models received the same dated source rows. "
        "Their answers do not provide independent proof of newer market data."
    )


def _format_unknown_comparison(
    comparison: dict[str, Any],
    *,
    require_search_sources: bool = False,
    question: str | None = None,
) -> str:
    """Show Gemini and Ollama answers, source citations, and freshness limits."""
    gemini = comparison.get("gemini", {})
    if not isinstance(gemini, dict):
        gemini = {}
    gemini_answer = gemini.get("answer", "Unavailable: no Gemini answer.")
    if not isinstance(gemini_answer, str):
        gemini_answer = "Unavailable: no Gemini answer."
    ollama_answer = comparison.get("ollama", "Unavailable: no Ollama answer.")
    if not isinstance(ollama_answer, str):
        ollama_answer = "Unavailable: no Ollama answer."
    sources = gemini.get("sources", [])
    if not isinstance(sources, list):
        sources = []
    sources = [
        source
        for source in sources
        if isinstance(source, dict)
        and isinstance(source.get("url"), str)
        and source["url"].startswith(("https://", "http://"))
    ]
    gemini_selected = bool(sources) and not gemini_answer.startswith("Unavailable:")
    gemini_failed = gemini_answer.startswith("Unavailable:")

    sections = ["This question was not covered by Kheti Sathi's local data."]
    if gemini_selected:
        sections.extend(
            [
                "Selected as the freshest source-backed answer "
                "(Gemini with Google Search):",
                gemini_answer,
            ]
        )
    else:
        sections.append(
            "I could not verify which answer is newest: Gemini returned no "
            "Google Search citations, and Ollama does not perform live web search."
        )
        if not gemini_failed:
            sections.extend(["Gemini:", gemini_answer])

    displayed_ollama_answer = ollama_answer
    if (
        gemini_failed
        and question
        and _is_market_question(question)
        and _has_unverified_market_amount(ollama_answer)
    ):
        displayed_ollama_answer = (
            "Ollama could not verify a current market price. Please check your "
            "local market for today's rate."
        )
    section_heading = (
        "Ollama answer (not live-search grounded):"
        if gemini_failed
        else "Ollama comparison (not live-search grounded):"
    )
    sections.extend([section_heading, displayed_ollama_answer])
    if sources:
        sections.append("Gemini Google Search sources:")
        sections.extend(
            f"- {source.get('title', source['url'])}: {source['url']}"
            for source in sources
        )
        if gemini_selected:
            sections.append(
                "Gemini was selected because it returned search citations for "
                "this request. Check the cited pages' dates; this does not prove "
                "they are the newest publications."
            )
    return "\n\n".join(sections)


def _has_unverified_market_amount(answer: str) -> bool:
    """Detect invented price amounts, examples, or placeholders in a fallback."""
    placeholder = re.search(
        r"\[(?:\s*insert\b|\s*example\b|\s*placeholder\b)",
        answer,
        re.IGNORECASE,
    )
    currency_amount = re.search(
        r"(?:\b(?:NPR|Rs\.?|रु\.?|USD|INR)\s*|\$\s*)"
        r"\d[\d,]*(?:\.\d+)?",
        answer,
        re.IGNORECASE,
    )
    unit_amount = re.search(
        r"\b\d[\d,]*(?:\.\d+)?\s*(?:per\s+)?"
        r"(?:kg|kilograms?|quintals?|tons?|bags?)\b",
        answer,
        re.IGNORECASE,
    )
    return bool(placeholder or currency_amount or unit_amount)


async def run_unknown_answer_comparison_async(
    text: str,
    session_id: str,
    *,
    require_search_sources: bool = False,
) -> ChatResponse:
    """Compare Gemini's live-search answer with Ollama for a local-data gap."""
    comparison = await compare_unknown_answers(text)
    reply = _format_unknown_comparison(
        comparison,
        require_search_sources=require_search_sources,
        question=text,
    )
    checked = check_reply(reply)
    tool_calls = ["compare_unknown_answers"]
    gemini = comparison.get("gemini")
    if (
        isinstance(gemini, dict)
        and gemini.get("sources")
        and isinstance(gemini.get("answer"), str)
        and not gemini["answer"].startswith("Unavailable:")
    ):
        tool_calls.append("google_search")
    return ChatResponse(
        reply=checked["reply"],
        session_id=session_id,
        tool_calls=tool_calls,
    )


async def run_market_comparison_async(
    text: str,
    session_id: str,
) -> ChatResponse:
    """Use local price data or search-backed comparison when no row is available."""
    if _requested_other_market(text):
        return await run_unknown_answer_comparison_async(
            text,
            session_id,
            require_search_sources=False,
        )

    crop = _find_market_crop(text)
    if crop is None:
        return await run_unknown_answer_comparison_async(
            text,
            session_id,
            require_search_sources=False,
        )

    price_data = get_market_price(crop)
    if "error" in price_data:
        return await run_unknown_answer_comparison_async(
            text,
            session_id,
            require_search_sources=False,
        )

    model_answers = await compare_market_answers(text, price_data)
    reply = _format_market_comparison(price_data, model_answers)
    checked = check_reply(reply)
    return ChatResponse(
        reply=checked["reply"],
        session_id=session_id,
        tool_calls=["get_market_price"],
    )


async def _run_adk_session_async(
    session_id: str,
    text: str,
) -> tuple[str, list[str]]:
    """Run the root ADK agent for one session and return text plus tool names."""
    session = SESSION_SERVICE.get_session_sync(
        app_name="kheti-sathi",
        user_id=session_id,
        session_id=session_id,
    )
    if session is None:
        session = SESSION_SERVICE.create_session_sync(
            app_name="kheti-sathi",
            user_id=session_id,
            session_id=session_id,
        )

    final_text = ""
    tool_calls: list[str] = []
    async for event in RUNNER.run_async(
        user_id=session_id,
        session_id=session.id,
        new_message=Content(role="user", parts=[Part(text=text)]),
    ):
        if event.content is None:
            continue
        parts = getattr(event.content, "parts", None)
        if not isinstance(parts, list):
            continue
        for part in parts:
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str):
                final_text = part_text
            function_call = getattr(part, "function_call", None)
            if function_call is not None:
                name = getattr(function_call, "name", None)
                if name:
                    tool_calls.append(name)
    return final_text, tool_calls


async def run_root_agent_async(phone: str, text: str) -> str:
    """Run the root ADK agent once for a WhatsApp user and return the final text."""
    if _is_crop_timing_question(text):
        response = await run_unknown_answer_comparison_async(
            text,
            phone,
            require_search_sources=False,
        )
        return response.reply
    if _is_market_question(text):
        response = await run_market_comparison_async(text, phone)
        return response.reply

    final_text, tool_calls = await _run_adk_session_async(phone, text)
    if _should_compare_unknown_answer(text, final_text, tool_calls):
        comparison = await run_unknown_answer_comparison_async(text, phone)
        return comparison.reply
    return final_text or "I could not answer that request."


async def run_web_agent_async(
    text: str,
    session_id: str | None,
) -> ChatResponse:
    """Run the root agent for the web UI and return visible tool calls."""
    resolved_session_id = session_id or f"{WEB_SESSION_PREFIX}{uuid.uuid4().hex}"
    if _is_crop_timing_question(text):
        return await run_unknown_answer_comparison_async(
            text,
            resolved_session_id,
            require_search_sources=False,
        )
    if _is_market_question(text):
        return await run_market_comparison_async(text, resolved_session_id)

    final_text, tool_calls = await _run_adk_session_async(resolved_session_id, text)
    if _should_compare_unknown_answer(text, final_text, tool_calls):
        return await run_unknown_answer_comparison_async(text, resolved_session_id)

    return ChatResponse(
        reply=final_text or "I could not answer that request.",
        session_id=resolved_session_id,
        tool_calls=list(dict.fromkeys(tool_calls)),
    )


def _find_guide_crop(text: str) -> str | None:
    """Match the question against crop names available in the crop guide."""
    lowered = text.casefold()
    nepali_crops = {
        "गोलभेड": "tomato",
        "गोलभेंडा": "tomato",
        "आलु": "potato",
        "आलू": "potato",
        "धान": "rice",
        "मकै": "maize",
        "गहुँ": "wheat",
    }
    for term, crop in nepali_crops.items():
        if term in lowered:
            return crop

    crops = list_guide_crops()
    aliases = [
        (form, crop)
        for crop in crops
        for form in _crop_name_forms(crop.replace("_", " "))
    ]
    aliases.extend(
        (form, crop)
        for alias, crop in CROP_GUIDE_ALIASES.items()
        if crop in crops
        for form in _crop_name_forms(alias)
    )
    for alias, crop in sorted(aliases, key=lambda item: (-len(item[0]), item[0])):
        if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", lowered):
            return crop
    return None


def run_deterministic_web_fallback(
    text: str,
    session_id: str,
) -> ChatResponse:
    """Use verified tools when the configured model cannot be reached."""
    lowered = text.lower()
    tool_calls: list[str] = []

    if _is_market_question(text):
        other_market = _requested_other_market(text)
        if other_market:
            return ChatResponse(
                reply=(
                    "The verified local price data only covers Kalimati Market; "
                    f"it has no records for {other_market}. Please check that "
                    "market for its current prices."
                ),
                session_id=session_id,
                tool_calls=[],
            )
        crop = _find_market_crop(text)
        if crop is None:
            return ChatResponse(
                reply="Please specify a crop from the Kalimati price dataset.",
                session_id=session_id,
                tool_calls=[],
            )
        tool_calls.append("get_market_price")
        price = get_market_price(crop)
        if "error" in price:
            reply = price["message"]
        else:
            reply = (
                f"Latest available Kalimati record for {crop} is on "
                f"{price['date']}: "
                + "; ".join(
                    f"{row['variant']}: NPR {row['price']} per {row['unit']}"
                    for row in price["prices"]
                )
                + ". This is a historical snapshot, not a live price."
            )
    elif "weather" in lowered or "rain" in lowered or "spray" in lowered or "harvest" in lowered or "वर्षा" in text:
        tool_calls.append("get_weather")
        district = find_district(text)
        if district is None:
            reply = "Please tell me your district before I check the weather."
        else:
            weather = get_weather(district)
            if "error" in weather:
                reply = weather["message"]
            else:
                reply = (
                    f"Forecast for {district}: maximum rain probability "
                    f"{weather['max_rain_probability_pct']}%, average temperature "
                    f"{weather['avg_temp_c']}C. Source: {weather['source']}; "
                    f"fetched at {weather['fetched_at']}."
                )
                if weather["source"] == "cache":
                    reply += " Forecast may be outdated."
    elif (guide_crop := _find_guide_crop(text)) is not None:
        tool_calls.append("lookup_crop_problem")
        matches = lookup_crop_problem(guide_crop, text)
        if matches:
            first = matches[0]
            reply = (
                f"For {guide_crop}, the closest database match is {first['problem']}. "
                f"{first['safe_action']}"
            )
            if "consult agriculture office for chemical options" not in reply.lower():
                reply = f"{reply.rstrip()} Consult agriculture office for chemical options."
        else:
            reply = (
                f"I could not find a matching {guide_crop} problem in the crop guide. "
                "Please contact your local agriculture office."
            )
    else:
        reply = (
            "I can help with tomato or potato crop problems, market prices, "
            "and weather. Please describe your crop problem or ask for a district."
        )

    checked = check_reply(reply)
    return ChatResponse(
        reply=checked["reply"],
        session_id=session_id,
        tool_calls=tool_calls,
    )
