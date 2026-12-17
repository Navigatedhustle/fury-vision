from client import *
from playwright.sync_api import sync_playwright


def page(b, role="presenter", path=""):
    p = b.new_page(viewport={"width": 1920, "height": 1080})
    p.on("pageerror", lambda e: print("Page error", str(e)[:100]))
    p.goto(origin + "/" + path + "#" + Path("state/" + role).read_text().strip())
    p.wait_for_selector("canvas, .endpoint button", timeout=10000)
    return p


if __name__ == "__main__":
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p = page(b)
        p.wait_for_timeout(1300)
        p.screenshot(path="state/ui.png")
        print(p.locator("body").evaluate("x=>x.scrollHeight"))
        b.close()
