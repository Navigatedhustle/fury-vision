"""Presenter and read-only viewer, real staged replay and local inference. No reply text saved."""

from view import page, sync_playwright
from client import get, client, headers
from pathlib import Path
import json, time, hashlib
from datetime import datetime


def run():
    state = get()
    assert (
        state["asr"]
        and state["mode"] == "demo"
        and all(r["source"] == "Replay" and not r["paired"] for r in state["rooms"])
    )
    out = Path("runs") / datetime.now().strftime("%Y%m%d-%H%M%S-care.json")
    print(out)
    report = dict(
        start=datetime.now().astimezone().isoformat(),
        system="headless Chromium, replay with paced synthetic audio",
        tests=[],
        build={
            x: hashlib.sha256(Path(x).read_bytes()).hexdigest()
            for x in [
                "core.py",
                "server.py",
                "review.py",
                "speech.py",
                "public/ui.js",
                "public/care.css",
            ]
        },
    )
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        p = page(b)
        a = page(b, "audience")
        a.set_viewport_size(dict(width=1366, height=768))
        assert not a.get_by_text("Run fall demo").count()
        opts = p.get_by_label("Response source")
        btn = p.get_by_role("button", name="Run fall demo")
        t0 = time.monotonic
        for mode, target in [
            ("help", "Help requested"),
            ("silent", "No response"),
            ("okay", "Reports okay"),
        ]:
            opts.select_option(mode, timeout=15000)
            prior = {e["id"] for e in get()["events"]}
            btn.click(timeout=10000)
            start = t0()
            old = None
            while t0() - start < 62:
                p.wait_for_timeout(250)
                s = get()
                e = next(
                    (
                        x
                        for x in s["events"]
                        if x["room"] == 1
                        and x["id"] not in prior
                        and x["kind"] == "Rapid descent"
                    ),
                    None,
                )
                if not e:
                    continue
                v = e["voice"]
                m = e["models"][0]
                if old != (v, m["status"]):
                    print(mode, round(t0() - start, 2), v, m["status"])
                    old = (v, m["status"])
                    if v=="Asking": p.locator(".early").first.wait_for(timeout=2300)
                    if v in ("Asking", target):
                        p.wait_for_timeout(350)
                        for page_, sz in ((a, "small"), (p, "large")):
                            page_.screenshot(
                                path=f"state/{mode}-{sz}-{v.split()[0]}.png",
                                mask=[page_.locator(".recognized")],
                            )
                if v == target and "done" in m and btn.is_visible():
                    break
            else:
                print("check", p.locator(".notecare").all_text_contents())
                raise AssertionError(mode)
            assert e["audioMode"] == mode
            if mode=="help": assert e.get("details") and e["attempt"] == 2
            assert any(x["id"] == e["id"] for x in s["inbox"]) == (mode != "okay")
            assert bool(e.get("dispatch")) == (mode != "okay")
            assert not e.get("resolved")
            assert "transcript" not in next(
                x
                for x in client.get("/api/state", headers=headers("audience")).json()[
                    "events"
                ]
                if x["id"] == e["id"]
            )
            assert not a.locator(".recognized").count()
            if mode != "okay":
                assert (
                    e["dispatch"]["simulated"]
                    and a.get_by_text("Reviewer alert sent").is_visible()
                )
            else:
                assert a.get_by_text("Reply received").is_visible()
            assert (m.get("usage") or (not Path("state/review.enabled").exists() and m["status"]=="Optional video review disabled")) and all(not r["paired"] for r in s["rooms"][1:])
            res = dict(
                mode=mode,
                voice=v,
                room=1,
                incident=e["id"],
                review=m["status"],
                seconds=m["elapsed"],
                usage=m.get("usage"),
                receipt=bool(e.get("dispatch")),
                review_open=True,
                second_room_unpaired=True,
                audience_redaction=True,
                times=[
                    (t, x.split(" · ")[0])
                    for t, x in e["log"]
                    if x.startswith(("Asking", "Waiting", target, "Reviewer notified", "Details received"))
                ],
            )
            report["tests"].append(res)
            print(res)
            out.write_text(json.dumps(report, indent=2))
        p.get_by_role("button", name="Usage details").click()
        assert p.get_by_role("dialog").is_visible()
        p.get_by_text("Close ×", exact=True).click()
        p.get_by_text("Open evidence", exact=True).click()
        p.wait_for_timeout(500)
        assert p.locator(".shade canvas").count()
        report["evidence_and_usage"] = True
        p.reload()
        opts.select_option("mic")
        btn.click()
        p.get_by_text("Microphone unavailable.", exact=False).wait_for(timeout=5000)
        assert not get()["rooms"][0]["paired"]
        report["unavailable_mic_blocked"] = True
        out.write_text(json.dumps(report, indent=2))
        print("PASS")
        b.close()


if __name__ == "__main__":
    run()
