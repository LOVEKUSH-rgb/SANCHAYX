import sys
import json
import time
import os

sys.stdout.reconfigure(encoding='utf-8')
from playwright.sync_api import sync_playwright

test_steps = [
    {
        "turn": 1,
        "input": "mein 30k kaise bacha sakta hu",
        "expected_lang": "hinglish",
        "desc": "Hinglish, Roman script"
    },
    {
        "turn": 2,
        "input": "मुझे ₹30,000 कैसे बचाने चाहिए?",
        "expected_lang": "hi",
        "desc": "Hindi, Devanagari script"
    },
    {
        "turn": 3,
        "input": "How can I save ₹30,000?",
        "expected_lang": "en",
        "desc": "English"
    },
    {
        "turn": 4,
        "input": "Mujhe SIP samjhao",
        "expected_lang": "hinglish",
        "desc": "Hinglish, Roman script"
    },
    {
        "turn": 5,
        "input": "अब मुझे बाइक के लिए पैसे बचाने हैं",
        "expected_lang": "hi",
        "desc": "Hindi, Devanagari script"
    },
    {
        "turn": 6,
        "input": "Now explain it in English.",
        "expected_lang": "en",
        "desc": "English"
    }
]

def run_real_frontend_test():
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1280, 'height': 900})
        
        print("Navigating to http://127.0.0.1:3003...")
        page.goto("http://127.0.0.1:3003", wait_until="networkidle", timeout=30000)
        
        # Open Sakhi chat panel
        sakhi_btn = page.locator("button[aria-label='Toggle Sakhi AI Assistant']").first
        if not sakhi_btn.is_visible():
            sakhi_btn = page.locator("text='Ask Sakhi'").first
        print("Opening Sakhi Assistant...")
        sakhi_btn.click(force=True)
        page.wait_for_timeout(2000)
        
        # Locate chat input inside Sakhi modal
        chat_input = page.locator("input[placeholder*='Ask Sakhi']").first
        
        for step in test_steps:
            q = step["input"]
            print(f"\n--- Testing Turn {step['turn']}: '{q}' ({step['desc']}) ---")
            
            chat_input.fill(q)
            chat_input.press("Enter")
            
            # Wait for response to arrive
            page.wait_for_timeout(8500)
            
            # Read all assistant messages
            msg_elements = page.locator(".prose-xs").all_inner_texts()
            latest_resp = msg_elements[-1] if msg_elements else ""
            
            has_devanagari = any('\u0900' <= char <= '\u097f' for char in latest_resp)
            devanagari_count = len([c for c in latest_resp if '\u0900' <= c <= '\u097f'])
            
            script_ok = False
            if step["expected_lang"] == "hinglish":
                script_ok = devanagari_count < 10
            elif step["expected_lang"] == "hi":
                script_ok = has_devanagari and devanagari_count > 20
            elif step["expected_lang"] == "en":
                script_ok = devanagari_count < 5
                
            res_entry = {
                "turn": step["turn"],
                "input": q,
                "expected": step["desc"],
                "script_ok": script_ok,
                "response_length": len(latest_resp),
                "preview": latest_resp[:200].replace('\n', ' ')
            }
            results.append(res_entry)
            print(f"Turn {step['turn']} Status: {'PASS' if script_ok else 'FAIL'}")
            print(f"Preview: {latest_resp[:180]}...")
            
        os.makedirs("SANCHAY/scratch/screenshots", exist_ok=True)
        shot_path = "SANCHAY/scratch/screenshots/frontend_multiturn_language_result.png"
        page.screenshot(path=shot_path)
        print(f"\nSaved conversation screenshot to {shot_path}")
        browser.close()
        
    with open("SANCHAY/scratch/real_frontend_test_summary.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print("\nAll 6 turns completed!")

if __name__ == "__main__":
    run_real_frontend_test()
