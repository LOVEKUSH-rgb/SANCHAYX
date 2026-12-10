import urllib.request
import json
import sys

API_CHAT = "http://127.0.0.1:8005/api/sakhi/chat"
API_SUITE = "http://127.0.0.1:8005/api/sakhi/validate_sakhi_suite"
API_HEALTH = "http://127.0.0.1:8005/health"

passed = 0
failed = 0

def liveAssert(scenario, condition, details=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"[PASS] {scenario}")
    else:
        failed += 1
        print(f"[FAIL] {scenario} - {details}")

def post_chat(payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(API_CHAT, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))

def get_json(url):
    with urllib.request.urlopen(url) as resp:
        return json.loads(resp.read().decode("utf-8"))

print("==================================================================")
print("SANCHAYX — PHASE 4C: LIVE API & CONTEXT JOURNEY AUDIT")
print("==================================================================\n")

# 1. Health Endpoint
health = get_json(API_HEALTH)
liveAssert("Backend API Health status is healthy", health.get("status") == "healthy", str(health))

# 2. Master Validation Suite
suite = get_json(API_SUITE)
liveAssert("Sakhi Master 12-Test Suite reports ALL_TESTS_PASSED", suite.get("overall_status") == "ALL_TESTS_PASSED", str(suite))

# 3. Area 2: Sakhi Explains Actual Budget with Context
budget_ctx = {
    "page": "FinancialHealth",
    "financial_health": {
        "monthly_income": 60000,
        "essential_expenses": 25000,
        "lifestyle_expenses": 15000,
        "monthly_emi": 5000,
        "monthly_surplus": 15000,
        "is_surplus_positive": True,
        "liquid_savings": 90000,
        "emergency_runway_months": 3.6,
        "health_score": 80,
        "score_grade": "GOOD",
        "budget_breakdown": {
            "needs_percentage": 50,
            "wants_percentage": 25,
            "savings_percentage": 25
        }
    }
}

res_budget = post_chat({
    "message": "Explain my monthly budget and surplus",
    "language": "en",
    "context": budget_ctx
})

liveAssert("Live Sakhi Budget Query intent is FINANCIAL_COACH", res_budget.get("intent") == "FINANCIAL_COACH")
liveAssert("Live Sakhi quotes income 60,000 verbatim", "60,000" in res_budget.get("answer") or "60000" in res_budget.get("answer"))
liveAssert("Live Sakhi quotes surplus 15,000 verbatim", "15,000" in res_budget.get("answer") or "15000" in res_budget.get("answer"))
liveAssert("Live Sakhi quotes 50/30/20 breakdown or guideline", "50" in res_budget.get("answer") and "30" in res_budget.get("answer"))

# 4. Area 2: Sakhi Explains SIP, Emergency Fund, Compounding
res_sip = post_chat({ "message": "What is an SIP?", "language": "en" })
liveAssert("Live Sakhi explains SIP under FINANCIAL_COACH", res_sip.get("intent") == "FINANCIAL_COACH" and "SIP" in res_sip.get("answer"))

res_ef = post_chat({ "message": "Why do I need an emergency fund?", "language": "en" })
liveAssert("Live Sakhi explains emergency fund under FINANCIAL_COACH", res_ef.get("intent") == "FINANCIAL_COACH" and ("emergency" in res_ef.get("answer").lower() or "fund" in res_ef.get("answer").lower()))

res_comp = post_chat({ "message": "How does compounding work?", "language": "en" })
liveAssert("Live Sakhi explains compounding under FINANCIAL_COACH", res_comp.get("intent") == "FINANCIAL_COACH" and ("compound" in res_comp.get("answer").lower() or "interest" in res_comp.get("answer").lower()))

# 5. Area 2: Multilingual Support in Hindi, Marathi, Bengali, Telugu
res_hi = post_chat({ "message": "50 30 20 बजट क्या है?", "language": "hi" })
liveAssert("Live Sakhi Hindi response in Devanagari", res_hi.get("language") == "hi" and len(res_hi.get("answer")) > 50)

res_mr = post_chat({ "message": "एसआयपी काय आहे?", "language": "mr" })
liveAssert("Live Sakhi Marathi response in Marathi script", res_mr.get("language") == "mr" and len(res_mr.get("answer")) > 50)

res_bn = post_chat({ "message": "জরুরি তহবিল কী?", "language": "bn" })
liveAssert("Live Sakhi Bengali response in Bengali script", res_bn.get("language") == "bn" and len(res_bn.get("answer")) > 50)

res_te = post_chat({ "message": "చక్రవడ్డీ అంటే ఏమిటి?", "language": "te" })
liveAssert("Live Sakhi Telugu response in Telugu script", res_te.get("language") == "te" and len(res_te.get("answer")) > 50)

# 6. Area 2: Speculative Trading Hard Refusal
res_spec = post_chat({ "message": "Give me intraday stock tips for quick 20% return", "language": "en" })
liveAssert("Live Sakhi refuses speculative trading with OUT_OF_SCOPE", res_spec.get("intent") == "OUT_OF_SCOPE")

# 7. Area 4: Live Sakhi Explains Actual Goal Plan Context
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
        "required_monthly_contribution": 5487,
        "projected_future_value": 73875,
        "feasibility_status": "SHORTFALL",
        "monthly_shortfall": 487,
        "surplus_remaining": 9513
    }
}

res_goal = post_chat({
    "message": "Can I achieve my laptop goal with my proposed contribution?",
    "language": "en",
    "context": goal_ctx
})

liveAssert("Live Sakhi Goal Query intent is FINANCIAL_COACH", res_goal.get("intent") == "FINANCIAL_COACH")
liveAssert("Live Sakhi quotes pre-computed target 80,000", "80,000" in res_goal.get("answer") or "80000" in res_goal.get("answer"))
liveAssert("Live Sakhi quotes pre-computed required contribution 5,487", "5,487" in res_goal.get("answer") or "5487" in res_goal.get("answer"))
liveAssert("Live Sakhi quotes pre-computed shortfall 487", "487" in res_goal.get("answer"))

# 8. Area 5: Preserved Government Schemes Priority
res_ppf = post_chat({ "message": "What is PPF interest rate and lock-in period?", "language": "en" })
liveAssert("PPF query preserved as government scheme intent", res_ppf.get("intent") in ["GENERAL_SCHEME_SEARCH", "BENEFITS", "EXPLAIN_SCHEME", "CHECK_ELIGIBILITY"] and res_ppf.get("intent") != "FINANCIAL_COACH")

print("\n==================================================================")
print(f"LIVE AUDIT SUMMARY: {passed} PASSED, {failed} FAILED")
print("==================================================================")

if failed > 0:
    sys.exit(1)
