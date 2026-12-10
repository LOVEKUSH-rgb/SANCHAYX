import os

adapter_path = os.path.join(os.path.dirname(__file__), "..", "backend", "app", "services", "gemini_adapter.py")
adapter_path = os.path.abspath(adapter_path)

with open(adapter_path, "r", encoding="utf-8") as f:
    adapter = f.read()

# 1. Update FINANCIAL_COACH_PATTERNS
old_pattern_prefix = '''FINANCIAL_COACH_PATTERNS = [
    # SIP and Mutual Fund Educational Concepts
    r'\\b(?:what\\s+(?:is|are)|explain|meaning\\s+of|how\\s+does|how\\s+to|concept\\s+of|kya\\s+hai|kay\\s+aahe|ki|entate)\\s+(?:an?\\s+)?sip\\b','''

new_pattern_prefix = '''FINANCIAL_COACH_PATTERNS = [
    # SIP and Mutual Fund Educational Concepts (Multilingual: EN, HI, MR, BN, TE)
    r'(?:what\\s+(?:is|are)|explain|meaning\\s+of|how\\s+does|how\\s+to|concept\\s+of|kya\\s+hai|kay\\s+aahe|म्हणजे\\s+काय|काय\\s+आहे|কী|কি|ఏమిటి)\\s+(?:an?\\s+)?(?:sip|एसआयपी|एसआईपी|एस\\s*आई\\s*पी|এসআইপি|ఎస్ఐపీ)\\b',
    r'(?:sip|एसआयपी|एसआईपी|एस\\s*आई\\s*पी|এসআইপি|ఎస్ఐపీ)\\s+(?:kya\\s+hai|kay\\s+aahe|म्हणजे\\s+काय|काय\\s+आहे|কী|কি|ఏమిటి|meaning|explain|vs|aur|and)',
    r'^(?:what\\s+is\\s+)?(?:an?\\s+)?(?:sip|एसआयपी|एसआईपी|एस\\s*आई\\s*पी|এসআইপি|ఎస్ఐపీ)[\\?\\.\\s]*$',
    r'\\b(?:what\\s+(?:is|are)|explain|meaning\\s+of|how\\s+does|how\\s+to|concept\\s+of|kya\\s+hai|kay\\s+aahe|ki|entate)\\s+(?:an?\\s+)?sip\\b','''

# Normalize newlines for replacement
adapter_lf = adapter.replace("\r\n", "\n")
old_pattern_prefix_lf = old_pattern_prefix.replace("\r\n", "\n")
new_pattern_prefix_lf = new_pattern_prefix.replace("\r\n", "\n")

if old_pattern_prefix_lf in adapter_lf:
    adapter_lf = adapter_lf.replace(old_pattern_prefix_lf, new_pattern_prefix_lf)
    print("1. Updated FINANCIAL_COACH_PATTERNS successfully.")
else:
    print("Warning: old_pattern_prefix not found")

# 2. Update _handle_financial_coach
method_path = os.path.join(os.path.dirname(__file__), "financial_coach_method.py")
with open(method_path, "r", encoding="utf-8") as f:
    method_content = f.read().replace("\r\n", "\n")

# Find existing _handle_financial_coach and replace it
start_marker = "    def _handle_financial_coach("
end_marker = "    def generate_grounded_response("

start_idx = adapter_lf.find(start_marker)
end_idx = adapter_lf.find(end_marker)

if start_idx != -1 and end_idx != -1:
    adapter_lf = adapter_lf[:start_idx] + method_content + "\n\n" + adapter_lf[end_idx:]
    print("2. Replaced _handle_financial_coach successfully.")
else:
    print(f"Warning: start_idx={start_idx}, end_idx={end_idx}")

# Write back preserving CRLF
with open(adapter_path, "w", encoding="utf-8", newline="\r\n") as f:
    f.write(adapter_lf)

print("Saved updated gemini_adapter.py")

