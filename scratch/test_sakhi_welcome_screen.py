import sys
import os
import json
import time

sys.stdout.reconfigure(encoding='utf-8')

from playwright.sync_api import sync_playwright

def test_welcome_screen():
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1280, 'height': 800})
        page = context.new_page()
        
        print("Navigating to http://127.0.0.1:3003...")
        page.goto("http://127.0.0.1:3003", wait_until="networkidle", timeout=30000)
        
        sakhi_btn = page.locator("button:has-text('Ask Sakhi')").first
        if not sakhi_btn.is_visible():
            sakhi_btn = page.locator("text='Ask Sakhi'").first
            
        print("Clicking Sakhi open button...")
        sakhi_btn.click()
        page.wait_for_timeout(2000)
        
        # 1. Header Badge
        header_badge = page.locator("text='YOUR PERSONAL AI ASSISTANT'").first
        results["header_badge_visible"] = header_badge.is_visible()
        print("Header badge visible:", results["header_badge_visible"])
        
        # 2. Subtitle
        subtitle = page.locator("text='Here to help you make smarter decisions.'").first
        results["subtitle_visible"] = subtitle.is_visible()
        print("Subtitle visible:", results["subtitle_visible"])
        
        # Check all messages text inside chat
        msg_texts = page.locator(".prose-xs").all_inner_texts()
        print("Message texts inside chat:", msg_texts)
        results["first_message"] = msg_texts[0] if msg_texts else "None"
        
        # Check welcome greeting content
        results["has_sakhi_intro"] = any("Sakhi 👋" in t or "Sakhi" in t for t in msg_texts)
        results["has_flexible_text"] = any("everyday questions" in t or "manage your money" in t for t in msg_texts)
        results["has_natural_lang_text"] = any("No special format is needed" in t or "English, Hindi or Hinglish" in t for t in msg_texts)
        
        print("Has Sakhi intro:", results["has_sakhi_intro"])
        print("Has flexible text:", results["has_flexible_text"])
        print("Has natural language text:", results["has_natural_lang_text"])
        
        # 4. Check 5 Suggested Questions
        expected_questions = [
            "How should I manage my ₹30,000 salary?",
            "How much money do I need for a USA trip?",
            "Can I buy a bike next year?",
            "Explain compound interest in simple words.",
            "Which government savings schemes are available?"
        ]
        
        q_results = {}
        for q in expected_questions:
            btn = page.locator(f"button:has-text('{q}')").first
            q_results[q] = btn.is_visible()
            print(f"Question '{q}' visible:", q_results[q])
        results["questions_visible"] = q_results
        
        # 5. Check Category Buttons
        govt_btn = page.locator("button:has-text('Government Schemes')").first
        lic_btn = page.locator("button:has-text('LIC Plans')").first
        free_btn = page.locator("button:has-text('Free Plans')").first
        results["govt_schemes_btn"] = govt_btn.is_visible()
        results["lic_plans_btn"] = lic_btn.is_visible()
        results["free_plans_btn"] = free_btn.is_visible()
        print("Category buttons visible:", results["govt_schemes_btn"], results["lic_plans_btn"], results["free_plans_btn"])
        
        # 6. Check Absence of Default Verified Gazettes in Welcome
        gazette_source = page.locator("text='National Small Savings & Central Gazettes'").first
        results["old_default_sources_absent"] = not gazette_source.is_visible()
        print("Old default gazette sources absent:", results["old_default_sources_absent"])
        
        # 7. Check Concise Footer Disclaimer
        disclaimer = page.locator("text='Educational guidance and planning purposes. Independent of financial intermediaries.'").first
        results["concise_disclaimer_visible"] = disclaimer.is_visible()
        print("Concise disclaimer visible:", results["concise_disclaimer_visible"])
        
        # Take a screenshot of the initial welcome screen
        os.makedirs("SANCHAY/scratch/screenshots", exist_ok=True)
        welcome_screenshot = "SANCHAY/scratch/screenshots/sakhi_welcome_screen.png"
        page.screenshot(path=welcome_screenshot)
        print("Saved welcome screenshot to", welcome_screenshot)
        
        # 8. Test clicking a suggested question: "How much money do I need for a USA trip?"
        usa_btn = page.locator("button:has-text('How much money do I need for a USA trip?')").first
        if usa_btn.is_visible():
            print("Clicking 'How much money do I need for a USA trip?'...")
            usa_btn.click()
            print("Waiting for response...")
            page.wait_for_timeout(9000)
            
            page_content = page.content()
            has_budget_response = "budget" in page_content.lower() or "travel" in page_content.lower() or "₹" in page_content
            has_refusal = "Sakhi Scope: Verified Government Schemes Only" in page_content
            results["usa_query_answered"] = has_budget_response and not has_refusal
            print("USA query answered naturally:", results["usa_query_answered"])
            print("Refusal absent:", not has_refusal)
            
            answered_screenshot = "SANCHAY/scratch/screenshots/sakhi_usa_answered.png"
            page.screenshot(path=answered_screenshot)
            print("Saved answered screenshot to", answered_screenshot)
            
        browser.close()
        
    with open("SANCHAY/scratch/welcome_screen_test_result.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print("Test completed successfully!")

if __name__ == "__main__":
    test_welcome_screen()
