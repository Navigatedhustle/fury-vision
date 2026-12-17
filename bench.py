from view import *
import time, os, json, hashlib, sys, csv, signal, argparse, subprocess, psutil, statistics, math
from time import monotonic as now
import numpy as np
from pathlib import Path


def sha(p):
    return hashlib.file_digest(Path(p).open("rb"), "sha256").hexdigest()


def ctl(op, **args):
    return post("/api/bench", dict(op=op, **args))


def progress(msg):
    print(msg, flush=True)
    Path("state/progress").write_text(msg + "\n")


def cancel(*a):
    Path("state/cancel").touch()


def metrics(a):
    return (
        dict(
            zip(
                ["p50", "p95", "p99", "max"],
                [round(float(x), 3) for x in np.percentile(a, [50, 95, 99, 100])],
            )
        )
        if a
        else {}
    )


def gate(room, start, profile):
    mode = profile["mode"]
    hz = profile["hz"]
    issues = []
    frames = [r for r in room["decoded"] if start <= r[0] < start + 60]
    rows = [r for r in room["trace"] if start <= r[0] < start + 60]
    decoded = len({r[1] for r in frames})
    completed = len({r[1] for r in rows})
    if decoded < 1782:
        issues.append("decode <99%")
    if mode != "A" and completed < 60 * hz * 0.99:
        issues.append("analysis <99%")
    ages = [
        (r[3 if mode == "A" else 6] - r[0]) * 1000
        for r in (frames if mode == "A" else rows)
    ]
    age = metrics(ages)
    if age.get("p95", 1e6) > 500:
        issues.append("age >500ms")
    times = (
        [start]
        + [r[3 if mode == "A" else 6] for r in (frames if mode == "A" else rows)]
        + [start + 60]
    )
    gap = max(np.diff(times))
    if gap > 1:
        issues.append("gap >1s")
    if ages and np.mean(ages[-5 * hz :]) > np.mean(ages[: 5 * hz]) + 100:
        issues.append("growing backlog")
    if room["errors"] or room["drops"]:
        issues.append("error or queue loss")
    if "1920×1080 h264" not in room["decoder"]:
        issues.append("profile mismatch")
    return dict(
        decoded=decoded,
        completed=completed,
        missing_decode=max(0, 1800 - decoded),
        unfinished=max(0, 60 * hz - completed) if mode != "A" else 0,
        late=sum(t > 500 for t in ages),
        intentional=decoded
        - sum((f[1] * hz) // 30 != ((f[1] - 1) * hz) // 30 for f in frames),
        no_person=sum(f[9] for f in rows),
        crops=sum(f[7] for f in rows),
        mbps=round(sum(f[4] for f in frames) * 8 / 60e6, 3),
        gap=round(float(gap), 3),
        age=age,
        queue=metrics([(r[4] - r[3]) * 1000 for r in rows]),
        compute=metrics([(r[5] - r[4]) * 1000 for r in rows]),
        issues=issues,
    )


def full_gate(jobs, required, misses=0, duplicates=0, false_escalations=0, lost_help=0):
    if (
        not required
        or len(jobs) != required
        or misses
        or duplicates
        or false_escalations
        or lost_help
    ):
        return False
    return (
        all(
            j.get("both")
            and j.get("contact_delay", 99) <= 2
            and j.get("voice")
            and j.get("qa")
            for j in jobs
        )
        and metrics([j["seconds"] for j in jobs])["p95"] <= 10
    )


def guard(s):
    if Path("state/cancel").exists():
        raise InterruptedError("operator stop")
    m = s["stats"]
    if (
        not m.get("free")
        or m["free"] < 24
        or m["available"] < 32
        or not m.get("temp")
        or m["temp"] >= 78
        or m["cpu"] > 92
    ):
        raise InterruptedError("resource reserve")
    if s["fault"] and "Deliberate" not in s["fault"]:
        raise InterruptedError(s["fault"])
    if max([(x["age"] or 0) for x in s["rooms"]] + [0]) > 8:
        raise InterruptedError("excessive lag")


def hosts():
    pids = subprocess.check_output(
        ["nvidia-smi", "-i", "1", "--query-compute-apps=pid", "--format=csv,noheader"],
        text=True,
    ).splitlines()
    for pid in pids:
        if pid.isdigit() and Path("/proc/" + pid + "/cwd").resolve() != Path.cwd():
            raise InterruptedError("unrelated GPU job")


def save(path, rows):
    if rows:
        with path.open("w") as f:
            w = csv.DictWriter(f, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(rows)


def stage(root, b, p, n, seed, fault):
    hosts()
    guard(get())
    folder = root / f"{n}-{seed}"
    folder.mkdir(exist_ok=True)
    mode = p["mode"]
    pub = ctl(
        "start", mode=mode, n=n, hz=p["hz"], seed=seed, batch=p["batch"], wait=p["wait"]
    )
    procs = [
        psutil.Process(i)
        for i in pub["pids"] + [int(Path("state/rtsp.pid").read_text())]
    ]
    for proc in procs:
        proc.cpu_percent()
    pages = []
    previews = []
    problems = []
    samples = []
    if mode != "A":
        focus = page(b)
        wall = page(b)
        pages = [focus, wall]
        wall.get_by_text("Wall", exact=True).click()
        wall.get_by_text("16", exact=True).first.click()
        for tab in pages:
            tab.on("pageerror", lambda e: problems.append("render error"))
            tab.on(
                "response",
                lambda res: previews.append(float(res.headers["x-lag"]))
                if "x-lag" in res.headers and "idx=-1&" in res.url
                else None,
            )
    progress(f"{root.name} · {mode} · {n} warm-up")
    time.sleep(7)
    guard(get())
    previews.clear()
    start = now()
    fired = False
    lastcheck = -1
    while now() - start < 60:
        elapsed = now() - start
        if int(elapsed) // 10 != lastcheck:
            lastcheck = int(elapsed) // 10
            hosts()
            progress(f"{root.name} · {mode} · {n} · {elapsed:.0f}/60 s")
        if elapsed > 10 and not fired:
            if mode != "A":
                ctl("wave", n=min(2, n))
            if fault:
                ctl("break")
            fired = True
        s = get()
        guard(s)
        if len(s["rooms"]) != n or any((r["age"] or 0) > 1 for r in s["rooms"]):
            problems.append("stale room")
        if mode != "A":
            if (
                s["viewers"] < 2
                or wall.locator(".tile").count() != min(n, 16)
                or focus.locator(".lag").first.inner_text() == "STALE"
            ):
                problems.append("renderer unavailable")
        samples.append(
            dict(
                t=round(elapsed, 2),
                publisher_cpu=sum(proc.cpu_percent() for proc in procs),
                **s["stats"],
            )
        )
        time.sleep(min(1, max(0, 60 - (now() - start))))
    time.sleep(0.55)
    data = ctl("traces")
    s = get()
    for tab in pages:
        tab.close()
    if mode != "A" and (not previews or max(previews) > 1000):
        problems.append("preview missing or stale")
    rows = []
    details = {}
    for i, r in data.items():
        m = gate(r, start, p)
        details[i] = m
        problems.extend([i + " " + x for x in m["issues"]])
        rows.append(
            dict(
                room=i,
                decoder=r["decoder"],
                errors=r["errors"],
                drops=r["drops"],
                **{k: v for k, v in m.items() if not isinstance(v, dict)},
                **m["age"],
            )
        )
        with (folder / (i + ".csv")).open("w") as f:
            w = csv.writer(f)
            w.writerow(
                "scheduled seq ingest decode start end update crops batch missing".split()
            )
            w.writerows(r["trace"] if mode != "A" else r["decoded"])
    save(folder / "streams.csv", rows)
    save(folder / "resources.csv", samples)
    events = [
        {
            k: e.get(k)
            for k in ["room", "track", "id", "seq", "trigger", "kind", "log", "models"]
        }
        for e in s["events"]
    ]
    (folder / "events.json").write_text(json.dumps(events, indent=2))
    worst = max(details, key=lambda i: details[i]["age"].get("p95", 99999))
    result = dict(
        n=n,
        seed=seed,
        start=start,
        seconds=60,
        worst=worst,
        p95=details[worst]["age"].get("p95"),
        issues=sorted(set(problems)),
        events=len(events),
        preview=metrics(previews),
        renders=len(previews),
        rooms=details,
        mean_publisher_cpu=round(
            statistics.mean(m["publisher_cpu"] for m in samples), 2
        ),
        peak_gpu=max(m["gpu"] for m in samples),
        peak_decode=max(m["dec"] for m in samples),
        peak_cpu=max(m["cpu"] for m in samples),
    )
    (folder / "stage.json").write_text(json.dumps(result, indent=2))
    return result


def main():
    a = argparse.ArgumentParser()
    a.add_argument("kind", choices=["quick", "validate", "burst"])
    a.add_argument("--mode", choices=["A", "B", "C"], default="B")
    a.add_argument("--cap", type=int, default=4, choices=range(1, 37))
    a.add_argument("--hz", type=int, choices=[4, 10, 30], default=10)
    a.add_argument("--batch", type=int, default=8, choices=range(1, 9))
    a.add_argument("--wait", type=int, default=3, choices=range(11))
    a.add_argument("--fault", action="store_true")
    a.add_argument("--resume")
    a.add_argument("--fixed", action="store_true")
    args = a.parse_args()
    mode = "C" if args.kind == "validate" else args.mode
    if args.kind == "burst":
        from burst import run

        return run(args)
    root = Path("runs") / (
        Path(args.resume).name
        if args.resume
        else time.strftime("%Y%m%d-%H%M%S-") + args.kind + "-" + mode
    )
    root.mkdir(exist_ok=True)
    p = dict(
        schema=1,
        mode=mode,
        kind=args.kind,
        cap=args.cap,
        hz=args.hz,
        batch=args.batch,
        wait=args.wait,
        deliberate=args.fault,
        fixed=args.fixed,
        source="loopback RTSP/TCP H264 1080p30 4Mbps GOP60, transcoded 720p",
        device="HP ZGX Fury G1n · NVIDIA GB300 · driver 595.99.02",
        vision="RTMDet-s 640² + RTMPose-m 256×192 FP16 TensorRT 10.16.1.11",
        gates=[0.99, 500, 1],
        build={
            f: sha(f)
            for f in [
                "bench.py",
                "server.py",
                "core.py",
                "motion.py",
                "vision.py",
                "publish.py",
                "public/ui.js",
                "media/sources.json",
                "models/raw.plan",
                "models/pose.plan",
            ]
        },
    )
    if mode == "C":
        p["build"].update(
            {
                f: sha(f)
                for f in [
                    "validation.py",
                    "review.py",
                    "speech.py",
                    "audited.sha256",
                    "state/labels.json",
                ]
                if Path(f).exists()
            }
        )
        p["seeds"] = [11, 22, 33]
        p["warmup"] = 60
        p["duration"] = 900
        p["model_deadline"] = 10
    h = hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()
    if args.resume and (root / "profile.sha256").read_text() != h:
        raise ValueError("profile changed")
    (root / "profile.sha256").write_text(h)
    (root / "profile.json").write_text(json.dumps(p, indent=2))
    run = dict(
        id=root.name,
        profile=p,
        hash=h,
        command="./fury bench " + " ".join(sys.argv[1:]),
        quality="unverified · no human labels",
        validated=None,
        stages=[],
        status="provisional",
    )
    path = root / "run.json"
    if args.resume:
        run = json.loads(path.read_text())

    def flush():
        path.write_text(json.dumps(run, indent=2))
        save(
            root / "stages.csv",
            [{k: v for k, v in s.items() if k != "rooms"} for s in run["stages"]],
        )

    if mode == "C" or args.kind != "quick":
        from validation import preflight, validate

        problems = preflight()
        if problems or args.kind == "quick":
            run["status"] = "Blocked · " + ", ".join(problems or ["use validate for C"])
            flush()
            progress(run["status"])
            return
        validate(root, run, flush)
        progress(run["status"])
        return
    signal.signal(signal.SIGTERM, cancel)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            lo = 0
            hi = None
            tested = {}

            def check(n):
                seed = 2 if args.fixed else len(tested)
                if len(tested) < len(run["stages"]):
                    res = run["stages"][len(tested)]
                else:
                    res = stage(root, b, p, n, seed, args.fault)
                    run["stages"].append(res)
                    flush()
                tested[n] = not res["issues"]
                return tested[n]

            n = args.cap if args.fixed else 1
            while True:
                if not check(n):
                    hi = n
                    break
                lo = n
                if n >= args.cap:
                    break
                n = min(n * 2, args.cap)
            if hi and lo and not args.fault:
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    if check(mid):
                        lo = mid
                    else:
                        hi = mid
                if lo > 1 and lo - 1 not in tested:
                    check(lo - 1)
            run["status"] = f"provisional throughput only · pass {lo} · " + (
                f"failed {hi}" if hi else "budget cap reached"
            )
            b.close()
    except Exception as err:
        run["status"] = "inconclusive · " + (
            str(err) if isinstance(err, InterruptedError) else type(err).__name__
        )
        raise
    finally:
        flush()
        progress(f"{root} · {run['status']}")
        ctl("end")


if __name__ == "__main__":
    main()
