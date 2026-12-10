import sys
sys.stdout.reconfigure(encoding='utf-8')
from app.services.gemini_adapter import GeminiSakhiAdapter

adapter = GeminiSakhiAdapter()

test_cases = [
    ("I want to go to the USA. What's the budget?", "USA Travel Budget"),
    ("America jane ke liye kitne paise chahiye?", "USA Travel Budget (Hinglish)"),
    ("I earn 30k. How do I manage?", "Income Budgeting 30k"),
    ("Bike costs one lakh. What should I save?", "Bike Goal 1 Lakh Target"),
    ("Can I get a bike next year?", "Bike Goal Missing Amount"),
    ("What is compound interest?", "Pure Compound Interest Concept"),
    ("Calculate compound interest on ₹10,000 for 3 years at 8%", "Numerical Compound Interest"),
    ("What if I save 2k monthly for 5 years?", "SIP Savings 2k 5yr"),
    ("What is PPF?", "Government Scheme PPF"),
    ("Who is the prime minister of France?", "Unrelated Non-Financial Question")
]

print(f"{'#':<3} | {'Test Case':<32} | {'Intent':<22} | {'Guardrail':<22} | {'Preview'}")
print("-" * 110)

for i, (query, label) in enumerate(test_cases, 1):
    resp = adapter.chat(query, language="en")
    preview = resp.answer.replace('\n', ' ')[:50]
    guard = str(resp.guardrail_applied)
    print(f"{i:<3} | {label:<32} | {resp.intent:<22} | {guard:<22} | {preview}...")

