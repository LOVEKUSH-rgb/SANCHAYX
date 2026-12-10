import os
import sys
import json
from playwright.sync_api import sync_playwright

def verify_stage2():
    print("=== STARTING STAGE 2 VERIFICATION ===", flush=True)
    report = {
        "desktop_1440": False,
        "desktop_1280": False,
        "tablet_1024": False,
        "tablet_768": False,
        "mobile_414": False,
        "mobile_375": False,
        "interactions": {},
        "console_errors": []
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        
        # 1. Desktop 1440px
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda msg: report["console_errors"].append(msg.text) if msg.type == "error" else None)
        
        print("1. Loading Desktop 1440px...", flush=True)
        page.goto("http://127.0.0.1:5173/", wait_until="commit")
        page.wait_for_timeout(2500)
        
        # Check Navbar styling
        nav_bg = page.evaluate("() => getComputedStyle(document.querySelector('header')).backgroundColor")
        print(f"Header background: {nav_bg}", flush=True)
        
        # Check brand name color
        brand_color = page.evaluate("() => getComputedStyle(document.querySelector('header a span')).color")
        print(f"Brand text color: {brand_color}", flush=True)

        # Test Language Dropdown
        lang_btn = page.locator("header button[aria-label='Select Language']")
        if lang_btn.is_visible():
            lang_btn.click()
            page.wait_for_timeout(500)
            dropdown_visible = page.locator("header div.shadow-floating").is_visible()
            report["interactions"]["lang_dropdown"] = dropdown_visible
            print(f"Language dropdown opened: {dropdown_visible}", flush=True)
            # Close dropdown by clicking language
            page.locator("header div.shadow-floating button").first.click()
            page.wait_for_timeout(300)

        # Test Search Button
        search_btn = page.locator("header button:has-text('Search schemes...')")
        if search_btn.is_visible():
            report["interactions"]["search_btn_present"] = True
            search_btn.click()
            page.wait_for_timeout(500)
            print("Search shortcut button clicked", flush=True)

        # Test Find My Schemes CTA
        cta_btn = page.locator("header a:has-text('Find My Schemes')")
        cta_href = cta_btn.get_attribute("href") if cta_btn.is_visible() else None
        report["interactions"]["cta_href"] = cta_href
        print(f"CTA Button href: {cta_href}", flush=True)

        # Check Footer
        footer_bg = page.evaluate("() => getComputedStyle(document.querySelector('footer')).backgroundColor")
        print(f"Footer background: {footer_bg}", flush=True)
        report["interactions"]["footer_visible"] = page.locator("footer").is_visible()

        # Desktop 1440 screenshot
        shot_desktop = "C:/Users/lovek/.gemini/antigravity/brain/fb9d730f-6011-4596-bcb2-0def117992d6/stage2_desktop_1440.png"
        page.screenshot(path=shot_desktop, full_page=False)
        report["desktop_1440"] = True
        print(f"Desktop 1440 screenshot captured: {shot_desktop}", flush=True)

        # Desktop 1280px
        page.set_viewport_size({"width": 1280, "height": 800})
        page.wait_for_timeout(500)
        report["desktop_1280"] = page.locator("header").is_visible()
        print("Desktop 1280px verified", flush=True)

        # Tablet 1024px
        page.set_viewport_size({"width": 1024, "height": 768})
        page.wait_for_timeout(500)
        report["tablet_1024"] = page.locator("header").is_visible()
        print("Tablet 1024px verified", flush=True)

        # Tablet 768px
        page.set_viewport_size({"width": 768, "height": 1024})
        page.wait_for_timeout(500)
        report["tablet_768"] = page.locator("header").is_visible()
        print("Tablet 768px verified", flush=True)

        # Mobile 414px
        page.set_viewport_size({"width": 414, "height": 896})
        page.wait_for_timeout(500)
        report["mobile_414"] = page.locator("header").is_visible()
        print("Mobile 414px verified", flush=True)

        # Mobile 375px with Menu Interaction
        page.set_viewport_size({"width": 375, "height": 812})
        page.wait_for_timeout(500)
        
        # Test Mobile Menu Open/Close
        hamburger = page.locator("header button[aria-label='Toggle Navigation']")
        if hamburger.is_visible():
            hamburger.click()
            page.wait_for_timeout(500)
            mobile_drawer = page.locator("header div.shadow-lg").is_visible()
            report["interactions"]["mobile_drawer_open"] = mobile_drawer
            print(f"Mobile drawer opened: {mobile_drawer}", flush=True)

            # Mobile 375 screenshot with drawer open
            shot_mobile = "C:/Users/lovek/.gemini/antigravity/brain/fb9d730f-6011-4596-bcb2-0def117992d6/stage2_mobile_375.png"
            page.screenshot(path=shot_mobile, full_page=False)
            report["mobile_375"] = True
            print(f"Mobile 375 screenshot captured: {shot_mobile}", flush=True)

            # Close drawer
            hamburger.click()
            page.wait_for_timeout(300)

        # Also capture footer on desktop
        page.set_viewport_size({"width": 1440, "height": 900})
        page.wait_for_timeout(500)
        page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1000)
        shot_footer = "C:/Users/lovek/.gemini/antigravity/brain/fb9d730f-6011-4596-bcb2-0def117992d6/stage2_footer.png"
        page.screenshot(path=shot_footer, full_page=False)
        print(f"Footer screenshot captured: {shot_footer}", flush=True)

        browser.close()

    print("\nSTAGE 2 VERIFICATION REPORT:")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    verify_stage2()

