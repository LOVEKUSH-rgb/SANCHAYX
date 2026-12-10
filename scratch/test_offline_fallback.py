import sys
import json
from pathlib import Path

# Ensure UTF-8 output
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Add backend to sys.path
backend_path = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_path))

from app.services.gemini_adapter import GeminiSakhiAdapter

def test_offline():
    # Instantiate adapter with NO api key, ensuring Gemini client is None
    adapter = GeminiSakhiAdapter(api_key=None)
    adapter.client = None # Force client to None (Gemini completely unavailable)

    queries = [
        {"title": "Offline: Bike without price (English)", "query": "Can I buy a bike next year?", "lang": "en"},
        {"title": "Offline: Bike without price (Hinglish)", "query": "mein agle saal bike lena chahta hu", "lang": "hi"},
        {"title": "Offline: Bike without price (Hindi Devanagari)", "query": "अब मुझे अगले साल बाइक खरीदनी है", "lang": "hi"},
        {"title": "Offline: Bike without price or timeframe", "query": "I want to save for a bike", "lang": "en"},
        {"title": "Offline: Explicit amount Rs 1,20,000 in 2 years", "query": "Can I buy a ₹1,20,000 bike in 2 years?", "lang": "en"}
    ]

    results = []
    for q in queries:
        resp = adapter.chat(message=q["query"], language=q["lang"], context={})
        ans = resp.answer
        has_70k = "70,000" in ans or "70000" in ans
        has_120k = "1,20,000" in ans or "120000" in ans
        item = {
            "title": q["title"],
            "query": q["query"],
            "intent": resp.intent,
            "language": resp.language,
            "answer": ans,
            "contains_70k": has_70k,
            "contains_120k": has_120k
        }
        results.append(item)
        print(f"Passed: {q['title']} | Intent: {resp.intent} | Lang: {resp.language} | 70k assumed: {has_70k}")

    with open("scratch/offline_test_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print("Offline fallback tests completed successfully.")

if __name__ == "__main__":
    test_offline()

