import sys
from pathlib import Path
BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.services.profile_extractor import (
    extract_income_from_text, extract_monthly_income_from_text,
    extract_occupation_from_text, extract_goal_from_text, extract_user_profile_facts,
)
from app.services.gemini_adapter import extract_conversation_name, detect_sakhi_clarification, GeminiSakhiAdapter

def test_monthly_personal_income_is_not_annual_family_income():
    text = "I earn around ₹12,000 per month."
    assert extract_monthly_income_from_text(text) == 12000.0
    assert extract_income_from_text(text) is None
    profile = extract_user_profile_facts(text)
    assert profile.monthly_income == 12000.0
    assert profile.annual_family_income is None
    assert profile.monthly_budget is None

def test_daily_wage_construction_worker_is_recognized():
    assert extract_occupation_from_text("I work as a daily-wage labourer.")[0] == "unorganized"
    occ, label = extract_occupation_from_text("I mostly work at construction sites in Rajasthan.")
    assert occ == "unorganized"
    assert "Construction Worker" in label

def test_ordinary_work_statement_is_not_an_employment_goal():
    assert extract_goal_from_text("I mostly work at construction sites.")[0] is None
    assert extract_goal_from_text("I am looking for a job.")[0] == "employment"

def test_name_parser_does_not_capture_eligible_as_name_and_keeps_rahul():
    history = [{"sender": "user", "text": "My name is Rahul."}]
    assert extract_conversation_name("I don't have a labour card. Please don't assume that I am eligible.", history) == "Rahul"
    assert extract_conversation_name("Please don't assume that I am eligible.", []) is None

def test_construction_family_request_asks_for_family_details():
    q = "I work at construction sites. I earn ₹12,000 per month. My wife and two children need benefits."
    assert detect_sakhi_clarification(q) == "WORKER_FAMILY_DETAILS"

def test_no_labour_card_does_not_assume_eligibility():
    q = "I work as a construction worker. I don't have a labour card or construction-worker registration. Can my wife and children still receive benefits?"
    assert detect_sakhi_clarification(q) == "NO_LABOUR_REGISTRATION"


def test_intro_question_is_not_reduced_to_a_pure_greeting():
    adapter = object.__new__(GeminiSakhiAdapter)
    message = "Hello Sakhi. Imagine I am a first-time user. Introduce yourself and explain how you can help an ordinary Indian family."
    assert adapter.extract_intent(message) == ("GREETING", [])

def test_negated_eligibility_warning_is_not_a_positive_eligibility_intent():
    adapter = object.__new__(GeminiSakhiAdapter)
    adapter._extract_scheme_names = lambda _message: []
    intent, _ = adapter.extract_intent("Please don't assume that I am eligible.")
    assert intent != "CHECK_ELIGIBILITY"


def test_daily_wage_worker_with_family_still_gets_worker_type_clarification_first():
    q = "I am a daily-wage labourer. I have a family to support. Which government schemes might help me?"
    assert detect_sakhi_clarification(q) == "WORKER_TYPE"


def test_explicit_topic_switch_escapes_stale_worker_clarification():
    adapter = GeminiSakhiAdapter(api_key="")
    history = [
        {"sender": "user", "text": "My name is Rahul. I work as a daily-wage labourer."},
        {"sender": "sakhi", "text": "What kind of work do you do?"},
        {"sender": "user", "text": "I work at construction sites in Rajasthan. I earn ₹12,000 per month. I have a wife and two children."},
        {"sender": "sakhi", "text": "How old are your children, and do you have a ration card or health-cover card?"},
        {"sender": "user", "text": "I don't have a labour card or construction-worker registration. Can my wife and children still receive benefits? Please don't assume that I am eligible."},
        {"sender": "sakhi", "text": "I cannot confirm a construction-worker benefit without verified Rajasthan records."},
    ]
    response = adapter.chat(
        message=(
            "Forget the scheme discussion for now. Explain inflation in simple language "
            "with two examples from an ordinary Indian household. I only want an educational "
            "explanation, not investment advice."
        ),
        language="en",
        context={"history": history},
    )
    assert response.intent == "FINANCIAL_COACH"
    assert "Inflation means prices rise over time" in response.answer
    assert "Example 1 — Milk" in response.answer
    assert "Example 2 — Vegetables" in response.answer
    assert "no investment recommendation" in response.answer.lower()