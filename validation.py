"""Offline evaluator. Labels never enter the analytics or model processes."""

import time, json, subprocess, threading, wave, os, hashlib, csv
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from websockets.sync.client import connect
from bench import (
    get,
    post,
    ctl,
    hosts,
    guard,
    metrics,
    gate,
    sha,
    progress,
    save,
    page,
    sync_playwright,
    now,
)
from client import origin
import httpx


def preflight():
    issues = []
    for port, file in [(18787, "vkey"), (18788, "ckey")]:
        try:
            assert Path("state/" + file).is_file()
            assert (
                httpx.get(
                    "http://127.0.0.1:" + str(port) + "/health",
                    timeout=2,
                    trust_env=False,
                ).status_code
                == 200
            )
        except Exception:
            issues.append(
                "Cosmos unavailable (weights gated HTTP 401)"
                if port == 18788
                else "Nemotron unavailable"
            )
    if not get()["asr"]:
        issues.append("Parakeet unavailable")
    try:
        labels = json.loads(Path("state/labels.json").read_text())
        for clip in ("8", "1"):
            l = labels[clip]
            assert l["human_checked"] is True and l["sha256"] == sha(
                "media/" + clip + ".mp4"
            )
            assert 0 <= l["onset"] < l["contact"] < 12
    except Exception:
        issues.append("missing human-checked onset and contact labels")
    return issues


def schedule(n, seed):
    # Clock seconds relative to measurement. Leave time for final listening deadlines.
    return [
        dict(
            room=i + 1,
            at=300 * j + 3 + (i * 263 / n),
            clip=8 if (j + i + seed) % 2 == 0 else 1,
            audio=["help", "okay", "silence"][(i + j + seed) % 3],
        )
        for j in range(3)
        for i in range(n)
    ]


def evaluate(plan, labels, records):
    jobs = []
    fail = []
    used = set()
    for case in plan:
        label = labels[str(case["clip"])]
        ts = case["start"]
        matches = [
            e
            for e in records
            if e["room"] == case["room"] and ts + label["onset"] <= e["at"] < ts + 14
        ]
        if len(matches) != 1:
            fail.append("miss" if not matches else "duplicate")
            continue
        e = matches[0]
        used.add(e["id"])
        m = e["models"][:2]
        rapid = case["clip"] == 8
        if rapid and (
            e["kind"] != "Rapid descent" or e["trigger"] - ts - label["contact"] > 2
        ):
            fail.append("sentinel alert")
        if not rapid and (e.get("receipt") or e["kind"] == "Rapid descent"):
            fail.append("false escalation or alert")
        if rapid:
            expected = {
                "help": "Help requested",
                "okay": "Reports okay",
                "silence": "No response",
            }[case["audio"]]
            if e["voice"] != expected or (
                expected != "Reports okay" and not e.get("receipt")
            ):
                fail.append("voice workload")
        if len(m) != 2 or any(z.get("status") != "Returned" for z in m):
            fail.append("missing review")
            continue
        jobs.append(max(z["done"] for z in m) - e["trigger"])
    if len(used) != len(records):
        fail.append("extra incident")
    if not jobs or len(jobs) != len(plan) or metrics(jobs)["p95"] > 10:
        fail.append("dual review deadline or incomplete workload")
    if not all(any(c["clip"] == k for c in plan) for k in (1, 8)):
        fail.append("unbalanced")
    return fail, metrics(jobs)


class Endpoint:
    def __init__(self, i):
        self.w = connect(
            origin.replace("http:", "ws:") + "/ws", origin=origin, proxy=None
        )
        self.w.send(
            json.dumps(
                dict(
                    token=Path("state/presenter").read_text().strip(), mic=True, pair=i
                )
            )
        )
        self.busy = False
        self.sent = set()
        self.stopped = False

    def tick(self, e, kind):
        j = e["prompt"]
        key = (e["id"], j)
        if self.busy or j is None or key in self.sent:
            return
        self.sent.add(key)
        self.busy = True

        def listen():
            try:
                with wave.open(f"state/care-{j}.wav", "rb") as f:
                    dur = f.getnframes() / f.getframerate()
                    f.readframes(f.getnframes())
                time.sleep(dur)
                if self.stopped:
                    return
                self.w.send(json.dumps(dict(id=e["id"], prompt=j)))
                if j == 2:
                    return
                pcm = b""
                if j == 0 and kind != "silence":
                    pcm = subprocess.check_output(
                        [
                            "bin/ffmpeg",
                            "-v",
                            "error",
                            "-i",
                            "state/care-" + ("3" if kind == "help" else "4") + ".wav",
                            "-ar",
                            "16000",
                            "-f",
                            "s16le",
                            "-",
                        ]
                    )
                pcm += bytes(260000)
                start = now()
                for idx in range(0, 256000, 3200):
                    if self.stopped:
                        break
                    time.sleep(max(0, start + 0.1 + idx / 32000 - now()))
                    if self.stopped:
                        break
                    self.w.send(b"A" + pcm[idx : idx + 3200])
            finally:
                self.busy = False

        threading.Thread(target=listen, daemon=True).start()

    def close(self):
        self.stopped = True
        self.w.close()


def trial(root, b, n, seed, p):
    guards = get()
    guard(guards)
    hosts()
    folder = root / f"{n}-{seed}"
    folder.mkdir(exist_ok=True)
    labels = json.loads(Path("state/labels.json").read_text())
    plan = schedule(n, seed)
    records = {}
    fail = []
    answers = []
    sessions = {}
    ctl("start", mode="C", n=n, hz=p["hz"], seed=seed, batch=p["batch"], wait=p["wait"])
    time.sleep(3)
    focus = page(b)
    wall = page(b, "audience")
    wall.get_by_text("Wall", exact=True).click()
    wall.get_by_text("16", exact=True).first.click()

    def ask():
        t = now()
        r = post(
            "/api/ask",
            dict(question="Which rooms showed a rapid descent and who got back up?"),
        )
        return dict(start=t, latency=now() - t, ok="Nemotron:" in r["answer"])

    pool = ThreadPoolExecutor(1)
    try:
        for i in range(1, n + 1):
            sessions[i] = Endpoint(i)
        t0 = now() + 60
        log = -10
        telemetry = []
        while now() < t0 + 900:
            t = now() - t0
            s = get()
            guard(s)
            if t - log >= 10:
                hosts()
                progress(f"{root} · N={n} seed {seed} · {int(t)}/900")
                log = t
            if t >= 0:
                telemetry.append(dict(t=t, **s["stats"]))
                if len(s["rooms"]) != n or any(
                    (r["age"] or 0) > 1 or not r["paired"] for r in s["rooms"]
                ):
                    fail.append("stale or disconnected")
                if (
                    s["viewers"] < 2
                    or wall.locator(".tile").count() != min(n, 16)
                    or focus.locator(".lag").first.inner_text() == "STALE"
                ):
                    fail.append("render")
                for item in plan:
                    if "start" not in item and t >= item["at"] - 0.5:
                        item["start"] = ctl(
                            "case",
                            i=item["room"],
                            clip=item["clip"],
                            at=t0 + item["at"],
                        )["target"]
                if len(answers) < 15 and t >= 60 * len(answers) + 24:
                    answers.append(pool.submit(ask))
                for e in s["events"]:
                    records[e["id"]] = {k: v for k, v in e.items() if k != "transcript"}
                    recent = next(
                        (
                            a
                            for a in reversed(plan)
                            if "start" in a
                            and a["room"] == e["room"]
                            and e["at"] >= a["start"]
                        ),
                        None,
                    )
                    if recent:
                        sessions[e["room"]].tick(e, recent["audio"])
            time.sleep(0.2)
        trace = ctl("traces")
        rows = []
        for i, r in trace.items():
            with (folder / (i + ".csv")).open("w") as f:
                csv.writer(f).writerows(r["trace"])
            for j in range(15):
                m = gate(r, t0 + j * 60, p)
                fail += m["issues"]
                rows.append(dict(room=i, minute=j, **m))
        save(folder / "streams.csv", rows)
        save(folder / "resources.csv", telemetry)
        if len(answers) != 15 or not all(
            f.done() and f.result()["ok"] for f in answers
        ):
            fail.append("missing Q&A")
        obs = list(records.values())
        if not all("start" in item for item in plan):
            fail.append("missing opportunities")
        else:
            errors, durations = evaluate(plan, labels, obs)
            fail += errors
        (folder / "cases.json").write_text(
            json.dumps(
                dict(
                    plan=plan,
                    events=obs,
                    queries=[f.result() for f in answers if f.done()],
                ),
                indent=2,
            )
        )
        worst = max(rows, key=lambda r: r["age"].get("p95", 1e6))
        return dict(
            n=n,
            seconds=900,
            seed=seed,
            worst=worst["room"],
            p95=worst["age"].get("p95"),
            issues=sorted(set(fail)),
            events=len(obs),
            renders=len(telemetry),
            peak_gpu=max(a["gpu"] for a in telemetry),
            peak_decode=max(a["dec"] for a in telemetry),
            peak_cpu=max(a["cpu"] for a in telemetry),
            mean_publisher_cpu=None,
        )
    finally:
        for obj in sessions.values():
            obj.close()
        pool.shutdown(wait=False, cancel_futures=True)
        focus.close()
        wall.close()
        ctl("end")


def validate(root, run, flush):
    p = run["profile"]
    failed = None
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for n in range(1, p["cap"] + 1):
            for seed in (11, 22, 33):
                done = next(
                    (
                        stage
                        for stage in run["stages"]
                        if (stage["seed"], stage["n"]) == (seed, n)
                    ),
                    None,
                )
                if done is None:
                    done = trial(root, b, n, seed, p)
                    run["stages"].append(done)
                    flush()
                if done["issues"]:
                    failed = n
                    break
            if failed:
                break
            run["validated"] = n
            Path("state/validated.json").write_text(
                json.dumps(dict(count=n, hash=run["hash"], id=run["id"]))
            )
            flush()
        run["status"] = (
            "functional or deadline failure at " + str(failed)
            if failed
            else "budget cap reached"
        )
        b.close()
        flush()
