import capacity
from itertools import islice
from handoff import inbox
import os, sys, subprocess, threading, time, uuid, sqlite3, queue, signal, math, json
from pathlib import Path
from collections import deque
import av, cv2 as cv, numpy as np, psutil, pynvml as nv
from av.codec.hwaccel import HWAccel
from publish import now, read
from motion import Motion, blank, names
from speech import ASR, classify, prompts
import review

av.logging.set_level(av.logging.PANIC)
rooms = {}
events = []
clients = set()
pairs = {}
chart = deque(maxlen=120)
stats = {}
rate = None
limit = 36
wait = 0.003
batch = 8
hz = 10
mode = "demo"
fault = ""
auto = 0
ready = False
asr = None
timeout = 6
db_lock = threading.Lock()
vision_beat = now()
db = sqlite3.connect("state/metrics.sqlite", check_same_thread=False)
db.execute(
    "create table if not exists incidents(id text, room int, at real, kind text)"
)


def spawn(fn, *a):
    t = threading.Thread(target=fn, args=a, daemon=True)
    t.start()
    return t


def line(e, msg):
    e["log"].append([round(now() - e["trigger"], 2), msg])


def receipt(e):
    # A reviewer sees the handoff on all signed-in dashboards. No dialer.
    if mode == "demo" and e in events and not e.get("purged") and not e.get("resolved"):
        try:
            inbox.post(e)
        except sqlite3.Error:
            e["deliveryFailed"]=True
            line(e, "Inbox write failed · direct human review required")
            return
        e.pop("deliveryFailed",None)
        e["ack"] = False
    if e.get("voice") in ("Help requested", "No response") and not e.get("dispatch"):
        e["dispatch"] = dict(
            id="DEMO-" + e["id"].upper(),
            reason=e["voice"],
            time=time.strftime("%H:%M:%S"),
            simulated=True,
        )
        line(e, "Reviewer notified · call recommended in demo")
    if not e.get("receipt"):
        e["receipt"] = "SIM-" + e["id"]
        line(e, "Review requested · " + e["receipt"])


def reply(e, text, source):
    if not text or e.get("resolved"):
        return
    if e.get("purged") or e.get("receipt"):
        return
    outcome = classify(text, confirmation=e.get("attempt") == 2)
    if outcome == "Unclear" and e.get("attempt") == 1 and e["voice"] == "Waiting" and "Parakeet" in source:
        e.update(details=text[:200], voice="Confirming")
        line(e, "Details received · requesting confirmation")
        return
    e.update(transcript=text[:200], source=source, voice=outcome, prompt=None)
    line(e, e["voice"] + " · " + source)
    if outcome not in ("Reports okay", "Declined help"):
        receipt(e)
    elif e.get("journaled"):
        finish_check(e)


def finish_check(e):
    try:
        inbox.finish_check(e["id"])
        e.pop("journaled",None)
    except sqlite3.Error:
        e["journalError"]=True


def handle(e):
    room = e["room"]
    if e["kind"] not in ("Rapid descent","Practice check"):
        e["voice"] = "Review only"
        return
    bound = pairs.get(room)

    def finished():
        return e.get("resolved") or e.get("purged") or e.get("source")

    def unavailable():
        if not finished():
            e.update(voice="Audio unavailable", prompt=None)
            line(e, e["voice"])
            receipt(e)

    if not bound or not bound["mic"] or not asr:
        return unavailable()
    e.update(audioMode=bound.get("inputMode", "mic"), listenWindow=timeout)
    for j in range(2):
        if finished():
            return
        e.update(prompt=j, attempt=j + 1, voice="Asking", heard=False)
        line(e, "Asking · " + str(j + 1))
        end = now() + 10
        while not e["heard"] and not finished():
            if now() >= end or pairs.get(room) is not bound:
                return unavailable()
            time.sleep(0.03)
        if finished():
            return
        start = now()
        e.update(voice="Waiting", prompt=None, listened=0, listenStart=start)
        line(e, "Waiting")
        while not finished() and e["voice"] == "Waiting":
            elapsed = now() - start
            if pairs.get(room) is not bound or elapsed > e["listenWindow"] + 4:
                return unavailable()
            if (e["listened"] >= e["listenWindow"] and elapsed >= e["listenWindow"] - 0.025
                    and not e.get("processing")):
                break
            time.sleep(0.03)
    if not finished():
        e.update(voice="No response", prompt=None)
        line(e, e["voice"])
        receipt(e)


def purge(e):
    if e.get("journaled") and not e.get("deliveryFailed"): finish_check(e)
    e.update(purged=True, frames=[], packets=[], transcript=None, details=None)
    if e in events:
        events.remove(e)


def trigger(r, track, kind, at, seq):
    if getattr(r, "load_only", False):
        return
    if kind == "Upright again":
        for e in reversed(events):
            if (e["room"], e["track"], e["segment"]) == (
                r.id,
                track,
                r.segment,
            ) and not e.get("recovery"):
                e["recovery"] = round(at - e["at"], 2)
                line(e, "Upright again · disposition pending")
                if mode != "B":
                    review.request(e, True)
                break
        return
    e = dict(
        id=uuid.uuid4().hex[:10],
        room=r.id,
        track=track,
        kind=kind,
        at=at,
        trigger=now(),
        seq=seq,
        segment=r.segment,
        frames=list(r.ring.copy()),
        packets=list(r.packets.copy()),
        log=[],
        voice="Monitoring",
        models=[],
        prompt=None,
        wall=time.strftime("%H:%M:%S"),
    )
    if getattr(r,"client_camera",False):
        e["clientSession"] = r.key
    if mode=="demo" and kind in ("Rapid descent","Practice check"):
        try:
            inbox.begin_check(e)
            e["journaled"]=True
        except sqlite3.Error:
            e["journalError"]=True
    events.append(e)
    while len(events) > 32:
        purge(events[0])
    for msg in ("Monitoring", kind, "Reviewing"):
        line(e, msg)
    # An optional metrics write must never prevent the check-in.
    try:
        with db_lock:
            db.execute("insert into incidents values(?,?,?,?)", (e["id"], r.id, e["trigger"], kind))
            db.commit()
    except sqlite3.Error:
        print("Incident metrics unavailable", file=sys.stderr, flush=True)
    if mode != "B":
        if kind != "Practice check":
            review.request(e)
        if any(
            other is not e
            and other["room"] == r.id
            and other["voice"] in ("Asking", "Waiting")
            for other in events
        ):
            e["voice"] = "Audio unavailable"
            line(e, "Audio busy · reviewer needed")
            receipt(e)
        else:
            spawn(handle, e)
    else:
        e["voice"] = "B · vision only"


def pct(values, p=95):
    return round(float(np.percentile(values, p)), 2) if len(values) else None


def hzcount(rows, t):
    return sum(1 for f in rows if f[0] > t - 3) / 3


def sample(seq, fps):
    return (seq * fps) // 30 != ((seq - 1) * fps) // 30


# Dedicated replay scenes. Keep benchmark and imported playlists independent.
scenes = {1:[40], 2:[41,42,49,48], 3:[2,4,3,5], 4:[44]}
showcase = all(Path(f"media/{k}.mp4").is_file() for k in (40,41,42,43,44,45))


class Room:
    def __init__(self, i, clips=None, source="Replay", url="", seed=0):
        self.id = i
        self.start = now()
        self.source = source
        self.active = True
        self.publisher_lock = threading.Lock()
        self.retry_at = 0
        self.retry_delay = 1
        self.pub = None
        self.seq = 0
        self.last = 0
        self.segment = 0
        self.stall = 0
        self.motion = Motion()
        self.frames = self.drops = self.crops = self.total = self.missing = (
            self.errors
        ) = 0
        self.q = queue.Queue(3)
        self.ring = deque(maxlen=610)
        self.packets = deque(maxlen=720)
        self.decoded = deque(maxlen=31000)
        self.trace = deque(maxlen=31000)
        self.state = blank()
        self.latest = None
        self.error = ""
        self.decoder = "Connecting"
        self.cut = True
        self.gray = None
        self.key = uuid.uuid4().hex
        self.control = Path("state") / self.key
        if source == "Replay":
            url = "rtsp://127.0.0.1:" + os.getenv("RTSP_PORT","18554") + "/" + self.key
            normal = [2, 3, 4, 5]
            j = (i - 1 + seed) % 4
            self.clips = clips or normal[j:] + normal[:j]
            if mode == "demo" and showcase and not clips and i in scenes:
                self.clips = scenes[i]
                clips = self.clips
            self.pub = subprocess.Popen(
                [
                    sys.executable,
                    "publish.py",
                    url,
                    ",".join(map(str, self.clips)),
                    str(0 if clips else ((i - 1 + seed) * 2) % 6),
                    str(self.control),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if url:
            spawn(self.recv, url)

    def change(self, clips, at):
        if self.pub:
            tmp = self.control.with_suffix(".tmp")
            tmp.write_text(str(at) + " " + " ".join(map(str, clips)))
            tmp.replace(self.control)

    def recover_publisher(self):
        with self.publisher_lock:
            if not self.active or not self.pub or self.pub.poll() is None or now()<self.retry_at:
                return
            self.retry_at=now()+self.retry_delay
            self.retry_delay=min(self.retry_delay*2,30)
            self.control.unlink(missing_ok=True)
            self.pub=subprocess.Popen(self.pub.args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            self.cut=True

    def close(self):
        with self.publisher_lock:
            self.active = False
        if self.pub:
            self.pub.terminate()
            try:
                self.pub.wait(1)
            except subprocess.TimeoutExpired:
                self.pub.kill()
        self.control.unlink(missing_ok=True)

    def push(self, seq, at, ing, dec, im, cut):
        self.cut |= cut
        try:
            self.q.put_nowait((self, seq, at, ing, dec, im, self.cut))
            self.cut = False
        except queue.Full:
            self.drops += 1

    def webcam(self, data):
        t = now()
        self.seq += 1
        self.decoder = "Browser JPEG · CPU"
        im = cv.imdecode(np.frombuffer(data, np.uint8), 1)
        if im is None or max(im.shape) > 1920:
            return
        self.total += 1
        self.decoded.append((t, self.seq, t, now(), len(data)))
        self.push(self.seq, t, t, now(), im, False)

    def recv(self, url):
        hardware = True
        if self.pub:
            time.sleep(0.22)
        while self.active:
            try:
                self.recover_publisher()
                with av.open(
                    url,
                    options={
                        "rtsp_transport": "tcp",
                        "analyzeduration": "1",
                        "probesize": "65536",
                        "max_delay": "0",
                    },
                    timeout=(5, 4),
                    hwaccel=HWAccel("cuda", allow_software_fallback=False)
                    if hardware
                    else None,
                ) as container:
                    st = container.streams.video[0]
                    self.decoder = (
                        "GB300 NVDEC" if st.codec_context.is_hwaccel else "CPU"
                    ) + f" · {st.width}×{st.height} {st.codec_context.name}"
                    info = {}
                    self.cut = True
                    lastsample = 0
                    for pkt in container.demux(st):
                        self.retry_delay=1
                        if not self.active:
                            return
                        if not pkt.size:
                            continue
                        ing = now()
                        payload = bytes(pkt)
                        stamp = read(payload) if self.pub else None
                        if self.pub and not stamp:
                            raise ValueError("clock")
                        self.seq += 1
                        seq, at, cut = stamp or (self.seq, ing, False)
                        if ing < self.stall:
                            self.cut = True
                            continue
                        info[pkt.pts] = (seq, at, ing, cut)
                        self.packets.append((at, pkt.is_keyframe, payload))
                        while len(self.packets) > 1 and self.packets[0][0] < at - 22:
                            self.packets.popleft()
                        for f in pkt.decode():
                            if not self.active:
                                return
                            dec = now()
                            seq, at, ing, cut = info.pop(f.pts, (seq, at, ing, cut))
                            self.seq = seq
                            self.total += 1
                            self.decoded.append((at, seq, ing, dec, len(payload)))
                            self.error = ""
                            self.cut |= cut
                            if mode == "A":
                                self.last = at
                                continue
                            if (
                                sample(seq, hz)
                                if self.pub
                                else at - lastsample >= 1 / hz - 0.002
                            ):
                                lastsample = at
                                im = f.to_ndarray(format="bgr24", width=960, height=540)
                                self.push(seq, at, ing, dec, im, cut)
                        if len(info) > 120:
                            info.clear()
            except Exception as ex:
                self.error = "Reconnect · " + type(ex).__name__
                self.errors += 1
                if not self.pub and self.errors >= 2:
                    hardware = False
                time.sleep(0.5)

    def apply(self, item, result, start, end, size):
        _, seq, at, ing, dec, im, cut = item
        if not self.active:
            return
        gray = cv.resize(cv.cvtColor(im, cv.COLOR_BGR2GRAY), (128, 72)).astype(
            "float32"
        )
        if self.gray is not None and not self.pub:
            (dx, dy), corr = cv.phaseCorrelate(gray, self.gray)
            cut |= bool(
                np.abs(gray - self.gray).mean() > 46
                or (corr > 0.25 and math.hypot(dx, dy) > 5)
            )
        self.gray = gray
        if cut:
            self.segment += 1
        state, persons, changes, rows = self.motion.step(at, *result, cut)
        self.crops += len(result[0])
        self.missing += int(not persons)
        jpeg = cv.imencode(".jpg", im, [1, 78])[1].tobytes()
        f = (at, jpeg, persons, state["features"], self.segment, seq, state["caption"])
        self.ring.append(f)
        while self.ring and self.ring[0][0] < at - 20:
            self.ring.popleft()
        for e in events.copy():
            if (
                e["room"] == self.id
                and e["segment"] == self.segment
                and at - e["at"] < 25
                and not e.get("purged")
            ):
                e["frames"].append(f)
                if self.packets:
                    prior = e["packets"][-1][0] if e["packets"] else 0
                    e["packets"].extend(p for p in self.packets.copy() if p[0] > prior)
        for track, kind in changes:
            trigger(self, track, kind, at, seq)
        done = now()
        self.latest = f
        self.state = state
        self.frames += 1
        self.last = at
        self.trace.append(
            (
                at,
                seq,
                ing,
                dec,
                start,
                end,
                done,
                len(result[0]),
                size,
                int(not persons),
            )
        )

    def summary(self, t):
        rows = list(islice(reversed(self.trace.copy()), hz*5))[::-1]
        last = rows[-1] if rows else None
        ds = list(islice(reversed(self.decoded.copy()),120))[::-1]
        return dict(
            id=self.id,
            clientSession=self.key if getattr(self,"client_camera",False) else None,
            source=self.source,
            decoder=self.decoder,
            error=self.error,
            seq=self.latest[5] if self.latest else 0,
            video=round(t - ds[-1][0], 2) if ds else None,
            frames=self.frames,
            total=self.total,
            crops=self.crops,
            missing=self.missing,
            drops=self.drops,
            errors=self.errors,
            age=round(t - self.last, 2) if self.last else None,
            pts=round(self.last - self.start, 2) if self.last else None,
            floor=self.motion.floor,
            buffer=round(self.ring[-1][0] - self.ring[0][0], 1) if self.ring else 0,
            fps=round(hzcount(rows, t), 1),
            decode=round(hzcount(ds, t), 1),
            p95=pct([(z[6] - z[0]) * 1000 for z in rows]),
            ms=round((last[5] - last[4]) * 1000, 1) if last else None,
            queue=round((last[4] - last[3]) * 1000, 1) if last else None,
            paired=self.id in pairs,
            inputMode=pairs.get(self.id, {}).get("inputMode"),
            stall=self.stall > t,
            **self.state,
        )


def vision_loop():
    global ready, fault, vision_beat
    from vision import Vision

    v = Vision()
    v([np.zeros((540, 960, 3), np.uint8)])
    ready = True
    cursor = 0
    failed_since = None
    while True:
        vision_beat=now()
        jobs = []
        deadline = now() + wait
        while len(jobs) < batch:
            cams = list(rooms.copy().values())
            cams = cams[cursor:] + cams[:cursor]
            for r in cams:
                if any(j[0] is r for j in jobs):
                    continue
                try:
                    jobs.append(r.q.get_nowait())
                except queue.Empty:
                    continue
                if len(jobs) >= batch:
                    break
            if not jobs or now() >= deadline or len(jobs) >= min(batch, len(cams)):
                break
            time.sleep(0.0004)
        if not jobs:
            time.sleep(0.001)
            continue
        cursor = (cursor + len(jobs)) % max(len(cams), 1)
        try:
            start = now()
            results = v([j[5] for j in jobs])
            end = now()
            for j, res in zip(jobs, results):
                j[0].apply(j, res, start, end, len(jobs))
            failed_since=None
            if fault.startswith("Perception ·"): fault=""
        except Exception as err:
            failed_since=failed_since or now()
            if now()-failed_since>20:
                ready=False
                raise
            fault = "Perception · " + type(err).__name__
            for j in jobs:
                j[0].errors += 1


def resize(n, seed=0):
    n = max(0, min(limit, n))
    while len(rooms) > n:
        rooms.popitem()[1].close()
    while len(rooms) < n:
        i = len(rooms) + 1
        rooms[i] = Room(i, seed=seed)


def wave(n=2):
    at = now() + 0.5
    for j, r in enumerate(list(rooms.values())[:n]):
        r.change([8 if j % 2 == 0 else 1, 2, 3, 4, 5, 4, 3], at)


def public_event(e, presenter):
    data = {k: v for k, v in e.items() if k not in ("frames", "packets", "transcript", "details")}
    if presenter:
        data["transcript"] = e.get("transcript")
        data["details"] = e.get("details")
    data["length"] = len(e["frames"])
    data["age"] = round(now() - e["trigger"], 1)
    return data


def validated():
    try:
        return json.loads(Path("state/validated.json").read_text())["count"]
    except Exception:
        return None


def snapshot(presenter):
    t = now()
    rs = [r.summary(t) for r in rooms.copy().values()]
    return dict(
        rooms=rs,
        capacity=capacity.snapshot(),
        inbox=inbox.pending() if presenter else [],
        inboxDown=inbox.unavailable or any(e.get("deliveryFailed") or e.get("journalError") for e in events.copy()),
        events=[public_event(e, presenter) for e in events.copy()[::-1]],
        stats=stats,
        chart=list(chart),
        names=names,
        viewers=len(clients),
        hz=hz,
        mode=mode,
        ready=ready,
        showcase=showcase,
        asr=bool(asr),
        prompts=prompts,
        timeout=timeout,
        fault=fault,
        rate=rate,
        ramp=bool(auto),
        cosmos=Path("state/ckey").exists(),
        depth=[q.qsize() for q in review.queues],
        validated=validated(),
        usage=review.meter.snapshot(),
    )


def monitor():
    global stats, auto, asr, fault
    nv.nvmlInit()
    g = nv.nvmlDeviceGetHandleByUUID(os.environ["FURY_GPU_UUID"])
    last = now()
    energy = 0
    net = psutil.net_io_counters().bytes_recv

    def get(fn, *args):
        try:
            return fn(g, *args)
        except Exception:
            return None

    while True:
        try:
            if not Path("state/review.enabled").is_file(): raise FileNotFoundError
            vr = review.httpx.get(
                "http://127.0.0.1:18787/health", timeout=0.35, trust_env=False
            )
            vl_status = "Ready" if vr.status_code == 200 else "Unavailable"
        except FileNotFoundError:
            vl_status = "Optional · off"
        except Exception:
            vl_status = "Starting / unavailable"
        t = now()
        dt = t - last
        watts = get(nv.nvmlDeviceGetPowerUsage)
        mem = get(nv.nvmlDeviceGetMemoryInfo)
        temp = get(nv.nvmlDeviceGetTemperature, 0)
        if watts:
            energy += watts / 1000 * dt / 3600000
        n = psutil.net_io_counters().bytes_recv
        ram = psutil.virtual_memory()
        rs = list(rooms.copy().values())
        util = get(nv.nvmlDeviceGetUtilizationRates)
        stats = dict(
            temp=temp,
            watts=round(watts / 1000) if watts else None,
            kwh=energy if watts else None,
            vl=vl_status,
            gpu=util.gpu if util else None,
            vram=round(mem.used / 2**30, 1) if mem else None,
            free=round(mem.free / 2**30, 1) if mem else None,
            dec=(get(nv.nvmlDeviceGetDecoderUtilization) or [None])[0],
            enc=(get(nv.nvmlDeviceGetEncoderUtilization) or [None])[0],
            cpu=psutil.cpu_percent(),
            ram=ram.percent,
            available=round(ram.available / 2**30),
            net=round((n - net) * 8 / 1e6 / dt, 1),
            sample=time.strftime("%H:%M:%S"),
            stamp=time.time(),
        )
        net = n
        last = t
        lag = max([t - (r.last or r.start) for r in rs] + [0])
        chart.append([len(rs), round(lag * 1000)])
        if auto and t >= auto:
            if (
                lag > 1
                or len(rs) >= limit
                or not temp
                or temp >= 78
                or not mem
                or mem.free < 24 * 2**30
                or ram.available < 32 * 2**30
            ):
                auto = 0
                fault = "Ramp held · resource or age gate"
            else:
                resize(len(rs) + 1)
                auto = t + 8
        for e in events.copy():
            if e.get("journaled") and e.get("resolved"): finish_check(e)
            if e.get("deliveryFailed") and not e.get("resolved"):
                receipt(e)
                if e.get("receipt"): e.pop("deliveryFailed",None)
            if t - e["trigger"] > 900:
                purge(e)
        time.sleep(1)


def load_asr():
    global asr
    asr = ASR()


def boot():
    inbox.recover()
    for fn in (vision_loop, monitor, load_asr):
        spawn(fn)
    for i in (0, 0, 1):
        spawn(review.worker, i)
    resize(4 if showcase else 1)
