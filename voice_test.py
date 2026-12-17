from client import *
from view import page, sync_playwright
from websockets.sync.client import connect
import time, json, subprocess


def run():
    post("/api/control", {"op": "reset"})
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        p = page(browser)
        a = page(browser, "audience")
        with connect(
            origin.replace("http:", "ws:") + "/ws", origin=origin, proxy=None
        ) as w:
            w.send(
                json.dumps(
                    dict(
                        token=Path("state/presenter").read_text().strip(),
                        mic=True,
                        pair=1,
                    )
                )
            )
            time.sleep(2.7)
            post("/api/control", dict(op="pair"))
            start = time.monotonic()
            sent = False
            heard = False
            while time.monotonic() - start < 65:
                state = get()
                e = next((e for e in state["events"] if e["room"] == 1), None)
                if e and e.get("prompt") == 0 and not heard:
                    time.sleep(1.8)
                    w.send(json.dumps(dict(id=e["id"], prompt=0)))
                    heard = True
                if e and e["voice"] == "Waiting" and not sent:
                    samples = subprocess.check_output(
                        [
                            "bin/ffmpeg",
                            "-v",
                            "error",
                            "-i",
                            "state/3.wav",
                            "-f",
                            "s16le",
                            "-ar",
                            "16000",
                            "-",
                        ]
                    ) + bytes(30000)
                    for i in range(0, len(samples), 4096):
                        w.send(b"A" + samples[i : i + 4096])
                        time.sleep(0.128)
                    sent = True
                if (
                    len(state["events"]) == 2
                    and all(
                        m.get("done")
                        for x in state["events"]
                        for m in x["models"]
                        if m["model"].startswith("nvidia/NVIDIA")
                    )
                    and sent
                ):
                    break
                time.sleep(0.18)
            data = [
                {k: v for k, v in e.items() if k not in ("transcript", "source")}
                for e in state["events"]
            ]
            Path("runs/paired-review.json").write_text(json.dumps(data, indent=2))
            print(
                [
                    (
                        x["room"],
                        x["kind"],
                        x["voice"],
                        [m["status"] for m in x["models"]],
                    )
                    for x in data
                ]
            )
            assert any(
                x["voice"] == "Help requested" and x.get("receipt") for x in data
            )
            assert all(
                "transcript" not in e
                for e in httpx.get(
                    origin + "/api/state", headers=headers("audience"), trust_env=False
                ).json()["events"]
            )
            assert all(x["room"] == 1 or x["voice"] != "Help requested" for x in data)
            browser.close()


if __name__ == "__main__":
    run()
