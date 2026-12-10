import json

# Test script for financial coach evidence block assembly and deterministic fallback
def build_coach_evidence(message, context=None):
    context = context or {}
    fin_health = context.get("financial_health") if isinstance(context.get("financial_health"), dict) else None
    goal_plan = context.get("goal_plan") if isinstance(context.get("goal_plan"), dict) else None
    page = context.get("page", "Landing")
    
    # 1. Budget Facts & Missing Value Handling
    has_income_data = False
    if fin_health and fin_health.get("monthly_income") is not None:
        inc = fin_health.get("monthly_income", 0)
        if inc > 0:
            monthly_income_str = f"₹{inc:,.0f}/month (Declared by user)"
            has_income_data = True
        else:
            monthly_income_str = "₹0 (Confirmed zero income)"
            has_income_data = True
    else:
        monthly_income_str = "Not yet entered in Budget Planner (Undeclared / Unknown)"
        
    essential_str = f"₹{fin_health.get('essential_expenses', 0):,.0f}/month" if has_income_data else "Not specified"
    lifestyle_str = f"₹{fin_health.get('lifestyle_expenses', 0):,.0f}/month" if has_income_data else "Not specified"
    
    if has_income_data:
        emi_val = fin_health.get("monthly_emi", 0)
        emi_str = "₹0/month (Confirmed: Zero active EMI debt)" if emi_val == 0 else f"₹{emi_val:,.0f}/month"
        surplus_val = fin_health.get("monthly_surplus", 0)
        surplus_status = "Positive surplus available for savings & goals" if fin_health.get("is_surplus_positive") else "Zero or negative surplus (Optimization required)"
        surplus_str = f"₹{surplus_val:,.0f}/month ({surplus_status})"
        
        liquid = fin_health.get("liquid_savings")
        if liquid is not None:
            if liquid == 0:
                runway_str = "0.0 months (Confirmed: ₹0 liquid savings declared)"
            else:
                runway_str = f"{fin_health.get('emergency_runway_months', 0):.1f} months of essential living expenses (from ₹{liquid:,.0f} liquid savings)"
        else:
            runway_str = "Unknown (Liquid savings not declared - never assume zero or vulnerable without data)"
            
        health_score_str = f"{fin_health.get('health_score', 0)} / 100 ({fin_health.get('score_grade', 'UNSPECIFIED')})"
        
        bb = fin_health.get("budget_breakdown")
        if bb:
            breakdown_str = f"Needs: {bb.get('needs_percentage', 0)}% (Guideline: 50%), Wants: {bb.get('wants_percentage', 0)}% (Guideline: 30%), Savings: {bb.get('savings_percentage', 0)}% (Guideline: 20%)"
        else:
            breakdown_str = "Breakdown pending"
    else:
        emi_str = "Not specified"
        surplus_str = "Unknown (Income not declared)"
        runway_str = "Unknown (Liquid savings not declared - never assume zero without data)"
        health_score_str = "Not calculated yet (Requires budget inputs)"
        breakdown_str = "Not calculated yet"

    # 2. Goal Plan Facts & Missing Value Handling
    has_goal_plan = False
    if goal_plan and isinstance(goal_plan, dict) and goal_plan.get("target_amount", 0) > 0:
        has_goal_plan = True
        goal_name = goal_plan.get("goal_name", "Financial Milestone")
        target_amount = f"₹{goal_plan.get('target_amount', 0):,.0f}"
        horizon_years = f"{goal_plan.get('horizon_years', 0)} years"
        initial_savings = f"₹{goal_plan.get('initial_amount', 0):,.0f}"
        proposed_contribution = f"₹{goal_plan.get('proposed_monthly_contribution', 0):,.0f}/month"
        required_contribution = f"₹{goal_plan.get('required_monthly_contribution', 0):,.0f}/month (Pre-computed mathematically by Sanchay engine)"
        projected_future_value = f"₹{goal_plan.get('projected_future_value', 0):,.0f}"
        feasibility_status = goal_plan.get("feasibility_status", "UNKNOWN")
        monthly_shortfall = f"₹{goal_plan.get('monthly_shortfall', 0):,.0f}/month" if goal_plan.get("monthly_shortfall") else "None (Target achievable with proposed contribution)"
        surplus_remaining = f"₹{goal_plan.get('surplus_remaining', 0):,.0f}/month" if goal_plan.get("surplus_remaining") is not None else "Unknown"
        goal_notes = "Target feasibility pre-computed by Sanchay engine"
    else:
        has_goal_plan = False
        goal_name = None
        target_amount = None
        horizon_years = None
        initial_savings = None
        proposed_contribution = None
        required_contribution = None
        projected_future_value = None
        feasibility_status = None
        monthly_shortfall = None
        surplus_remaining = None
        goal_notes = f"User selected goal category '{context.get('goal_name', context.get('goal'))}', but has not simulated target corpus in Goal Simulator yet." if context.get("goal") else "No milestone goal selected or simulated yet."

    evidence = {
        "user_budget_facts": {
            "has_budget_data": has_income_data,
            "monthly_income": monthly_income_str,
            "essential_expenses": essential_str,
            "lifestyle_expenses": lifestyle_str,
            "monthly_emi": emi_str,
            "monthly_surplus": surplus_str,
            "emergency_runway": runway_str,
            "health_score": health_score_str,
            "budget_breakdown_50_30_20": breakdown_str
        },
        "user_goal_facts": {
            "has_goal_simulation": has_goal_plan,
            "goal_name": goal_name,
            "target_amount": target_amount,
            "horizon_years": horizon_years,
            "initial_savings": initial_savings,
            "proposed_contribution": proposed_contribution,
            "required_monthly_contribution": required_contribution,
            "projected_future_value": projected_future_value,
            "feasibility_status": feasibility_status,
            "monthly_shortfall": monthly_shortfall,
            "surplus_remaining": surplus_remaining,
            "notes": goal_notes
        }
    }
    return evidence

# Verification 1: Valid inputs
ctx_valid = {
    "financial_health": {
        "monthly_income": 60000,
        "essential_expenses": 25000,
        "lifestyle_expenses": 12000,
        "monthly_emi": 0,
        "liquid_savings": 150000,
        "monthly_surplus": 23000,
        "is_surplus_positive": True,
        "emergency_runway_months": 6.0,
        "health_score": 100,
        "score_grade": "STRONG",
        "budget_breakdown": {
            "needs_percentage": 41.7,
            "wants_percentage": 20.0,
            "savings_percentage": 38.3
        }
    },
    "goal_plan": {
        "goal_name": "Child Education",
        "target_amount": 1500000,
        "horizon_years": 10,
        "initial_amount": 50000,
        "proposed_monthly_contribution": 8000,
        "required_monthly_contribution": 6479,
        "projected_future_value": 1851817,
        "feasibility_status": "ACHIEVABLE_WITH_SURPLUS",
        "monthly_shortfall": 0,
        "surplus_remaining": 15000
    }
}

ev1 = build_coach_evidence("How can I save?", ctx_valid)
assert ev1["user_budget_facts"]["has_budget_data"] == True
assert "₹60,000" in ev1["user_budget_facts"]["monthly_income"]
assert "Zero active EMI debt" in ev1["user_budget_facts"]["monthly_emi"]
assert "6.0 months" in ev1["user_budget_facts"]["emergency_runway"]
assert ev1["user_goal_facts"]["has_goal_simulation"] == True
assert "₹1,500,000" in ev1["user_goal_facts"]["target_amount"]
assert "₹6,479" in ev1["user_goal_facts"]["required_monthly_contribution"]
print("✓ Valid context properly parsed with genuine zero EMI and exact pre-computed numbers.")

# Verification 2: Missing inputs
ev2 = build_coach_evidence("What is an SIP?", {})
assert ev2["user_budget_facts"]["has_budget_data"] == False
assert "Not yet entered" in ev2["user_budget_facts"]["monthly_income"]
assert "never assume zero" in ev2["user_budget_facts"]["emergency_runway"]
assert ev2["user_goal_facts"]["has_goal_simulation"] == False
print("✓ Missing context cleanly marked undeclared without fabricating fake figures.")

print("\nALL EVIDENCE ASSEMBLY TESTS PASSED!")

