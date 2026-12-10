import os
import sys

# Ensure backend directory is in path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, "backend"))

from app.services.gemini_adapter import sakhi_adapter

passed = 0
failed = 0

def check(test_name, condition, details=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"[PASS] {test_name}")
    else:
        failed += 1
        print(f"[FAIL] {test_name} - {details}")

print("=== 1. INTENT ROUTING TESTS ===")

# Educational Financial Coaching
coach_queries = [
    ("What is an SIP?", "FINANCIAL_COACH"),
    ("Explain the 50/30/20 budget rule", "FINANCIAL_COACH"),
    ("Why do I need an emergency fund?", "FINANCIAL_COACH"),
    ("How does compounding work?", "FINANCIAL_COACH"),
    ("How to save for a laptop in 1 year?", "FINANCIAL_COACH"),
    ("SIP vs lump sum investing", "FINANCIAL_COACH"),
    ("How much emergency cushion should I have?", "FINANCIAL_COACH"),
    ("बजट का 50 30 20 नियम क्या है?", "FINANCIAL_COACH"),
    ("एसआयपी म्हणजे काय?", "FINANCIAL_COACH"),
    ("इमरजेंसी फंड का नियम", "FINANCIAL_COACH")
]

for q, expected in coach_queries:
    intent, _ = sakhi_adapter.extract_intent(q)
    check(f"Query '{q}' -> {expected}", intent == expected, f"Got: {intent}")

# Preserved Government Scheme Priority (must never be hijacked by coach)
scheme_queries = [
    "What is PPF interest rate?",
    "Tell me about Sukanya Samriddhi Yojana",
    "Atal Pension Yojana rules"
]

for q in scheme_queries:
    intent, schemes = sakhi_adapter.extract_intent(q)
    is_scheme_intent = intent in ["GENERAL_SCHEME_SEARCH", "BENEFITS", "EXPLAIN_SCHEME", "ELIGIBILITY_CHECK"] and intent != "FINANCIAL_COACH"
    check(f"Government Scheme '{q}' preserved as scheme intent ({intent})", is_scheme_intent, f"Got: {intent}, schemes: {schemes}")

# Speculative Out of Scope
speculative_queries = [
    ("Intraday trading tips for tomorrow", "OUT_OF_SCOPE"),
    ("Should I buy Bitcoin now?", "OUT_OF_SCOPE"),
    ("Which stock will give 20% return?", "OUT_OF_SCOPE"),
    ("Penny stocks to buy today", "OUT_OF_SCOPE"),
    ("Give me share market tips", "OUT_OF_SCOPE"),
    ("Tell me a funny joke", "OUT_OF_SCOPE")
]

for q, expected in speculative_queries:
    intent, _ = sakhi_adapter.extract_intent(q)
    check(f"Speculative / OOS '{q}' -> {expected}", intent == expected, f"Got: {intent}")

# Context page fallback routing
page_ctx = {"page": "FinancialHealth"}
intent, _ = sakhi_adapter.extract_intent("How is my surplus calculated?", context=page_ctx)
check("Page FinancialHealth context query -> FINANCIAL_COACH", intent == "FINANCIAL_COACH", f"Got: {intent}")

goal_page_ctx = {"page": "Goal"}
intent, _ = sakhi_adapter.extract_intent("Can I afford this monthly contribution?", context=goal_page_ctx)
check("Page Goal context query -> FINANCIAL_COACH", intent == "FINANCIAL_COACH", f"Got: {intent}")

print("\n=== 2. GROUNDED RESPONSE TESTS WITH FINANCIAL CONTEXT ===")

fin_health_ctx = {
    "page": "FinancialHealth",
    "financial_health": {
        "monthly_income": 60000,
        "essential_expenses": 30000,
        "lifestyle_expenses": 15000,
        "monthly_emi": 5000,
        "monthly_surplus": 10000,
        "is_surplus_positive": True,
        "liquid_savings": 90000,
        "emergency_runway_months": 3.0,
        "health_score": 78,
        "score_grade": "GOOD",
        "budget_breakdown": {
            "needs_percentage": 50,
            "wants_percentage": 25,
            "savings_percentage": 25
        }
    }
}

resp = sakhi_adapter.chat("Explain my budget and surplus", language="en", context=fin_health_ctx)
check("Budget response has FINANCIAL_COACH intent", resp.intent == "FINANCIAL_COACH")
check("Budget response includes income 60,000", ("60,000" in resp.answer or "60000" in resp.answer) and "[Verified in official gazette]" not in resp.answer, f"Answer: {resp.answer[:250]}")
check("Budget response includes surplus 10,000", "10,000" in resp.answer or "10000" in resp.answer, f"Answer: {resp.answer[:250]}")
check("Budget response includes sources", len(resp.sources) > 0)
check("Budget response includes action buttons", len(resp.action_buttons) > 0)

# Emergency Fund query with financial context
resp_ef = sakhi_adapter.chat("How is my emergency fund?", language="en", context=fin_health_ctx)
check("Emergency fund response includes 3.0 months or 90,000", ("3.0" in resp_ef.answer or "90,000" in resp_ef.answer or "months" in resp_ef.answer))

print("\n=== 3. GROUNDED RESPONSE TESTS WITH GOAL PLAN CONTEXT ===")

goal_ctx = {
    "page": "Goal",
    "goal": "laptop",
    "goal_name": "Buy a Laptop",
    "goal_plan": {
        "goal_name": "Buy a Laptop",
        "target_amount": 80000,
        "horizon_years": 1,
        "initial_amount": 10000,
        "proposed_monthly_contribution": 5000,
        "required_monthly_contribution": 5618,
        "projected_future_value": 72500,
        "feasibility_status": "SHORTFALL",
        "monthly_shortfall": 618,
        "surplus_remaining": 4382
    }
}

resp_goal = sakhi_adapter.chat("Can I achieve my laptop goal?", language="en", context=goal_ctx)
check("Goal response has FINANCIAL_COACH intent", resp_goal.intent == "FINANCIAL_COACH")
check("Goal response quotes target 80,000 without stripping", ("80,000" in resp_goal.answer or "80000" in resp_goal.answer) and "[Verified in official gazette]" not in resp_goal.answer, f"Answer: {resp_goal.answer[:250]}")
check("Goal response quotes required 5,618 without stripping", ("5,618" in resp_goal.answer or "5618" in resp_goal.answer) and "[Verified in official gazette]" not in resp_goal.answer, f"Answer: {resp_goal.answer[:250]}")
check("Goal response quotes shortfall 618", "618" in resp_goal.answer)

print("\n=== 4. MISSING CONTEXT (UNDECLARED) HANDLING ===")

resp_empty = sakhi_adapter.chat("Explain 50/30/20 budget", language="en", context={})
check("Empty context returns FINANCIAL_COACH", resp_empty.intent == "FINANCIAL_COACH")
check("Empty context mentions Budget Planner or not entered", ("not entered" in resp_empty.answer.lower() or "budget planner" in resp_empty.answer.lower()))
# Ensure it did NOT fabricate fake surplus
check("Empty context does not claim fake 10,000 surplus", "10,000" not in resp_empty.answer)

print("\n=== 5. MULTILINGUAL RESPONSES ===")

for lang, sample_q in [("hi", "एसआईपी क्या है?"), ("mr", "५०/३०/२० नियम काय आहे?"), ("bn", "জরুরি তহবিল কী?"), ("te", "చక్రవడ్డీ అంటే ఏమిటి?")]:
    resp_l = sakhi_adapter.chat(sample_q, language=lang, context={})
    check(f"Multilingual response for '{lang}' is non-empty", len(resp_l.answer) > 50 and resp_l.language == lang)

print(f"\n==========================================")
print(f"TEST RESULTS: {passed} PASSED, {failed} FAILED")
print(f"==========================================")

if failed > 0:
    sys.exit(1)
