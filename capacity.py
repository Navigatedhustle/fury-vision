"""Bounded replay-only ramp, using actual decoder and motion completion records."""
import json
import threading
import time
from pathlib import Path
import numpy as np

MAX_FEEDS = 64
clock = time.monotonic
lock = threading.RLock()
stop = threading.Event()
report = {"active": False, "stages": [], "phase":"Ready", "limit":MAX_FEEDS}
latest = Path("state/capacity.json")
if latest.exists():
    try:
        report = json.loads(latest.read_text())
    except (OSError, ValueError):
        pass


def assess(room, start, seconds, counters):
    end = start + seconds
    decoded = [x for x in room.decoded.copy() if start <= x[0] < end]
    done = [x for x in room.trace.copy() if start <= x[0] < end]
    fps = len({x[1] for x in done}) / seconds
    decode = len({x[1] for x in decoded}) / seconds
    lags = [(x[6]-x[0])*1000 for x in done]
    p95 = float(np.percentile(lags, 95)) if lags else None
    stamps = [start]+[x[6] for x in done]+[end]
    gap = max(b-a for a,b in zip(stamps,stamps[1:]))
    issues = []
    if decode < 29.7: issues.append("decode below 29.7 fps")
    if fps < 9.9: issues.append("analysis below 9.9 fps")
    if p95 is None or p95 > 500: issues.append("p95 over 500 ms" if lags else "no samples")
    if gap > 1: issues.append("gap over 1 s")
    if len(lags)>=40 and np.mean(lags[-20:]) > np.mean(lags[:20])+100: issues.append("growing delay")
    if room.drops>counters[0] or room.errors>counters[1] or room.error: issues.append("queue loss or decoder error")
    if "1920×1080 h264" not in room.decoder: issues.append("input profile changed")
    return dict(room=room.id, fps=round(fps,3), decode=round(decode,3),
                p95=round(p95,1) if lags else None, gap=round(gap,3),
                drops=room.drops-counters[0], errors=room.errors-counters[1], issues=issues)


def snapshot():
    return report.copy()


def last_long_run(previous):
    if (previous.get("seconds") in (10,60) and previous.get("phase")=="Complete"
            and previous.get("stages")):
        return {key:previous.get(key) for key in ("seconds","started","best","failed","file")}
    return previous.get("lastLong")


def start(c, seconds):
    global report
    with lock:
        if (seconds not in (3,10,60) or not c.ready or c.mode!="demo" or c.auto or c.pairs
            or not c.rooms or any(not r.pub for r in c.rooms.values()) or report["active"]):
            return False
        stop.clear()
        report=dict(active=True,phase="Preparing",seconds=seconds,baseline=len(c.rooms),
                    quick=seconds==3, samples=[], before=reading(c), lastLong=last_long_run(report),
                    target=len(c.rooms),best=None,failed=None,stages=[],limit=MAX_FEEDS,
                    started=time.strftime("%Y-%m-%d %H:%M:%S %Z"))
        c.spawn(run,c)
        return True


def check(c):
    if stop.is_set(): raise InterruptedError("Stopped by presenter")
    m=c.stats
    if c.fault or c.mode!="demo": raise InterruptedError(c.fault or "Monitoring mode changed")
    if (not m.get("temp") or m["temp"]>=78 or (m.get("free") or 0)<24
        or (m.get("available") or 0)<32 or m["cpu"]>92):
        raise InterruptedError("Stopped for resource reserve")


def reading(c):
    data=c.stats
    return dict(**{k:data.get(k) for k in ("gpu","cpu","dec","watts","vram","stamp")},
                feeds=len(c.rooms))


def record(c):
    sample=reading(c)
    history=report["samples"]
    if not history or history[-1]["stamp"]!=sample["stamp"]:
        report["samples"]=[*history[-119:],sample]


def wait(c,seconds):
    end=clock()+seconds
    while clock()<end:
        check(c)
        record(c)
        report["remaining"]=max(0,round(end-clock(),1))
        stop.wait(min(.2,max(0,end-clock())))


def stage(c,n):
    report.update(phase="Scaling",target=n,remaining=0)
    while len(c.rooms)!=n:
        check(c)
        if len(c.rooms)>n:
            c.rooms.popitem()[1].close()
        else:
            i=len(c.rooms)+1
            r=c.Room(i,seed=3)
            r.load_only=True
            c.rooms[i]=r
            stop.wait(.075)
    report.update(phase="Warming up")
    if report["quick"]:
        # Bound startup even if a stream never reports. Score all streams after that.
        until=clock()+4
        while clock()<until and any(len(r.trace)<4 for r in c.rooms.values()):
            wait(c,.1)
        wait(c,.12)
    else:
        wait(c,4)
    rooms=list(c.rooms.values())
    counters=[(r.drops,r.errors) for r in rooms]
    start=clock()
    since=time.time()
    report.update(phase="Measuring")
    wait(c,report["seconds"])
    report.update(phase="Scoring")
    wait(c,.55)
    samples=[x for x in report["samples"] if x["feeds"]==n and x["stamp"]>=since]
    peaks={k:max((x[k] for x in samples if x[k] is not None),default=None)
           for k in ("gpu","cpu","dec","watts","vram")}
    rows=[assess(r,start,report["seconds"],b) for r,b in zip(rooms,counters)]
    failures=[r for r in rows if r['issues']]
    slowest=max(rows,key=lambda r:r['p95'] or 0)
    first=min(failures, key=lambda r:r["fps"]) if failures else slowest
    return dict(n=n, peaks=peaks, passed=not failures, bad=len(failures), worst=first["room"], issues=first["issues"],
                fps=min(r["fps"] for r in rows), decode=min(r["decode"] for r in rows),
                p95=slowest["p95"],gap=max(r["gap"] for r in rows),
                drops=sum(r["drops"] for r in rows), rows=rows)


def run(c):
    base=report["baseline"]
    lo=hi=None
    n=base
    details=[]
    phase="Complete"
    try:
        while True:
            result=stage(c,n)
            details.append(result.pop("rows"))
            if result["passed"]: lo=n
            else: hi=n
            report.update(best=lo,failed=hi,stages=[*report["stages"],result])
            if report["quick"] and (hi or n>=16): break
            if lo is None or (hi and hi-lo<=1) or lo==MAX_FEEDS: break
            n=(hi+lo)//2 if hi else min(16 if report["quick"] else MAX_FEEDS,lo*2)
    except InterruptedError as err:
        phase=str(err)
    except Exception as err:
        phase="Test interrupted · "+type(err).__name__
    finally:
        report["phase"]="Restoring feeds"
        while len(c.rooms)>base:
            c.rooms.popitem()[1].close()
        with lock:
            report.update(phase=phase,active=False,remaining=0,finished=time.strftime("%H:%M:%S"))
            filename=time.strftime("%Y%m%d-%H%M%S-capacity.json")
            report["file"]=filename
            report["lastLong"]=last_long_run(report)
            Path("runs",filename).write_text(json.dumps(dict(report,measurements=details),indent=2))
            tmp=latest.with_suffix(".tmp")
            tmp.write_text(json.dumps(report))
            tmp.replace(latest)
