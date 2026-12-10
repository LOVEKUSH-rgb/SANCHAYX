from playwright.sync_api import sync_playwright
import time

def test_close_reopen():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1280, 'height': 800})
        page.goto('http://127.0.0.1:3003/')
        page.wait_for_timeout(2000)
        
        # 1. Open Sakhi
        btn = page.locator('button[aria-label="Toggle Sakhi AI Assistant"]').first
        btn.click(force=True)
        page.wait_for_timeout(1000)
        
        # 2. Type message and send
        inp = page.locator('input[placeholder*="Ask Sakhi"]').first
        inp.fill("What is compound interest?")
        inp.press("Enter")
        page.wait_for_timeout(3000)
        
        # 3. Check messages before close
        msgs_before = page.locator('.prose-xs').count()
        print(f"Messages before close: {msgs_before}")
        
        # 4. Click Close button (X)
        close_btn = page.locator('button[aria-label="Close Assistant"]').first
        close_btn.click()
        page.wait_for_timeout(1000)
        
        panel_visible_after_close = page.locator('button[aria-label="Close Assistant"]').is_visible()
        print(f"Panel visible after close: {panel_visible_after_close}")
        
        # 5. Reopen Sakhi
        btn.click(force=True)
        page.wait_for_timeout(1000)
        
        # 6. Check messages after reopen
        msgs_after = page.locator('.prose-xs').count()
        print(f"Messages after reopen on same page: {msgs_after}")
        
        # 7. Now navigate to another page (e.g. /smart-budget)
        page.goto('http://127.0.0.1:3003/smart-budget')
        page.wait_for_timeout(2000)
        
        # Open Sakhi on /smart-budget
        btn2 = page.locator('button[aria-label="Toggle Sakhi AI Assistant"]').first
        btn2.click(force=True)
        page.wait_for_timeout(1000)
        
        msgs_nav = page.locator('.prose-xs').count()
        print(f"Messages after page navigation: {msgs_nav}")
        
        # 8. Refresh the page
        page.reload()
        page.wait_for_timeout(2000)
        btn3 = page.locator('button[aria-label="Toggle Sakhi AI Assistant"]').first
        btn3.click(force=True)
        page.wait_for_timeout(1000)
        msgs_refresh = page.locator('.prose-xs').count()
        print(f"Messages after page refresh: {msgs_refresh}")
        
        browser.close()

if __name__ == '__main__':
    test_close_reopen()

