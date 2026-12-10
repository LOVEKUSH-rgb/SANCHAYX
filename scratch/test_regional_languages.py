import urllib.request
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

regional_tests = [
    {
        "name": "Marathi savings query",
        "message": "मला पैसे वाचवायचे आहेत",
        "expected_lang": "mr"
    },
    {
        "name": "Bengali savings query",
        "message": "আমি টাকা কীভাবে সঞ্চয় করব?",
        "expected_lang": "bn"
    },
    {
        "name": "Telugu savings query",
        "message": "నేను డబ్బు ఎలా ఆదా చేయాలి?",
        "expected_lang": "te"
    }
]

for tc in regional_tests:
    req = urllib.request.Request(
        'http://127.0.0.1:8005/api/sakhi/chat',
        data=json.dumps({
            "message": tc["message"],
            "language": "en"  # UI default selector
        }).encode('utf-8'),
        headers={'Content-Type': 'application/json'}
    )
    resp = urllib.request.urlopen(req, timeout=15)
    data = json.loads(resp.read().decode('utf-8'))
    answer = data.get("answer", "")
    lang = data.get("language", "")
    print(f"[{'PASS' if lang == tc['expected_lang'] else 'FAIL'}] {tc['name']}")
    print(f"  Detected Lang: {lang} (Expected: {tc['expected_lang']})")
    print(f"  Preview: {answer[:120]}...\n")

