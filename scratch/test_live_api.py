import urllib.request
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

url = 'http://127.0.0.1:8005/api/sakhi/chat'
queries = [
    ('i want to go to the usa what shuold be the budget', 'en'),
    ('Can I buy a bike worth ₹1,00,000 next year?', 'en'),
    ('What is compound interest?', 'en'),
    ('America jane ke liye kitne paise chahiye?', 'hi')
]

for q, lang in queries:
    data = json.dumps({'message': q, 'language': lang}).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            res = json.loads(resp.read().decode('utf-8'))
            print(f"QUERY: {q}")
            print(f"INTENT: {res.get('intent')}")
            print(f"GUARDRAIL: {res.get('guardrail_applied')}")
            ans = res.get('answer', '')
            print(f"ANSWER: {ans[:200]}...")
            print("="*60)
    except Exception as e:
        print(f"ERROR for {q}: {e}")

