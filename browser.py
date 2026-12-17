from view import *
import time, json
from pathlib import Path


def check():
    assert get()["mode"] == "demo"
    post("/api/control", dict(op="reset"))
    with sync_playwright() as playwright:
        b = playwright.chromium.launch(
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
            ]
        )
        p = page(b,path="?view=console")
        a = page(b, "audience")
        assert not a.get_by_text("▶ Staged pair").count()
        assert get()["viewers"] >= 2
        p.wait_for_timeout(2400)
        start = get()["rooms"][0]["frames"]
        p.get_by_text("▶ Staged pair").click()
        p.wait_for_timeout(1000)
        assert len(get()["rooms"]) == 2
        p.get_by_text("+1", exact=True).click()
        p.wait_for_timeout(700)
        assert len(get()["rooms"]) == 3
        p.get_by_text("Wall", exact=True).click()
        for n in [1, 4, 9, 16, 36]:
            p.locator("button").filter(
                has_text=__import__("re").compile("^" + str(n) + "$")
            ).first.click()
            p.wait_for_timeout(150)
            assert p.locator(".tile").count() == min(3, n)
        p.locator(".tile").first.click()
        for view in ["Console", "Portrait"]:
            p.get_by_text(view, exact=True).first.click()
            p.wait_for_timeout(600)
            rects = p.locator(".rank").evaluate_all(
                "(els)=>els.map(x=>x.getBoundingClientRect()).sort((a,b)=>a.y-b.y)"
            )
            assert len(rects) == 8 and all(
                a["bottom"] < b["y"] + 1 for a, b in zip(rects, rects[1:])
            )
            assert p.evaluate("document.body.scrollWidth<=innerWidth")
            if view == "Portrait":
                r = p.locator(".portrait").bounding_box()
                assert abs(r["width"] / r["height"] - 9 / 16) < 0.02
                p.get_by_text("Exit portrait").click()
        p.wait_for_timeout(4500)
        assert get()["rooms"][0]["frames"] > start
        snap = get()
        print(
            "stage events", [(e["room"], e["kind"]) for e in snap["events"]], flush=True
        )
        assert len(snap["events"]) >= 2
        p.locator(".event").first.click()
        p.get_by_text("▶ 4×").click()
        p.get_by_text("Raw + pose").click()
        p.wait_for_timeout(500)
        assert p.locator(".modal canvas").count() == 2
        p.get_by_text("Acknowledge", exact=True).click()
        p.get_by_text("Close ×").click()
        p.get_by_text("Stall pinned · 5s").click()
        p.get_by_text("INPUT STALE", exact=True).wait_for(timeout=4000)
        p.get_by_text("INPUT STALE", exact=True).wait_for(state="hidden", timeout=11000)
        print("stall and recovery", get()["rooms"][0]["age"])
        post("/api/control", dict(op="browser"))
        q = page(b, path="?endpoint=4")
        q.get_by_text("Enable audio & authorized camera").click()
        q.wait_for_timeout(3000)
        cam = get()["rooms"][-1]
        assert cam["paired"] and cam["frames"] > 3
        print("synthetic browser device", cam["frames"])
        q.close()
        p.wait_for_timeout(400)
        assert not get()["rooms"][-1]["paired"]
        failed = []
        p.on("pageerror", lambda e: failed.append(type(e).__name__))
        p.add_init_script(
            """window.WebSocket=class extends window.WebSocket{constructor(...args){super(...args);window.furySocket=this}}"""
        )
        p.reload()
        p.wait_for_selector("canvas")
        p.context.set_offline(True)
        p.evaluate("window.furySocket.close()")
        p.get_by_text("Gateway stale", exact=False).wait_for(timeout=6000)
        p.context.set_offline(False)
        p.get_by_text("Gateway stale", exact=False).wait_for(
            state="hidden", timeout=6500
        )
        assert not failed
        print("gateway disconnect + reconnect")
        post("/api/control", dict(op="reset"))
        print("viewer and layout checks complete")
        b.close()


if __name__ == "__main__":
    check()
