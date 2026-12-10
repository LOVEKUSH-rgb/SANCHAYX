import os
import sys
import time
import json
from playwright.sync_api import sync_playwright

def run_browser_verification():
    print("==================================================================", flush=True)
    print("SANCHAYX — LIVE BROWSER VERIFICATION (ONE-BY-ONE CONVERSATION)", flush=True)
    print("==================================================================", flush=True)

    conversations = [
        # 1. Money management with income
        "I earn ₹30,000 per month. Help me manage my money.",
        # 2. Recommended savings guideline
        "How much should I save every month?",
        # 3. SIP simulation
        "What if I invest ₹3,000 monthly for 5 years at 10%?",
        # 4. Goal feasibility (bike 1 lakh in 1 year)
        "Can I buy a bike worth ₹1,00,000 next year?",
        # 5. Financial concept explanation
        "What is compound interest?",
        # 6. Multilingual request (Hindi)
        "Explain that in simple Hindi.",
        # 7. Government scheme comparison
        "What is the difference between PPF and SSY?",
        # 8. Follow-up without repeating figures
        "What if I take 2 years instead?"
    ]

    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        print("\nNavigating to http://localhost:3003...", flush=True)
        page.goto("http://localhost:3003", wait_until="domcontentloaded", timeout=15000)
        time.sleep(2)

        # Open Sakhi Panel
        print("Opening Sakhi AI Assistant panel via CustomEvent...", flush=True)
        page.evaluate("window.dispatchEvent(new CustomEvent('open-sakhi'))")
        time.sleep(1.5)

        # Verify input field is visible
        input_selector = "input[type='text']"
        page.wait_for_selector(input_selector, state="visible", timeout=10000)
        print("Sakhi chat panel is open and input field is ready.\n", flush=True)

        for idx, question in enumerate(conversations, 1):
            print(f"------------------------------------------------------------------", flush=True)
            print(f"Question {idx}: \"{question}\"", flush=True)
            print(f"------------------------------------------------------------------", flush=True)

            # Wait until input is enabled (not loading)
            page.wait_for_selector("input[type='text']:not([disabled])", timeout=10000)
            chat_input = page.locator("input[type='text']").last
            chat_input.fill(question)
            time.sleep(0.3)

            send_button = page.locator("button[aria-label='Send message']").last

            # Use expect_response to guarantee EXACT 1-to-1 capture of the response
            with page.expect_response(lambda r: "/api/sakhi/chat" in r.url and r.status == 200, timeout=25000) as response_info:
                send_button.click()

            resp = response_info.value
            req_data = json.loads(resp.request.post_data) if resp.request.post_data else {}
            res_data = resp.json()

            intent = res_data.get("intent")
            lang = res_data.get("language")
            ans = res_data.get("answer", "")
            buttons = [b.get("label") for b in res_data.get("action_buttons", [])]
            guardrail = res_data.get("guardrail_applied")

            print(f"-> Status: HTTP {resp.status}", flush=True)
            print(f"-> Intent: {intent}", flush=True)
            print(f"-> Language: {lang}", flush=True)
            print(f"-> Action Buttons: {buttons}", flush=True)
            print(f"-> Guardrail Applied: {guardrail}", flush=True)
            print(f"-> Response:\n{ans}\n", flush=True)

            # Wait for UI to finish rendering
            time.sleep(1.5)

            results.append({
                "step": idx,
                "question": question,
                "intent": intent,
                "language": lang,
                "action_buttons": buttons,
                "guardrail_applied": guardrail,
                "answer": ans,
                "request_context": req_data.get("context")
            })

        browser.close()

    print("\n==================================================================", flush=True)
    print("BROWSER VERIFICATION COMPLETE — EXACT 1-TO-1 DATA RECORDED", flush=True)
    print("==================================================================", flush=True)
    
    with open("scratch/browser_verification_exact.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print("Saved exact results to scratch/browser_verification_exact.json", flush=True)

if __name__ == "__main__":
    run_browser_verification()
