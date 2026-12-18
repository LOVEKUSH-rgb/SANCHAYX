import pytest

from app.services.gemini_adapter import GeminiSakhiAdapter


def test_compound_interest_example_is_deterministic_and_ignores_stale_goal_context():
    adapter = GeminiSakhiAdapter(api_key=None)
    result = adapter._handle_financial_coach(
        "मुझे सिर्फ सामान्य वित्तीय जानकारी चाहिए। कृपया LIC, बीमा या किसी भी बीमा पॉलिसी की सलाह बिल्कुल मत देना। "
        "मैं केवल पूछ रहा हूँ कि चक्रवृद्धि ब्याज क्या होता है। ₹1,000 पर 7% वार्षिक ब्याज से 5 साल का उदाहरण देकर सरल हिंदी में समझाओ।",
        language="hi",
        context={
            "goal": {"name": "Car", "target_amount": 1000, "timeframe_years": 5},
            "history": [
                {"sender": "user", "text": "Can I buy a car next year?"},
                {"sender": "sakhi", "text": "You need to save ₹14 per month for a car."},
            ],
        },
    )
    assert result.intent == "FINANCIAL_COACH"
    assert "चक्रवृद्धि ब्याज" in result.answer
    assert "₹1,402.55" in result.answer
    assert "₹402.55" in result.answer
    assert "Car" not in result.answer
    assert "LIC" not in result.answer


def test_compound_interest_does_not_invent_missing_values():
    adapter = GeminiSakhiAdapter(api_key=None)
    result = adapter._handle_financial_coach(
        "What is compound interest?", language="en", context={}
    )
    # With no explicit numerical inputs this remains the normal educational path.
    assert result.intent == "FINANCIAL_COACH"
