import sys
import os
sys.path.insert(0, os.path.abspath('SANCHAY/backend'))
from app.services.financial_tools import (
    get_user_financial_context, calculate_budget, calculate_financial_health,
    calculate_sip_projection, calculate_compound_interest, calculate_goal_feasibility,
    search_government_schemes
)
import inspect

tools = [
    get_user_financial_context, calculate_budget, calculate_financial_health,
    calculate_sip_projection, calculate_compound_interest, calculate_goal_feasibility,
    search_government_schemes
]
for t in tools:
    print(f"{t.__name__}: {inspect.signature(t)}")
