import os

ADAPTER_PATH = os.path.join("backend", "app", "services", "gemini_adapter.py")

with open(ADAPTER_PATH, "r", encoding="utf-8") as f:
    content = f.read()

# Replace the English guidance string
old_en = """"### ⚠️ Sakhi Scope: Verified Government Schemes Only\\n\\n"
                    "I am **Sakhi** — Sanchay's Verified Government Scheme Assistant.\\n\\n"
                    "**My Strict Boundaries & Role:**\\n\\n"
                    "• I provide grounded explanations strictly for 184 officially notified Government of India savings, pensions, social security, and welfare programs (e.g. PPF, SSY, SCSS, APY, NPS).\\n"
                    "• I do not answer casual non-government banter, entertainment, or speculative market queries.\\n\\n"
                    "**What you can ask me:**\\n"
                    "• Scheme interest rates and rules (e.g. *What is PPF?*, *Tell me about Sukanya Samriddhi*)\\n"
                    "• Personalized recommendations (e.g. *I am 28 years old, can save ₹3,000 monthly*)\\n"
                    "• Compare two schemes (e.g. *Compare APY vs NPS*)\\n\\n"
                    "👉 *Select a suggested prompt below or click **Find My Schemes** to explore verified programs:*"
"""

new_en = """"### 🛡️ Sakhi — Sanchay Financial Wellness & Government Schemes Assistant\\n\\n"
                    "I am **Sakhi** — your dedicated assistant for Indian Government Welfare Schemes, Personal Budgeting, Savings Goals, and Financial Education.\\n\\n"
                    "**How I can help you:**\\n"
                    "• **Government Schemes:** Official rules, interest rates, and eligibility for 184 programs (PPF, Sukanya Samriddhi, NPS, APY, PM-KISAN, SCSS).\\n"
                    "• **Budget Planning:** Personal budgeting and 50/30/20 allocation (e.g. *\\"I earn 30k. How do I manage?\\"*).\\n"
                    "• **Life Goals & Milestones:** Affordability and required monthly savings for buying a bike, laptop, car, or saving for travel (e.g. *\\"Can I buy a bike next year?\\"* or *\\"USA travel budget\\"*).\\n"
                    "• **Financial Concepts:** Clear explanations of compound interest, emergency funds, and SIP calculations.\\n\\n"
                    "• *Note: I do not provide general-knowledge trivia, entertainment, or casual banter.*\\n\\n"
                    "👉 *Ask me a question about your personal budget, a savings milestone, or a government scheme!*"
"""

# Let's search by substring
needle = "### ⚠️ Sakhi Scope: Verified Government Schemes Only"
idx = content.find(needle)
if idx != -1:
    # Find start of "en": (
    start_en = content.rfind('"en": (', 0, idx)
    end_en = content.find(')', idx)
    if start_en != -1 and end_en != -1:
        old_block = content[start_en:end_en+1]
        new_block = f'"en": (\n                    {new_en.strip()}\n                )'
        content = content[:start_en] + new_block + content[end_en+1:]
        print("Updated en guidance!")
    else:
        print("Could not find delimiters for en guidance")
else:
    print("Needle not found")

with open(ADAPTER_PATH, "w", encoding="utf-8") as f:
    f.write(content)
print("Saved guidance updates.")

