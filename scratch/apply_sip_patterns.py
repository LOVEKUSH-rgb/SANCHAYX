import re

path = r'c:\Users\lovek\OneDrive\clonesanchay\SANCHAY\backend\app\services\gemini_adapter.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update FINANCIAL_COACH_PATTERNS
old_pat = """FINANCIAL_COACH_PATTERNS = [
    # SIP and Mutual Fund Educational Concepts (Multilingual: EN, HI, MR, BN, TE)
    r'\\b(?:calculate\\s+(?:an?\\s+)?sip|sip\\s+(?:of|for|calculator|calculation))\\b',
    r'\\b(?:sip|systematic\\s+investment)\\s+(?:of\\s+)?(?:₹|rs\\.?|inr)?\\s*[\\d,kK]+\\b',
    r'\\b(?:calculate|project|compute|estimate)\\s+sip\\b',"""

new_pat = """FINANCIAL_COACH_PATTERNS = [
    # SIP and Mutual Fund Educational Concepts (Multilingual: EN, HI, MR, BN, TE)
    r'\\b(?:can\\s+i\\s+(?:start|invest(?:\\s+in)?|do|open|choose|opt\\s+for|set\\s+up)\\s+(?:an?\\s+)?(?:[\\w\\-]+\\s+)?sip)\\b',
    r'\\b(?:can\\s+(?:you\\s+)?calculate\\s+(?:my\\s+)?(?:[\\w\\-]+\\s+)?(?:sip|sip\\s+returns?))\\b',
    r'\\b(?:what\\s+(?:is|are)|explain|meaning\\s+of|how\\s+does|how\\s+to|concept\\s+of|kya\\s+hai|kay\\s+aahe|म्हणजे\\s+काय|काय\\s+आहे|কী|কি|ఏమిటి)\\s+(?:an?\\s+)?(?:[\\w\\-]+\\s+)?(?:sip|एसआयपी|एसआईपी|एस\\s*आई\\s*पी|এসআইপি|ఎస్ఐపీ)\\b',
    r'\\b(?:compare\\s+(?:[\\w\\-]+(?:,|\\s+and|\\s+or|\\s+vs)*\\s*)*(?:sip|systematic\\s+investment))\\b',
    r'\\b(?:equity(?:\\s+sip)?(?:,|\\s+and|\\s+vs)\\s*debt(?:\\s+sip)?(?:,|\\s+and|\\s+vs)\\s*hybrid(?:\\s+sip)?)\\b',
    r'\\b(?:flexi|flexible|step[\\s\\-_]*up|top[\\s\\-_]*up|quarterly|weekly|daily|perpetual|trigger|elss|equity|debt|hybrid)\\s+sip\\b',
    r'\\bsip\\s+(?:returns?|calculator|calculation|rules?|features?|types?|options?|basics?|meaning|benefits?|frequency|frequencies)\\b',
    r'\\bhow\\s+does\\s+(?:a\\s+)?(?:[\\w\\-]+\\s+)?sip\\s+work\\b',
    r'\\b(?:calculate\\s+(?:an?\\s+)?sip|sip\\s+(?:of|for|calculator|calculation))\\b',
    r'\\b(?:sip|systematic\\s+investment)\\s+(?:of\\s+)?(?:₹|rs\\.?|inr)?\\s*[\\d,kK]+\\b',
    r'\\b(?:calculate|project|compute|estimate)\\s+(?:my\\s+)?[\\w\\-]*\\s*sip\\b',"""

if old_pat in content:
    content = content.replace(old_pat, new_pat, 1)
    print("Updated FINANCIAL_COACH_PATTERNS successfully")
else:
    print("old_pat not found in content!")

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

