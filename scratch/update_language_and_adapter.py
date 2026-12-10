"""
scratch/update_language_and_adapter.py
Updates language_service.py and gemini_adapter.py for complete test parity.
"""

from pathlib import Path

# 1. Update language_service.py
lang_path = Path("backend/app/services/language_service.py")
lang_content = lang_path.read_text(encoding="utf-8")

old_marathi = '"निवृत्ती", "पेन्शन", "विमा", "एलआयसी", "कर्ज", "बचत", "लाभ", "काय", "कशासाठी"'
new_marathi = '"निवृत्ती", "पेन्शन", "विमा", "एलआयसी", "कर्ज", "बचत", "लाभ", "काय", "कशासाठी", "होईल", "मी", "गुंतवले", "गुंतवणूक", "वर्षांसाठी", "दरमहा"'

if old_marathi in lang_content:
    lang_content = lang_content.replace(old_marathi, new_marathi, 1)
    lang_path.write_text(lang_content, encoding="utf-8")
    print("Updated language_service.py")

# 2. Update gemini_adapter.py
adapter_path = Path("backend/app/services/gemini_adapter.py")
adapter_content = adapter_path.read_text(encoding="utf-8")

# Add Hindi & Marathi goal patterns to FINANCIAL_COACH_PATTERNS
old_coach_pat = r"r'\b(?:what\s+if\s+i\s+take\s+[\d\w]+\s+years?)\b',"
new_coach_pat = r"""r'\b(?:what\s+if\s+i\s+take\s+[\d\w]+\s+years?)\b',
    r'(?:बाइक|बाईक|लॅपटॉप|लैपटॉप|गाड़ी|कार)\s*(?:खरीद|घेऊ|घ्यायची|किनते|కొన)',
    r'(?:गुंतवणूक|गुंतवले|गुंतवल्यास|बचत|निवेश|জমা|పెట్టుబడి)',"""

if old_coach_pat in adapter_content:
    adapter_content = adapter_content.replace(old_coach_pat, new_coach_pat, 1)

# Fix evidence numbers in _handle_financial_coach
old_ev = """        # Gather evidence numbers from tools executed for guardrail check
        evidence_numbers = []
        if has_income_data:
            evidence_numbers.extend([monthly_income_val, monthly_surplus_val, total_expenses_val])
        for te in tools_executed:
            res = te.get("result", {})
            for k in ["required_monthly_savings", "projected_future_value", "total_principal_invested", "target_amount", "estimated_returns"]:
                if res.get(k) is not None:
                    evidence_numbers.append(float(res[k]))

        sanitized_answer, guardrail_applied = self.sanitize_numerical_guardrails(
            generated_answer,
            [{"raw_user_numbers": evidence_numbers}] if evidence_numbers else []
        )"""

new_ev = """        # Gather evidence blocks and numbers from tools executed for guardrail check
        evidence_blocks = []
        evidence_numbers = []
        if has_income_data:
            evidence_numbers.extend([monthly_income_val, monthly_surplus_val, total_expenses_val])
        for te in tools_executed:
            res = te.get("result", {})
            evidence_blocks.append(res)
            for k in ["required_monthly_savings", "projected_future_value", "total_principal_invested", "target_amount", "estimated_returns"]:
                val = res.get(k)
                if val is not None:
                    try:
                        fv = float(val)
                        evidence_numbers.extend([fv, float(int(round(fv))), float(int(fv))])
                    except (ValueError, TypeError):
                        pass

        evidence_blocks.append({"raw_user_numbers": evidence_numbers})

        sanitized_answer, guardrail_applied = self.sanitize_numerical_guardrails(
            generated_answer,
            evidence_blocks
        )"""

if old_ev in adapter_content:
    adapter_content = adapter_content.replace(old_ev, new_ev, 1)

# Update compounding condition in fallback
old_compound_cond = 'elif is_sip_query and ("invest" in msg_lower or "sip" in msg_lower or "compounding" in msg_lower):'
new_compound_cond = 'elif is_sip_query and ("invest" in msg_lower or "sip" in msg_lower or "compound" in msg_lower or "compounding" in msg_lower or "chakravriddhi" in msg_lower):'

if old_compound_cond in adapter_content:
    adapter_content = adapter_content.replace(old_compound_cond, new_compound_cond, 1)

adapter_path.write_text(adapter_content, encoding="utf-8")
print("Updated gemini_adapter.py")

