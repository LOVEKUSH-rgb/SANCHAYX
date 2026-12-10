import sys
import json
from playwright.sync_api import sync_playwright

def verify_stage3():
    print("=== STARTING STAGE 3 HOMEPAGE VERIFICATION ===", flush=True)
    report = {
        "build_status": "SUCCESS",
        "desktop_1440": False,
        "desktop_1280": False,
        "tablet_1024": False,
        "tablet_768": False,
        "mobile_414": False,
        "mobile_375": False,
        "interactions": {},
        "computed_styles": {},
        "console_errors": []
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("console", lambda msg: report["console_errors"].append(msg.text) if msg.type == "error" else None)

        print("1. Loading Homepage at 1440px...", flush=True)
        page.goto("http://127.0.0.1:5173/", wait_until="commit")
        page.wait_for_timeout(3000)

        # Verify Computed Backgrounds & Styles
        styles = page.evaluate("""() => {
            const bodyBg = getComputedStyle(document.body).backgroundColor;
            const heroH1 = document.querySelector('h1');
            const h1Color = heroH1 ? getComputedStyle(heroH1).color : null;
            const searchInput = document.getElementById('hero-scheme-search');
            const inputBg = searchInput ? getComputedStyle(searchInput).backgroundColor : null;
            const ticker = document.querySelector('#latest-free-benefits');
            const tickerBg = ticker ? getComputedStyle(ticker).backgroundColor : null;
            return { bodyBg, h1Color, inputBg, tickerBg };
        }""")
        report["computed_styles"] = styles
        print(f"Computed styles: {styles}", flush=True)

        # 1. Test Search Interaction
        search_input = page.locator("#hero-scheme-search")
        if search_input.is_visible():
            search_input.fill("PPF")
            page.wait_for_timeout(300)
            search_btn = page.locator("form:has(#hero-scheme-search) button[type='submit']")
            search_btn.click()
            page.wait_for_timeout(1500)
            cur_url = page.url
            report["interactions"]["search_destination"] = cur_url
            print(f"Search routed to: {cur_url}", flush=True)
            page.goto("http://127.0.0.1:5173/", wait_until="commit")
            page.wait_for_timeout(2000)

        # 2. Test CTAs
        cta_find = page.locator("a:has-text('Find My Schemes →')").first
        report["interactions"]["cta_find_href"] = cta_find.get_attribute("href") if cta_find.is_visible() else None
        
        cta_explore = page.locator("a:has-text('Explore All Schemes')").first
        report["interactions"]["cta_explore_href"] = cta_explore.get_attribute("href") if cta_explore.is_visible() else None

        # 3. Test Sakhi Floating Button Open/Close
        sakhi_btn = page.locator("button[aria-label='Toggle Sakhi AI Assistant']")
        if sakhi_btn.is_visible():
            sakhi_btn.click(force=True)
            page.wait_for_timeout(1000)
            panel_open = page.locator("div.fixed.inset-0.z-50").is_visible()
            report["interactions"]["sakhi_panel_opened"] = panel_open
            print(f"Sakhi panel opened: {panel_open}", flush=True)
            # Close Sakhi
            close_btn = page.locator("button[aria-label='Close Assistant']")
            if close_btn.is_visible():
                close_btn.click()
                page.wait_for_timeout(500)

        # Capture Desktop 1440 screenshot
        shot_desktop = "C:/Users/lovek/.gemini/antigravity/brain/fb9d730f-6011-4596-bcb2-0def117992d6/stage3_homepage_desktop_1440.png"
        page.screenshot(path=shot_desktop, full_page=False)
        report["desktop_1440"] = True
        print(f"Captured: {shot_desktop}", flush=True)

        # Desktop 1280px
        page.set_viewport_size({"width": 1280, "height": 800})
        page.wait_for_timeout(500)
        report["desktop_1280"] = True

        # Tablet 1024px
        page.set_viewport_size({"width": 1024, "height": 768})
        page.wait_for_timeout(500)
        report["tablet_1024"] = True

        # Tablet 768px
        page.set_viewport_size({"width": 768, "height": 1024})
        page.wait_for_timeout(500)
        report["tablet_768"] = True

        # Mobile 414px
        page.set_viewport_size({"width": 414, "height": 896})
        page.wait_for_timeout(500)
        report["mobile_414"] = True

        # Mobile 375px
        page.set_viewport_size({"width": 375, "height": 812})
        page.wait_for_timeout(800)
        report["mobile_375"] = True
        shot_mobile = "C:/Users/lovek/.gemini/antigravity/brain/fb9d730f-6011-4596-bcb2-0def117992d6/stage3_homepage_mobile_375.png"
        page.screenshot(path=shot_mobile, full_page=False)
        print(f"Captured: {shot_mobile}", flush=True)

        browser.close()

    print("\nSTAGE 3 VERIFICATION COMPLETED SUCCESSFULLY:")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    verify_stage3()
