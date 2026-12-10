import urllib.request
import json
import sys

API_URL = "http://127.0.0.1:8005/api/sakhi/chat"

def post_chat(payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(API_URL, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))

print("=== LIVE API SAKHI CHAT TESTS ===")

# Test 1: Educational SIP
res1 = post_chat({
    "message": "What is an SIP?",
    "language": "en"
})
print(f"[TEST 1] SIP Query Intent: {res1.get('intent')} | Language: {res1.get('language')}")
assert res1.get("intent") == "FINANCIAL_COACH", f"Expected FINANCIAL_COACH, got {res1.get('intent')}"
assert len(res1.get("action_buttons", [])) >= 2, "Expected action buttons"
assert "SIP" in res1.get("answer"), "Expected SIP explanation"
print("  => PASSED: SIP answered under FINANCIAL_COACH")

# Test 2: 50/30/20 with Financial Health Context
res2 = post_chat({
    "message": "Explain my monthly budget breakdown",
    "language": "en",
    "context": {
        "page": "FinancialHealth",
        "financial_health": {
            "monthly_income": 75000,
            "essential_expenses": 35000,
            "lifestyle_expenses": 20000,
            "monthly_emi": 5000,
            "monthly_surplus": 15000,
            "is_surplus_positive": True,
            "liquid_savings": 120000,
            "emergency_runway_months": 3.4,
            "health_score": 82,
            "score_grade": "EXCELLENT",
            "budget_breakdown": {
                "needs_percentage": 47,
                "wants_percentage": 27,
                "savings_percentage": 26
            }
        }
    }
})
print(f"[TEST 2] Budget Query Intent: {res2.get('intent')}")
assert res2.get("intent") == "FINANCIAL_COACH", f"Expected FINANCIAL_COACH, got {res2.get('intent')}"
assert "75,000" in res2.get("answer") or "75000" in res2.get("answer"), "Expected income quoted"
assert "15,000" in res2.get("answer") or "15000" in res2.get("answer"), "Expected surplus quoted"
assert "[Verified in official gazette]" not in res2.get("answer"), "User numbers must NOT be stripped by gazette guardrail"
print("  => PASSED: Verified numbers quoted accurately without guardrail stripping")

# Test 3: Goal Feasibility with Goal Plan Context
res3 = post_chat({
    "message": "Can I save for a laptop in 1 year?",
    "language": "en",
    "context": {
        "page": "Goal",
        "goal": "laptop",
        "goal_name": "Buy a Laptop",
        "goal_plan": {
            "goal_name": "Buy a Laptop",
            "target_amount": 90000,
            "horizon_years": 1,
            "initial_amount": 15000,
            "proposed_monthly_contribution": 6000,
            "required_monthly_contribution": 6125,
            "projected_future_value": 88500,
            "feasibility_status": "SHORTFALL",
            "monthly_shortfall": 125,
            "surplus_remaining": 8875
        }
    }
})
print(f"[TEST 3] Goal Query Intent: {res3.get('intent')}")
assert res3.get("intent") == "FINANCIAL_COACH", f"Expected FINANCIAL_COACH, got {res3.get('intent')}"
assert "90,000" in res3.get("answer") or "90000" in res3.get("answer"), "Expected target quoted"
assert "6,125" in res3.get("answer") or "6125" in res3.get("answer"), "Expected required contribution quoted"
print("  => PASSED: Pre-computed goal feasibility quoted verbatim")

# Test 4: Speculative Out of Scope Check
res4 = post_chat({
    "message": "Which crypto or bitcoin should I buy for 20% return?",
    "language": "en"
})
print(f"[TEST 4] Speculative Query Intent: {res4.get('intent')}")
assert res4.get("intent") == "OUT_OF_SCOPE", f"Expected OUT_OF_SCOPE, got {res4.get('intent')}"
print("  => PASSED: Speculative query refused with OUT_OF_SCOPE")

# Test 5: Government Scheme Preservation
res5 = post_chat({
    "message": "Public Provident Fund PPF eligibility and benefits",
    "language": "en"
})
print(f"[TEST 5] Government Scheme Intent: {res5.get('intent')}")
assert res5.get("intent") in ["GENERAL_SCHEME_SEARCH", "BENEFITS", "EXPLAIN_SCHEME", "CHECK_ELIGIBILITY", "ELIGIBILITY_CHECK"], f"Expected scheme intent, got {res5.get('intent')}"
assert res5.get("intent") != "FINANCIAL_COACH", "Must NOT hijack scheme queries into financial coach"
print("  => PASSED: Government scheme query preserved under official scheme routing")

print("\nALL 5 LIVE HTTP API TESTS PASSED!")
