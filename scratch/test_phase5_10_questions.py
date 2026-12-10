import sys
import os

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath('SANCHAY/backend'))

from app.services.gemini_adapter import GeminiSakhiAdapter

adapter = GeminiSakhiAdapter()

test_cases = [
    {
        "id": 1,
        "query": "I earn ₹30,000. How should I manage my money?",
        "expected_intent": "FINANCIAL_COACH",
        "context": {},
        "expected_keywords": ["50/30/20", "15,000", "9,000", "6,000", "Needs", "Wants", "Savings"]
    },
    {
        "id": 2,
        "query": "I want to go to the USA. What budget should I plan?",
        "expected_intent": "FINANCIAL_COACH",
        "context": {},
        "expected_keywords": ["USA", "2,50,000", "Flights", "Visa", "month"]
    },
    {
        "id": 3,
        "query": "I cannot save money despite earning ₹40,000.",
        "expected_intent": "FINANCIAL_COACH",
        "context": {},
        "expected_keywords": ["40,000", "Pay Yourself First", "20,000", "8,000"]
    },
    {
        "id": 4,
        "query": "What is compound interest?",
        "expected_intent": "FINANCIAL_COACH",
        "context": {},
        "expected_keywords": ["interest", "principal", "compounding"]
    },
    {
        "id": 5,
        "query": "Calculate SIP of ₹2,000 for 5 years.",
        "expected_intent": "FINANCIAL_COACH",
        "context": {},
        "expected_keywords": ["2,000", "1,20,000", "5 year", "10%", "1,55,394"]
    },
    {
        "id": 6,
        "query": "Can I buy a bike worth ₹1 lakh next year?",
        "expected_intent": "FINANCIAL_COACH",
        "context": {},
        "expected_keywords": ["Bike", "1,00,000", "8,069"]
    },
    {
        "id": 7,
        "query": "What if I change the goal to two years?",
        "expected_intent": "FINANCIAL_COACH",
        "context": {
            "history": [
                {"sender": "user", "text": "Can I buy a bike worth ₹1 lakh next year?"},
                {"sender": "model", "text": "To purchase your Bike costing ₹1,00,000 in 1 year(s), you need a required monthly savings contribution of ₹8,069 per month."}
            ]
        },
        "expected_keywords": ["Bike", "1,00,000", "2 year", "3,889"]
    },
    {
        "id": 8,
        "query": "How do I manage my credit card debt?",
        "expected_intent": "FINANCIAL_COACH",
        "context": {},
        "expected_keywords": ["Credit Card", "36%", "42%", "Avalanche", "Minimum Amount Due"]
    },
    {
        "id": 9,
        "query": "Explain PPF.",
        "expected_intent": ["EXPLAIN_SCHEME", "GENERAL_SCHEME_SEARCH"],
        "context": {},
        "expected_keywords": ["Public Provident Fund", "7.1%", "15"]
    },
    {
        "id": 10,
        "query": "Mujhe paise bachane hain, kaise shuru karu?",
        "expected_intent": "FINANCIAL_COACH",
        "context": {},
        "expected_keywords": ["बचत", "खुद को भुगतान", "RD", "PPF"]
    }
]

print("=" * 110)
print(f"{'#':<3} | {'User Query':<48} | {'Intent':<18} | {'Quality Check':<12} | {'Result'}")
print("=" * 110)

passed_count = 0
failed_count = 0

for tc in test_cases:
    qid = tc["id"]
    q = tc["query"]
    exp_intent = tc["expected_intent"]
    ctx = tc["context"]
    kws = tc["expected_keywords"]

    res = adapter.chat(q, language="en", context=ctx)
    intent = res.intent
    ans = res.answer

    # Check intent match
    intent_ok = (intent in exp_intent) if isinstance(exp_intent, list) else (intent == exp_intent)

    # Check quality elements:
    # 1. Direct answer present
    has_direct_answer = any(marker in ans for marker in ["Direct Answer", "प्रत्यक्ष उत्तर", "**Direct Answer:**", "Public Provident Fund", "To buy", "To purchase", "For an initial", "Investing"]) or len(ans) > 100
    # 2. Key concept words present
    kw_hits = [k for k in kws if k.lower() in ans.lower()]
    kw_ratio = len(kw_hits) / len(kws) if kws else 1.0
    quality_ok = kw_ratio >= 0.5 and has_direct_answer

    # Check follow-up question exists
    has_follow_up = "?" in ans or "💬" in ans

    if intent_ok and quality_ok and has_follow_up:
        status = "PASSED"
        passed_count += 1
    else:
        status = "FAILED"
        failed_count += 1

    print(f"{qid:<3} | {q:<48} | {intent:<18} | {f'{len(kw_hits)}/{len(kws)} kws':<12} | [{status}]")
    if status == "FAILED":
        print(f"      Ans preview: {ans[:150]}...")

print("=" * 110)
print(f"SUMMARY: {passed_count} PASSED, {failed_count} FAILED out of {len(test_cases)} tests")
print("=" * 110)
