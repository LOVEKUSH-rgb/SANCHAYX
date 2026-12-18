import pytest

from app.services.sakhi_lic_handler import detect_query_domain
from app.services.profile_extractor import extract_user_profile_facts
from app.services import sakhi_free_benefits_handler as free_benefits_handler
from app.services.sakhi_free_benefits_handler import (
    extract_user_profile_from_text,
    _require_complete_official_eligibility,
    handle_free_benefits_chat,
)
from app.free_benefits_engine import FreeBenefitEvaluationResult
from app.services.gemini_adapter import GeminiSakhiAdapter
from app.services.financial_tools import calculate_goal_feasibility, calculate_sip_projection


def test_free_benefits_only_ignores_negated_savings_and_lic_mentions():
    message = (
        "Mujhe sirf free government benefits ke baare mein batao. "
        "Meri profile mein kaunsi details saved hain? "
        "Savings schemes, LIC policies, insurance recommendations aur investment advice include mat karna."
    )
    assert detect_query_domain(message) == "FREE_BENEFITS"


def test_negated_lic_does_not_trigger_lic_domain():
    message = "Please show free benefits. Do not recommend LIC policies or insurance products."
    assert detect_query_domain(message) == "FREE_BENEFITS"


def test_explicit_free_benefits_and_savings_comparison_remains_mixed():
    message = "Compare free benefits and government savings schemes such as PPF."
    assert detect_query_domain(message) == "MIXED"


def test_lic_page_context_does_not_override_standalone_savings_coaching():
    message = "I have ₹0 available for monthly investment. Can I still plan a savings goal?"
    assert detect_query_domain(message, context={"page": "LIC"}) == "GENERAL"


def test_followup_context_uses_prior_user_request_not_assistant_response():
    context = {
        "history": [
            {"sender": "user", "text": "Which free government benefits can I get?"},
            {"sender": "sakhi", "text": "Here are three LIC policies and PPF options."},
        ]
    }
    assert detect_query_domain("What about eligibility?", context=context) == "FREE_BENEFITS"


def test_saved_user_profile_facts_are_read_when_provenance_is_explicit():
    saved = {
        "source": "USER_EXPLICIT",
        "age": 24,
        "gender": "female",
        "state": "Rajasthan",
        "occupation": "unemployed",
        "annual_income": 200000,
        "social_category": "OBC",
        "residency_status": "resident",
        "has_disability": False,
    }
    extracted = extract_user_profile_facts(current_message="", context_profile=saved)
    assert extracted.age == 24
    assert extracted.state == "Rajasthan"
    assert extracted.annual_family_income == 200000
    assert extracted.occupation == "unemployed"
    assert extracted.gender == "female"

    free_profile = extract_user_profile_from_text("", user_profile=saved)
    assert free_profile.age == 24
    assert free_profile.state == "Rajasthan"
    assert free_profile.annual_family_income == 200000
    assert free_profile.occupation == "job_seeker"
    assert free_profile.category == "OBC"
    assert free_profile.disability is None


def test_sakhi_never_confirms_eligibility_without_complete_official_criteria_flag():
    result = FreeBenefitEvaluationResult(
        benefit_id="TEST-BENEFIT",
        name="Test Benefit",
        level="central",
        state="All India",
        category="welfare",
        benefit_type="free_service",
        status="ELIGIBLE",
        eligible=True,
    )
    safe_result = _require_complete_official_eligibility(
        {"benefit_id": "TEST-BENEFIT"}, result
    )
    assert safe_result.status == "ADDITIONAL_INFORMATION_REQUIRED"
    assert safe_result.eligible is False
    assert "official_eligibility_conditions" in safe_result.missing_fields


def test_broad_hindi_free_benefits_request_shows_profile_and_excludes_other_domains(monkeypatch):
    docs = [
        {
            "benefit_id": "CENTRAL-PMGKAY",
            "name": "Pradhan Mantri Garib Kalyan Anna Yojana (PMGKAY)",
            "level": "central",
            "state": "All India",
            "category": "food",
            "benefit_type": "food",
            "status": "active_listed",
            "benefit": "AAY: 35 kg foodgrains/family/month; PHH: 5 kg/person/month.",
            "eligibility_text": "Eligible NFSA ration-card holders under AAY or PHH.",
            "structured_eligibility": {
                "requires_ration_card": True,
                "allowed_card_types": ["AAY", "PHH", "NFSA", "BPL"],
                "allowed_states": ["All India"],
            },
            "official_source": "https://www.myscheme.gov.in/schemes/pm-gkay",
            "application_url": None,
            "application_mode": "offline",
            "last_verified": "2026-09-10",
        },
        {
            "benefit_id": "CENTRAL-PM-DAKSH",
            "name": "PM-DAKSH",
            "level": "central",
            "state": "All India",
            "category": "skill_employment",
            "benefit_type": "free_training",
            "status": "active_listed",
            "benefit": "Free skill training, stipend, certification and placement support.",
            "eligibility_text": "Indian citizens aged 18-45 from eligible target groups.",
            "structured_eligibility": {
                "min_age": 18,
                "max_age": 45,
                "allowed_categories": ["SC", "OBC", "EWS", "DNT"],
                "max_annual_income": 300000,
                "allowed_states": ["All India"],
            },
            "official_source": "https://www.myscheme.gov.in/schemes/pm-daksh",
            "application_url": None,
            "application_mode": "online",
            "last_verified": "2026-09-10",
        },
    ]

    class FakeCollection:
        def find(self, _query):
            return docs

    monkeypatch.setattr(
        free_benefits_handler, "get_free_benefits_collection", lambda: FakeCollection()
    )
    saved_profile = {
        "source": "USER_EXPLICIT",
        "age": 24,
        "gender": "female",
        "state": "Rajasthan",
        "occupation": "unemployed",
        "annual_income": 200000,
        "social_category": "OBC",
        "residency_status": "resident",
        "has_disability": False,
    }
    message = (
        "Mujhe sirf free government benefits ke baare mein batao. "
        "Meri profile mein kaunsi details saved hain? Kaunsi details missing hain? "
        "Kya mere current data ke basis par kisi free benefit ki eligibility confirm ho sakti hai? "
        "Please answer only in simple Hindi. Savings schemes, LIC policies, insurance recommendations "
        "aur investment advice include mat karna. Agar official eligibility verify nahi hai, toh clearly bata dena."
    )
    response = handle_free_benefits_chat(
        message=message, user_profile=saved_profile, lang="hi", context={}
    )
    assert "आपकी प्रोफाइल में उपलब्ध जानकारी" in response.answer
    assert "आयु: 24" in response.answer
    assert "राशन कार्ड की श्रेणी" in response.answer
    assert "LIC" not in response.answer
    assert "NSC" not in response.answer
    assert response.eligibility_result != "ELIGIBLE"


def test_zero_monthly_budget_does_not_trigger_deposit_or_product_recommendations():
    adapter = GeminiSakhiAdapter()
    response = adapter._handle_financial_coach(
        "I have ₹0 available for monthly investment right now. "
        "I have not provided my income, expenses or savings. "
        "Can I still start a savings plan? Do not recommend borrowing or investing money I do not have.",
        language="en",
        context={},
    )
    answer = response.answer.lower()
    assert response.intent == "FINANCIAL_COACH"
    assert "affordability" in answer and "unknown" in answer
    assert "do not borrow" in answer
    assert "₹1,000" not in response.answer and "₹2,000" not in response.answer
    assert "recurring deposit" not in answer and "sip" not in answer and "ppf" not in answer


def test_goal_feasibility_defaults_to_zero_return_and_does_not_claim_affordability():
    result = calculate_goal_feasibility(
        target_amount=120000,
        timeframe_years=1,
        monthly_income=None,
        monthly_surplus=None,
        goal_name="Motorcycle",
    )
    assert result["required_monthly_savings"] == 10000
    assert result["feasibility_status"] == "UNKNOWN_SURPLUS"
    assert result["monthly_surplus"] is None


def test_default_age_25_and_unconfirmed_default_occupation_are_not_assumed():
    default_profile = {
        "source": "USER_EXPLICIT",
        "age": 25,
        "gender": "all",
        "occupation": "salaried",
        "residency_status": "resident",
    }
    extracted = extract_user_profile_facts("", context_profile=default_profile)
    assert extracted.age is None
    assert extracted.occupation is None
    assert extracted.provenance.get("residency_status") is None

    confirmed_profile = {
        **default_profile,
        "age_confirmed": True,
        "occupation_confirmed": True,
        "residency_confirmed": True,
    }
    confirmed = extract_user_profile_facts("", context_profile=confirmed_profile)
    assert confirmed.age == 25
    assert confirmed.occupation == "salaried"
    assert confirmed.residency_status == "resident"


def test_sip_without_amount_or_horizon_asks_for_missing_inputs():
    response = GeminiSakhiAdapter()._handle_financial_coach(
        "Can you calculate my SIP returns?",
        language="en",
        context={},
    )
    assert "actual installment amount" in response.answer
    assert "How much" in response.answer
    assert "₹3,000" not in response.answer


def test_recurring_savings_without_return_uses_principal_only():
    response = GeminiSakhiAdapter()._handle_financial_coach(
        "What if I save ₹2,000 monthly for 5 years?",
        language="en",
        context={},
    )
    assert "₹1,20,000" in response.answer
    assert "₹0" in response.answer
    assert "no return is assumed" in response.answer.lower()
    assert "7.0%" not in response.answer and "10.0%" not in response.answer


def test_motorcycle_goal_uses_zero_return_baseline_and_unknown_affordability():
    response = GeminiSakhiAdapter()._handle_financial_coach(
        "I want to buy a motorcycle costing ₹1,20,000 within 12 months. "
        "My income, expenses, savings and monthly investment budget are not provided.",
        language="en",
        context={},
    )
    assert "₹10,000/month" in response.answer
    assert "no interest or investment return assumed" in response.answer.lower()
    assert "Affordability:** Unknown" in response.answer
    assert "Existing Savings:** Not provided" in response.answer
    assert "7.0%" not in response.answer
    assert "Recurring Deposit" not in response.answer


def test_sip_calculator_default_is_principal_only():
    result = calculate_sip_projection(
        monthly_investment=2000,
        timeframe_years=5,
    )
    assert result["projected_future_value"] == result["total_principal_invested"]
    assert result["estimated_returns"] == 0
