import core as c, time, json, os

c.boot()
try:
    for j in range(24):
        time.sleep(1)
        if j == 4:
            c.wave(1)
        r = c.snapshot(False)
        a = r["rooms"][0]
        print(
            j,
            r["ready"],
            r["fault"],
            *(a[k] for k in ["decoder", "error", "frames", "p95", "caption"]),
            [(e["kind"], [m["status"] for m in e["models"]]) for e in r["events"]],
            flush=True,
        )
finally:
    c.resize(0)
    os._exit(0)
