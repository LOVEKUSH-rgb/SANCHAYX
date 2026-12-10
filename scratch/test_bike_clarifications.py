import requests
import json
import sys

BASE_URL = "http://127.0.0.1:8005/api/sakhi/chat"

def run_tests():
    tests = [
        {"title": "Bike without price (English)", "query": "Can I buy a bike next year?", "lang": "en"},
        {"title": "Bike without price (Hinglish)", "query": "mein agle saal bike lena chahta hu", "lang": "hi"},
        {"title": "Bike without price (Hindi Devanagari)", "query": "अब मुझे अगले साल बाइक खरीदनी है", "lang": "hi"},
        {"title": "Bike without price or timeframe", "query": "I want to save for a bike", "lang": "en"},
        {"title": "Explicit amount Rs 1,20,000 in 2 years", "query": "Can I buy a ₹1,20,000 bike in 2 years?", "lang": "en"}
    ]
    
    results = []
    for t in tests:
        payload = {
            "message": t["query"],
            "language": t["lang"],
            "history": [],
            "user_profile": {}
        }
        resp = requests.post(BASE_URL, json=payload, timeout=25)
        data = resp.json()
        ans = data.get("answer", "")
        has_70k = "70,000" in ans or "70000" in ans
        has_120k = "1,20,000" in ans or "120000" in ans
        
        result_item = {
            "title": t["title"],
            "query": t["query"],
            "status": resp.status_code,
            "intent": data.get("intent"),
            "language": data.get("language"),
            "answer_preview": ans[:300],
            "full_answer": ans,
            "contains_70000_assumed": has_70k,
            "contains_120000_exact": has_120k
        }
        results.append(result_item)
        print(f"Tested: {t['title']} -> Status {resp.status_code}, Intent: {data.get('intent')}, Has 70k: {has_70k}")

    with open("scratch/bike_test_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print("Results saved to scratch/bike_test_results.json")

if __name__ == "__main__":
    run_tests()
