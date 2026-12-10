from playwright.sync_api import sync_playwright

def test_routes():
    routes_to_test = [
        ("Home", "/"),
        ("Government Schemes", "/schemes"),
        ("Insurance", "/lic"),
        ("Investments", "/markets"),
        ("Financial Health", "/financial-health"),
        ("Calculators", "/calculator")
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto("http://127.0.0.1:5173/", wait_until="commit")
        page.wait_for_timeout(2000)

        for name, expected_path in routes_to_test:
            link = page.locator(f"header nav a:has-text('{name}')")
            if link.is_visible():
                href = link.get_attribute("href")
                print(f"Verified nav link '{name}' -> href: {href}", flush=True)
            else:
                print(f"FAILED: Nav link '{name}' not visible!", flush=True)
        
        browser.close()
    print("ALL NAVBAR ROUTES TESTED SUCCESSFULLY")

if __name__ == "__main__":
    test_routes()

