import urllib.request
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")

questions = [
    ("I want to go to the USA. What's the budget?", "en", ["FINANCIAL_COACH"]),
    ("I earn ₹30,000. How should I manage my money?", "en", ["FINANCIAL_COACH"]),
    ("What is compound interest?", "en", ["FINANCIAL_COACH"]),
    ("Can I buy a bike worth ₹1 lakh next year?", "en", ["FINANCIAL_COACH"]),
    ("Explain artificial intelligence.", "en", ["GENERAL_CONVERSATION"]),
    ("Who is the Prime Minister of France?", "en", ["GENERAL_CONVERSATION"]),
    ("Mujhe paise bachane hain, kaise shuru karu?", "hi", ["FINANCIAL_COACH"]),
    ("What if I change my bike goal to two years?", "en", ["FINANCIAL_COACH"])
]

results = []
all_passed = True

print("=" * 80)
print("TESTING 8 PRESENTATION ACCEPTANCE QUESTIONS AGAINST LIVE SAKHI API")
print("=" * 80)

for idx, (query, lang, expected_intents) in enumerate(questions, 1):
    payload = json.dumps({"message": query, "language": lang}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8005/api/sakhi/chat",
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            intent = data.get("intent")
            guardrail = data.get("guardrail_applied")
            answer = data.get("answer", "")
            
            # Checks:
            # 1. No OUT_OF_SCOPE_REFUSAL
            is_refusal = (guardrail == "OUT_OF_SCOPE_REFUSAL" or 
                          "Sakhi Scope: Verified Government Schemes Only" in answer or
                          "Strict Boundaries & Role" in answer)
            
            # 2. Correct intent
            intent_match = intent in expected_intents
            
            passed = (not is_refusal) and intent_match and len(answer) > 50
            if not passed:
                all_passed = False
                
            status_str = "PASS" if passed else "FAIL"
            print(f"\n[{idx}/8] {status_str}: '{query}' ({lang})")
            print(f"  -> Intent: {intent} (Expected: {expected_intents})")
            print(f"  -> Guardrail: {guardrail}")
            print(f"  -> Answer Preview: {answer[:120].replace(chr(10), ' ')}...")
            
            results.append({
                "index": idx,
                "query": query,
                "language": lang,
                "expected_intents": expected_intents,
                "intent": intent,
                "guardrail": guardrail,
                "answer_preview": answer[:150],
                "passed": passed
            })
    except Exception as e:
        all_passed = False
        print(f"\n[{idx}/8] ERROR: '{query}' -> {e}")
        results.append({
            "index": idx,
            "query": query,
            "error": str(e),
            "passed": False
        })

print("\n" + "=" * 80)
print(f"OVERALL SUMMARY: {'ALL 8 TESTS PASSED!' if all_passed else 'SOME TESTS FAILED'}")
print("=" * 80)

with open("SANCHAY/scratch/test_8_results.json", "w", encoding="utf-8") as f:
    json.dump({"all_passed": all_passed, "results": results}, f, indent=2)
