from playwright.sync_api import sync_playwright

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1280, 'height': 800})
        page.goto('http://127.0.0.1:3003/')
        page.wait_for_timeout(2000)
        
        # Click Sakhi button to open panel with force=True because of floating animation
        sakhi_btn = page.locator('button[aria-label="Toggle Sakhi AI Assistant"]').first
        print("Clicking Sakhi button with force=True...")
        sakhi_btn.click(force=True)
        page.wait_for_timeout(1500)
        
        page.screenshot(path='scratch/sakhi_now.png')
        print("Screenshot saved to scratch/sakhi_now.png")
        browser.close()

if __name__ == '__main__':
    main()
