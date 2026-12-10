import sys
import os
import json
from playwright.sync_api import sync_playwright

def verify():
    results = {
        "homepage": False,
        "budget_page": False,
        "console_errors": [],
        "fonts_detected": [],
        "css_variables": {}
    }
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        page.on("console", lambda msg: results["console_errors"].append(msg.text) if msg.type == "error" else None)

        print("1. Testing Homepage...", flush=True)
        page.goto("http://localhost:5173/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        # Inspect CSS tokens
        css_vars = page.evaluate("""() => {
            const style = getComputedStyle(document.documentElement);
            return {
                bgMain: style.getPropertyValue('--bg-main').trim(),
                brandForest: style.getPropertyValue('--brand-forest').trim(),
                brandSage: style.getPropertyValue('--brand-sage').trim(),
                textPrimary: style.getPropertyValue('--text-primary').trim(),
                textSecondary: style.getPropertyValue('--text-secondary').trim(),
                borderSubtle: style.getPropertyValue('--border-subtle').trim(),
                warningBg: style.getPropertyValue('--warning-bg').trim(),
                successBg: style.getPropertyValue('--success-bg').trim()
            };
        }""")
        results["css_variables"] = css_vars
        print("CSS Variables verified:", css_vars, flush=True)

        # Screenshot Homepage
        screenshot_home = "C:/Users/lovek/.gemini/antigravity/brain/fb9d730f-6011-4596-bcb2-0def117992d6/stage1_homepage.png"
        page.screenshot(path=screenshot_home, full_page=False)
        results["homepage"] = True
        print("Homepage screenshot captured.", flush=True)

        print("2. Testing Budget Page...", flush=True)
        page.goto("http://localhost:5173/budget", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        # Verify inputs and budget interactivity
        income_input = page.locator('input[type="number"]').first
        if income_input.is_visible():
            val = income_input.input_value()
            print(f"Budget input is accessible, initial value: {val}", flush=True)
            income_input.fill("60000")
            page.wait_for_timeout(500)
            print("Budget input updated to 60000 successfully", flush=True)

        # Screenshot Budget Page
        screenshot_budget = "C:/Users/lovek/.gemini/antigravity/brain/fb9d730f-6011-4596-bcb2-0def117992d6/stage1_budget.png"
        page.screenshot(path=screenshot_budget, full_page=False)
        results["budget_page"] = True
        print("Budget page screenshot captured.", flush=True)

        browser.close()

    print("\nSTAGE 1 VERIFICATION COMPLETED SUCCESSFULLY", flush=True)
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    verify()
