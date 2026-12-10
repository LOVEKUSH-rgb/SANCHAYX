import urllib.request
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

test_conversations = [
    {
        "name": "Turn 1: Hinglish 30k savings",
        "message": "mein 30k kaise bacha sakta hu",
        "expected_lang": "hinglish",
        "expected_script": "Roman",
        "history": []
    },
    {
        "name": "Turn 2: Hindi Devanagari 30k savings",
        "message": "मुझे ₹30,000 कैसे बचाने चाहिए?",
        "expected_lang": "hi",
        "expected_script": "Devanagari",
        "history": []
    },
    {
        "name": "Turn 3: English 30k savings",
        "message": "How can I save ₹30,000?",
        "expected_lang": "en",
        "expected_script": "English",
        "history": []
    },
    {
        "name": "Turn 4: Hinglish SIP explanation",
        "message": "Mujhe SIP samjhao",
        "expected_lang": "hinglish",
        "expected_script": "Roman",
        "history": []
    },
    {
        "name": "Turn 5: Hindi Devanagari Bike goal",
        "message": "अब मुझे बाइक के लिए पैसे बचाने हैं",
        "expected_lang": "hi",
        "expected_script": "Devanagari",
        "history": [
            {"sender": "user", "text": "मुझे ₹30,000 कैसे बचाने चाहिए?"},
            {"sender": "sakhi", "text": "50/30/20 बजट नियम..."}
        ]
    },
    {
        "name": "Turn 6: English Language Switch",
        "message": "Now explain it in English.",
        "expected_lang": "en",
        "expected_script": "English",
        "history": [
            {"sender": "user", "text": "अब मुझे बाइक के लिए पैसे बचाने हैं"},
            {"sender": "sakhi", "text": "बाइक लक्ष्य विश्लेषण..."}
        ]
    }
]

results = []
for tc in test_conversations:
    req = urllib.request.Request(
        'http://127.0.0.1:8005/api/sakhi/chat',
        data=json.dumps({
            "message": tc["message"],
            "language": "en",  # UI default selector is English!
            "context": {"history": tc["history"]}
        }).encode('utf-8'),
        headers={'Content-Type': 'application/json'}
    )
    
    try:
        resp = urllib.request.urlopen(req, timeout=15)
        data = json.loads(resp.read().decode('utf-8'))
        answer = data.get("answer", "")
        lang = data.get("language", "")
        
        # Check script
        has_devanagari = any('\u0900' <= char <= '\u097f' for char in answer)
        
        script_matches = False
        if tc["expected_lang"] == "hinglish":
            # Must NOT be predominantly Devanagari script; must use Roman script
            script_matches = not has_devanagari or len([c for c in answer if '\u0900' <= c <= '\u097f']) < 10
        elif tc["expected_lang"] == "hi":
            script_matches = has_devanagari
        elif tc["expected_lang"] == "en":
            script_matches = not has_devanagari
            
        lang_matches = (lang == tc["expected_lang"]) or (tc["expected_lang"] == "hinglish" and lang in ["hinglish", "hi"] and not has_devanagari)
        
        res_info = {
            "name": tc["name"],
            "message": tc["message"],
            "returned_lang": lang,
            "expected_lang": tc["expected_lang"],
            "script_matches": script_matches,
            "first_150_chars": answer[:150].replace('\n', ' ')
        }
        results.append(res_info)
        print(f"[{'PASS' if script_matches else 'FAIL'}] {tc['name']}")
        print(f"  Query: '{tc['message']}'")
        print(f"  Detected Lang: {lang} (Expected: {tc['expected_lang']})")
        print(f"  Script Matches: {script_matches}")
        print(f"  Preview: {answer[:120]}...\n")
    except Exception as e:
        print(f"[ERROR] {tc['name']}: {e}\n")

with open('SANCHAY/scratch/backend_language_test_results.json', 'w', encoding='utf-8') as f:
    json.dump(results, f, indent=2)

