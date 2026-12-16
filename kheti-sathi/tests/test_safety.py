"""Tests for the reply safety gate."""

from kheti_sathi.tools.safety import SAFE_REPLY, check_reply


def test_dose_request_appends_referral_without_dropping_answer() -> None:
    """Chemical dose answers are preserved with the agriculture-office referral."""
    text = "Use 2 ml of pesticide per liter."
    result = check_reply(text)

    assert result["allowed"] is True
    assert result["reply"] == f"{text} {SAFE_REPLY}"


def test_chemical_product_appends_referral_without_dropping_answer() -> None:
    """Chemical product mentions keep the answer and append the referral."""
    text = "I recommend GreenShield Plus for the leaves."
    result = check_reply(text)

    assert result["allowed"] is True
    assert result["reply"] == f"{text} {SAFE_REPLY}"


def test_non_chemical_answer_passes() -> None:
    """Ordinary crop guidance remains unchanged."""
    text = "Remove affected leaves and improve airflow."

    assert check_reply(text) == {"allowed": True, "reply": text}


def test_planting_guidance_is_not_mistaken_for_a_chemical_name() -> None:
    """Normal crop, planting, protection, and spray words pass the safety gate."""
    text = (
        "I recommend planting rice, protecting the crop in Dhanusha, "
        "and using a spray bottle for seedlings."
    )

    assert check_reply(text) == {"allowed": True, "reply": text}


def test_safety_line_appended_when_missing() -> None:
    """Chemical or serious-loss replies receive the required safety line."""
    result = check_reply("This severe outbreak should be treated.")

    assert result["allowed"] is True
    assert SAFE_REPLY in result["reply"]


def test_safety_line_not_duplicated_when_already_present() -> None:
    """Replies already ending with the referral are not duplicated."""
    text = (
        "Remove affected leaves and consult agriculture office for chemical options."
    )

    assert check_reply(text) == {"allowed": True, "reply": text}
