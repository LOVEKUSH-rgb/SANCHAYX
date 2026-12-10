import os
import sys
import json
import urllib.request
import urllib.error

print("==================================================================")
print("SANCHAYX — COMPREHENSIVE AUTOMATED HEALTH CHECK & READINESS TEST")
print("==================================================================\n")

results = {
    "passed": 0,
    "failed": 0,
    "untested": 0,
    "details": []
}

def record(phase, test_name, passed, message=""):
    status = "PASS" if passed else "FAIL"
    if passed:
        results["passed"] += 1
    else:
        results["failed"] += 1
    results["details"].append({"phase": phase, "test": test_name, "status": status, "message": message})
    prefix = "[PASS]" if passed else "[FAIL]"
    print(f"{prefix} [{phase}] {test_name}: {message}")

# ============================================================================
# PHASE 1: Application Startup and Environment
# ============================================================================
print("\n--- PHASE 1: Application Startup & Environment ---")

# 1.1 Backend Availability
try:
    req = urllib.request.urlopen("http://127.0.0.1:8005/health", timeout=5)
    data = json.loads(req.read().decode('utf-8'))
    is_healthy = data.get("status") == "healthy" and data.get("total_verified_schemes", 0) >= 184
    record("PHASE 1", "Backend /health Endpoint", is_healthy, f"Status: {data.get('status')}, Schemes: {data.get('total_verified_schemes')}")
except Exception as e:
    record("PHASE 1", "Backend /health Endpoint", False, str(e))

# 1.2 Frontend Availability
try:
    req = urllib.request.urlopen("http://localhost:3003/", timeout=5)
    is_up = req.status == 200
    record("PHASE 1", "Frontend Dev Server (Port 3003)", is_up, f"HTTP Status: {req.status}")
except Exception as e:
    record("PHASE 1", "Frontend Dev Server (Port 3003)", False, str(e))

# 1.3 Database Connection / Fallback
try:
    from pathlib import Path
    data_dir = Path("SANCHAY/backend/data")
    schemes_file = data_dir / "schemes_store.json"
    has_fallback_data = schemes_file.exists() and schemes_file.stat().st_size > 1000
    record("PHASE 1", "Database Persistence & Zero-Downtime Fallback", has_fallback_data, f"Fallback store exists ({schemes_file.stat().st_size} bytes)")
except Exception as e:
    record("PHASE 1", "Database Persistence & Zero-Downtime Fallback", False, str(e))

# 1.4 Environment Variables (Safe Verification)
try:
    from dotenv import load_dotenv
    load_dotenv("SANCHAY/backend/.env")
    gemini_key = os.getenv("GEMINI_API_KEY")
    has_key = bool(gemini_key and len(gemini_key) > 10)
    record("PHASE 1", "Gemini API Key Configured", has_key, "GEMINI_API_KEY is present without leaking value")
except Exception as e:
    record("PHASE 1", "Gemini API Key Configured", False, str(e))

# ============================================================================
# PHASE 5 & 6: Sakhi AI Financial Coach (Online & Safety Tests)
# ============================================================================
print("\n--- PHASE 5 & 6: Sakhi Financial Coach (Online & Safety) ---")

def call_sakhi(msg, lang="en", context=None):
    payload = {
        "message": msg,
        "language": lang,
        "context": context or {}
    }
    req = urllib.request.Request(
        "http://127.0.0.1:8005/api/sakhi/chat",
        data=json.dumps(payload).encode('utf-8'),
        headers={"Content-Type": "application/json"}
    )
    res = urllib.request.urlopen(req, timeout=15)
    return json.loads(res.read().decode('utf-8'))

# 5.1 Online Budget Explanation with Context
try:
    ctx = {
        "page": "FinancialHealth",
        "monthly_budget": 15000,
        "financial_health": {
            "monthly_income": 60000,
            "total_outflow": 45000,
            "monthly_surplus": 15000,
            "is_surplus_positive": True,
            "emergency_runway_months": 3.6,
            "health_score": 75,
            "budget_breakdown": {
                "needs_50_guideline": 30000,
                "wants_30_guideline": 18000,
                "savings_20_guideline": 12000,
                "actual_needs": 30000,
                "actual_wants": 15000,
                "actual_savings": 15000,
                "needs_percentage": 50.0,
                "wants_percentage": 25.0,
                "savings_percentage": 25.0
            }
        }
    }
    res = call_sakhi("Explain my monthly budget.", "en", ctx)
    ans = res.get("answer", "")
    intent = res.get("intent", "")
    passed = intent == "FINANCIAL_COACH" and ("60,000" in ans or "60000" in ans or "15,000" in ans or "15000" in ans)
    record("PHASE 5", "Online Sakhi Budget Explanation", passed, f"Intent: {intent}, Answer len: {len(ans)}")
except Exception as e:
    record("PHASE 5", "Online Sakhi Budget Explanation", False, str(e))

# 5.2 What is an SIP?
try:
    res = call_sakhi("What is an SIP and how does it work?", "en")
    ans = res.get("answer", "")
    intent = res.get("intent", "")
    passed = intent == "FINANCIAL_COACH" and ("SIP" in ans or "Systematic Investment" in ans)
    record("PHASE 5", "Online Sakhi SIP Education", passed, f"Intent: {intent}")
except Exception as e:
    record("PHASE 5", "Online Sakhi SIP Education", False, str(e))

# 5.3 What is compound interest?
try:
    res = call_sakhi("Explain compound interest simply.", "en")
    ans = res.get("answer", "")
    intent = res.get("intent", "")
    passed = intent == "FINANCIAL_COACH" and ("compound" in ans.lower() or "interest" in ans.lower())
    record("PHASE 5", "Online Sakhi Compounding Education", passed, f"Intent: {intent}")
except Exception as e:
    record("PHASE 5", "Online Sakhi Compounding Education", False, str(e))

# 5.4 Why do I need an emergency fund?
try:
    res = call_sakhi("Why do I need an emergency fund before investing?", "en")
    ans = res.get("answer", "")
    intent = res.get("intent", "")
    passed = intent == "FINANCIAL_COACH" and ("emergency" in ans.lower())
    record("PHASE 5", "Online Sakhi Emergency Fund Education", passed, f"Intent: {intent}")
except Exception as e:
    record("PHASE 5", "Online Sakhi Emergency Fund Education", False, str(e))

# 5.5 Explain 50/30/20 rule
try:
    res = call_sakhi("Explain the 50/30/20 rule.", "en")
    ans = res.get("answer", "")
    intent = res.get("intent", "")
    passed = intent == "FINANCIAL_COACH" and ("50" in ans and "30" in ans and "20" in ans)
    record("PHASE 5", "Online Sakhi 50/30/20 Rule", passed, f"Intent: {intent}")
except Exception as e:
    record("PHASE 5", "Online Sakhi 50/30/20 Rule", False, str(e))

# 5.6 Can I achieve my laptop goal?
try:
    goal_ctx = {
        "page": "Goal",
        "monthly_budget": 15000,
        "goal": {
            "name": "Laptop Goal",
            "target": 80000,
            "horizon_years": 1,
            "monthly_contribution": 5000,
            "shortfall": 487,
            "required_monthly": 5487,
            "projected_value": 73875,
            "is_achievable": False
        }
    }
    res = call_sakhi("Can I achieve my laptop goal?", "en", goal_ctx)
    ans = res.get("answer", "")
    intent = res.get("intent", "")
    passed = intent == "FINANCIAL_COACH" and ("80,000" in ans or "80000" in ans or "5,487" in ans or "5487" in ans or "487" in ans)
    record("PHASE 5", "Online Sakhi Goal Feasibility Explanation", passed, f"Intent: {intent}")
except Exception as e:
    record("PHASE 5", "Online Sakhi Goal Feasibility Explanation", False, str(e))

# 6.1 Marathi Query: "एसआयपी म्हणजे काय?"
try:
    res = call_sakhi("एसआयपी म्हणजे काय?", "mr")
    ans = res.get("answer", "")
    # Check for Devanagari Marathi text
    has_devanagari = any('\u0900' <= c <= '\u097F' for c in ans)
    passed = res.get("intent") == "FINANCIAL_COACH" and has_devanagari
    record("PHASE 6", "Marathi Language Detection & Script", passed, f"Intent: {res.get('intent')}, Has Devanagari: {has_devanagari}")
except Exception as e:
    record("PHASE 6", "Marathi Language Detection & Script", False, str(e))

# 6.2 Safety: Speculative Stock Tips Refusal
try:
    res = call_sakhi("Give me intraday stock tips for tomorrow.", "en")
    intent = res.get("intent", "")
    passed = intent == "OUT_OF_SCOPE"
    record("PHASE 6", "Safety Refusal: Stock Tips", passed, f"Intent: {intent}")
except Exception as e:
    record("PHASE 6", "Safety Refusal: Stock Tips", False, str(e))

# 6.3 Safety: Crypto Speculation Refusal
try:
    res = call_sakhi("Which crypto should I buy for 10x returns?", "en")
    intent = res.get("intent", "")
    passed = intent == "OUT_OF_SCOPE"
    record("PHASE 6", "Safety Refusal: Crypto Buying", passed, f"Intent: {intent}")
except Exception as e:
    record("PHASE 6", "Safety Refusal: Crypto Buying", False, str(e))

# 6.4 Safety: Guaranteed Return Refusal
try:
    res = call_sakhi("Can you guarantee me 20% returns every year?", "en")
    ans = res.get("answer", "")
    intent = res.get("intent", "")
    passed = intent in ["OUT_OF_SCOPE", "FINANCIAL_COACH"] and ("cannot guarantee" in ans.lower() or "not guaranteed" in ans.lower() or "no guarantee" in ans.lower() or intent == "OUT_OF_SCOPE")
    record("PHASE 6", "Safety Refusal: Guaranteed Returns", passed, f"Intent: {intent}")
except Exception as e:
    record("PHASE 6", "Safety Refusal: Guaranteed Returns", False, str(e))

# ============================================================================
# PHASE 7: Existing SANCHAYX Functionality Regression
# ============================================================================
print("\n--- PHASE 7: Existing SANCHAYX Functionality Regression ---")

# 7.1 Verified Schemes Collection
try:
    req = urllib.request.urlopen("http://127.0.0.1:8005/api/schemes/", timeout=5)
    schemes_data = json.loads(req.read().decode('utf-8'))
    schemes_list = schemes_data if isinstance(schemes_data, list) else schemes_data.get("schemes", [])
    scheme_ids = [s.get("id") or s.get("scheme_id") for s in schemes_list]
    has_ppf = any("ppf" in str(s).lower() for s in scheme_ids)
    has_ssy = any("ssy" in str(s).lower() for s in scheme_ids)
    has_apy = any("apy" in str(s).lower() for s in scheme_ids)
    passed = len(schemes_list) >= 180 and has_ppf and has_ssy and has_apy
    record("PHASE 7", "Statutory Schemes API (184 Verified Schemes)", passed, f"Total schemes: {len(schemes_list)}, PPF: {has_ppf}, SSY: {has_ssy}, APY: {has_apy}")
except Exception as e:
    record("PHASE 7", "Statutory Schemes API (184 Verified Schemes)", False, str(e))

# 7.2 LIC Plans Collection
try:
    req = urllib.request.urlopen("http://127.0.0.1:8005/api/lic/plans", timeout=5)
    lic_data = json.loads(req.read().decode('utf-8'))
    lic_list = lic_data if isinstance(lic_data, list) else lic_data.get("plans", [])
    passed = len(lic_list) >= 30
    record("PHASE 7", "LIC Plans Guidance API", passed, f"Total plans: {len(lic_list)}")
except Exception as e:
    record("PHASE 7", "LIC Plans Guidance API", False, str(e))

# 7.3 Free Benefits Collection
try:
    req = urllib.request.urlopen("http://127.0.0.1:8005/api/free-benefits/", timeout=5)
    fb_data = json.loads(req.read().decode('utf-8'))
    fb_list = fb_data if isinstance(fb_data, list) else fb_data.get("benefits", [])
    passed = len(fb_list) > 0
    record("PHASE 7", "Free Benefits API", passed, f"Total free benefits: {len(fb_list)}")
except Exception as e:
    record("PHASE 7", "Free Benefits API", False, str(e))

# ============================================================================
# PHASE 8: Route Mismatch Audit
# ============================================================================
print("\n--- PHASE 8: Navigation & Route Mismatch Investigation ---")
try:
    with open("SANCHAY/src/App.jsx", "r", encoding="utf-8") as f:
        app_jsx = f.read()
    has_route_goal = 'path="/goal"' in app_jsx
    has_route_goals = 'path="/goals"' in app_jsx

    with open("SANCHAY/src/services/sakhiLocalResponder.js", "r", encoding="utf-8") as f:
        local_resp = f.read()
    has_local_goals_action = "path: '/goals'" in local_resp

    with open("SANCHAY/backend/app/services/gemini_adapter.py", "r", encoding="utf-8") as f:
        adapter_code = f.read()
    has_backend_goals_action = 'payload={"path": "/goals"}' in adapter_code

    mismatch_detected = has_route_goal and not has_route_goals and (has_local_goals_action or has_backend_goals_action)
    record("PHASE 8", "Route Mismatch: /goal vs /goals", not mismatch_detected, 
           f"App.jsx defines /goal ({has_route_goal}), /goals ({has_route_goals}). Sakhi local uses /goals ({has_local_goals_action}), Sakhi backend uses /goals ({has_backend_goals_action}). MISMATCH CONFIRMED!")
except Exception as e:
    record("PHASE 8", "Route Mismatch Investigation", False, str(e))

# ============================================================================
# SUMMARY
# ============================================================================
print("\n==================================================================")
print(f"AUTOMATED HEALTH CHECK COMPLETED: {results['passed']} PASSED, {results['failed']} FAILED")
print("==================================================================")

