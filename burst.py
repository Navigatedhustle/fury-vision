"""Fixed-count end-to-end opportunity diagnostic with mandatory workload accounting."""

from bench import *


def run(args):
    n = args.cap
    root = Path("runs") / time.strftime("%Y%m%d-%H%M%S-burst-D")
    root.mkdir()
    state = get()
    if (
        state["mode"] != "demo"
        or any(r["source"] != "Replay" for r in state["rooms"])
        or any(r["paired"] for r in state["rooms"])
    ):
        raise RuntimeError("Busy")
    hosts()
    guard(state)
    profile = dict(
        mode="D",
        kind="burst",
        cap=n,
        hz=10,
        batch=8,
        wait=3,
        source="RTSP staged pair opportunities at fixed N",
        device="HP ZGX Fury G1n GB300",
        vision="RTMDet-s + RTMPose-m FP16, Nemotron 3.5 Super VL NVFP4, Cosmos unavailable",
        deliberate=False,
        deadline=10,
        build={
            f: sha(f)
            for f in ["burst.py", "core.py", "motion.py", "review.py", "public/ui.js"]
        },
    )
    data = dict(
        profile=profile,
        command="./fury bench burst --cap " + str(n),
        id=root.name,
        waves=[],
        stages=[],
        validated=None,
        status="Incomplete · gated Cosmos and no human timing labels",
    )
    raw = json.dumps(profile, sort_keys=True)
    (root / "profile.json").write_text(raw)
    data["hash"] = hashlib.sha256(raw.encode()).hexdigest()
    (root / "profile.sha256").write_text(data["hash"])

    def save_now():
        (root / "run.json").write_text(json.dumps(data, indent=2))

    save_now()
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            p = page(b)
            a = page(b, "audience")
            post("/api/control", dict(op="reset"))
            if n > 1:
                post("/api/control", dict(op="add", value=n - 1))
            time.sleep(6)
            a.get_by_text("Wall", exact=True).click()
            for size in sorted(set(min(x, n) for x in [1, 2, 4, 8, 16, 32, n])):
                hosts()
                guard(get())
                progress(f"{root} · {size} opportunities on {n} rooms")
                t = now()
                ctl("wave", n=size)
                ages = []
                found = []
                faults = []
                while now() - t < 75:
                    time.sleep(0.35)
                    s = get()
                    guard(s)
                    found = [
                        e
                        for e in s["events"]
                        if e["trigger"] >= t and e["room"] <= size
                    ]
                    ages += [
                        r["age"]
                        for r in s["rooms"]
                        if r["id"] > size and r["age"] is not None
                    ]
                    if now() - t > 12 and all(
                        e["models"][0].get("done") for e in found
                    ):
                        break
                if len(found) != size or len(set(e["room"] for e in found)) != size:
                    faults.append("missing or duplicate trigger")
                if any(
                    len([m for m in e["models"] if m["status"] == "Returned"]) != 2
                    for e in found
                ):
                    faults.append("required pair of reviews incomplete")
                if any(e["models"][0].get("elapsed", 999) > 10 for e in found):
                    faults.append("Nemotron deadline missed or unfinished")
                if ages and max(ages) > 1:
                    faults.append("unrelated feed stale")
                times = [e["trigger"] for e in found]
                spread = round(max(times) - min(times), 3) if times else None
                if spread and spread > 1:
                    faults.append("triggers separated by more than a second")
                elapsed = [
                    e["models"][0]["done"] for e in found if "done" in e["models"][0]
                ]
                wave = dict(
                    planned=size,
                    observed=len(times),
                    spread=spread,
                    other_age_max=max(ages, default=None),
                    unavailable="Cosmos · gated",
                    issues=faults,
                    primary_completed=sum(
                        e["models"][0]["status"] == "Returned" for e in found
                    ),
                    primary_clear=round(max(elapsed) - min(times), 2)
                    if elapsed and len(elapsed) == size
                    else None,
                    events=[
                        {
                            k: e[k]
                            for k in (
                                "seq",
                                "trigger",
                                "room",
                                "kind",
                                "voice",
                                "models",
                            )
                        }
                        for e in found
                    ],
                )
                data["waves"].append(wave)
                save_now()
                if len(elapsed) < size:
                    break
            b.close()
    finally:
        post("/api/control", dict(op="reset"))
        progress(str(root) + " · diagnostic only, no validated burst")
