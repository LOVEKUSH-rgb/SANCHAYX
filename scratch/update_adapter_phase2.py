import re
import py_compile

file_path = "SANCHAY/backend/app/services/gemini_adapter.py"
with open(file_path, "r", encoding="utf-8") as f:
    code = f.read()

# 1. Add financial_knowledge import if not present
if "from app.services.financial_knowledge import" not in code:
    code = code.replace(
        "from app.services.financial_tools import (",
        "from app.services.financial_knowledge import retrieve_financial_knowledge, format_knowledge_for_context\nfrom app.services.financial_tools import ("
    )

# 2. Update FINANCIAL_COACH_PATTERNS
old_coach_pat = """FINANCIAL_COACH_PATTERNS = [
    # SIP and Mutual Fund Educational Concepts (Multilingual: EN, HI, MR, BN, TE)"""

new_coach_pat = """FINANCIAL_COACH_PATTERNS = [
    # SIP and Mutual Fund Educational Concepts (Multilingual: EN, HI, MR, BN, TE)
    r'\\b(?:calculate\\s+(?:an?\\s+)?sip|sip\\s+(?:of|for|calculator|calculation))\\b',
    r'\\b(?:sip|systematic\\s+investment)\\s+(?:of\\s+)?(?:₹|rs\\.?|inr)?\\s*[\\d,kK]+\\b',
    r'\\b(?:calculate|project|compute|estimate)\\s+sip\\b',
    r'\\b(?:cannot\\s+save|can\\'t\\s+save|unable\\s+to\\s+save|struggling\\s+to\\s+save|struggle\\s+to\\s+save|no\\s+savings|paise\\s+nahi\\s+bachte|bachat\\s+nahi)\\b',
    r'\\b(?:credit\\s+card|credit\\s+card\\s+debt|card\\s+debt|debt|loan|loans|emi|karz|udhar)\\b.*(?:manage|pay\\s+off|clear|repay|reduce|handle|kaise|trap|avalanche|snowball)',
    r'\\b(?:how\\s+(?:do|can|to)\\s+(?:i\\s+)?(?:manage|pay\\s+off|clear|reduce|handle)\\s+(?:my\\s+)?(?:credit\\s+card|card\\s+debt|debt|loans?|emi))\\b',
    r'\\b(?:debt\\s+management|debt\\s+repayment|avalanche|snowball)\\b',
    r'(?:paise|paisa|rupaye)\\s*(?:bachane|bachana|save\\s*karna)\\s*(?:hai|hain|chahta|chahti)?.*(?:kaise|kaha|shuru|start)',
    r'(?:पैसे|रुपये|बचत)\\s*(?:बचाने|वाचवायचे|कसे|कहा|शुरू|सुरू|करायची)',
    r'\\b(?:how\\s+(?:to|can\\s+i|do\\s+i)\\s+(?:start\\s+saving|save\\s+money|save))\\b',
    r'\\b(?:what\\s+if\\s+i\\s+(?:change|extend|increase|make)\\s+(?:the\\s+)?(?:goal|timeframe|duration|timeline|horizon|period)\\s+to\\s+[\\d\\w]+\\s+years?)\\b',
    r'\\b(?:change|extend)\\s+(?:the\\s+)?(?:goal|timeframe|timeline|period)\\s+to\\s+[\\d\\w]+\\s+years?\\b',
    r'\\b(?:change\\s+to|extend\\s+to|make\\s+it)\\s+[\\d\\w]+\\s+years?\\b',"""

if old_coach_pat in code:
    code = code.replace(old_coach_pat, new_coach_pat, 1)

# 3. Add calculate_compound_interest to tool_map in _handle_financial_coach
old_tool_map = """        tool_map = {
            "get_user_financial_context": bound_get_user_financial_context,
            "calculate_budget": calculate_budget,
            "calculate_financial_health": calculate_financial_health,
            "calculate_sip_projection": calculate_sip_projection,
            "calculate_goal_feasibility": calculate_goal_feasibility,
            "search_government_schemes": search_government_schemes
        }"""

new_tool_map = """        tool_map = {
            "get_user_financial_context": bound_get_user_financial_context,
            "calculate_budget": calculate_budget,
            "calculate_financial_health": calculate_financial_health,
            "calculate_sip_projection": calculate_sip_projection,
            "calculate_compound_interest": calculate_compound_interest,
            "calculate_goal_feasibility": calculate_goal_feasibility,
            "search_government_schemes": search_government_schemes
        }"""

if old_tool_map in code:
    code = code.replace(old_tool_map, new_tool_map, 1)

with open(file_path, "w", encoding="utf-8") as f:
    f.write(code)

py_compile.compile(file_path, doraise=True)
print("Step 1 successfully applied and compiled")
