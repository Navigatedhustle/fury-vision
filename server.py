import capacity
import time, asyncio, os, secrets, json, uuid, subprocess, signal, hashlib, contextlib, math
from pathlib import Path
from fastapi import FastAPI, WebSocket, Request, Response, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import core as c, review
from publish import now
from speech import prompts
from concurrent.futures import ThreadPoolExecutor

pool = ThreadPoolExecutor(2)
port = int(os.getenv("PORT", "8787"))
hosts = [f"{h}:{port}" for h in ("localhost", "127.0.0.1")]


def key(name):
    p = Path("state") / name
    if not p.exists():
        with p.open("x") as f:
            os.fchmod(f.fileno(),0o600)
            f.write(secrets.token_urlsafe(32))
    value=p.read_text().strip()
    if len(value)<40 or p.stat().st_mode & 0o077:
        raise RuntimeError("Invalid or insecure role file: "+name)
    return value


roles = {
    key("presenter"): "presenter",
    key("audience"): "audience",
    key("worker"): "worker",
}
if len(roles)!=3: raise RuntimeError("Role keys must be distinct")
sources = (
    json.loads(Path("state/sources.json").read_text())
    if Path("state/sources.json").exists()
    else {}
)


@contextlib.asynccontextmanager
async def lifespan(app):
    c.boot()
    task=asyncio.create_task(watchdog()) if os.getenv("FURY_SUPERVISED") else None
    try:
        yield
    finally:
        if task: task.cancel()
        capacity.stop.set()
        c.resize(0)


async def watchdog():
    # Notify systemd only while the event loop and the core workers are responsive.
    import socket
    addr=os.getenv("NOTIFY_SOCKET")
    if not addr: return
    if addr.startswith("@"): addr="\0"+addr[1:]
    started=now()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        while True:
            if now()-started<60 or (c.ready and c.asr and now()-c.vision_beat<20 and
                                     time.time()-c.stats.get("stamp",0)<15):
                sock.sendto(b"WATCHDOG=1",addr)
            await asyncio.sleep(4)


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def guard(req: Request, next):
    host = req.headers.get("host")
    origin = req.headers.get("origin")
    if (
        host not in hosts
        or (origin and origin != "http://" + host)
        or (req.method != "GET" and not origin)
    ):
        return Response(status_code=403)
    role = roles.get(req.headers.get("authorization", "").removeprefix("Bearer "))
    if req.url.path.startswith("/api/"):
        if not role:
            return Response(status_code=401)
        if (req.method != "GET" and role == "audience") or (
            req.url.path.startswith("/api/bench") and role != "worker"
        ):
            return Response(status_code=403)
    req.state.role = role
    resp = await next(req)
    resp.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options":"nosniff",
            "Permissions-Policy":"camera=(self), microphone=(self), geolocation=()",
            "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws://localhost:"
            + str(port)
            + " ws://127.0.0.1:"
            + str(port)
            + "; img-src 'self' blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'",
        }
    )
    return resp


def event(id):
    for e in c.events.copy():
        if e["id"] == id:
            return e
    raise HTTPException(404)


def room(i):
    if i not in c.rooms:
        raise HTTPException(404)
    return c.rooms[i]


@app.get("/api/state")
def state(req: Request):
    return dict(
        c.snapshot(req.state.role != "audience"),
        role=req.state.role,
        sources=list(sources),
    )


@app.get("/api/frame/{i}")
def image(i: int, idx: int = -1, id: str = "", thumb: bool = False, preview: bool = False):
    a = event(id)["frames"] if id else room(i).ring
    if not a or idx >= len(a) or idx < -1:
        raise HTTPException(404)
    f = a[idx]
    data = f[1]
    if thumb or preview:
        small = c.cv.imdecode(
            c.np.frombuffer(data, c.np.uint8), c.cv.IMREAD_REDUCED_COLOR_2 if preview else c.cv.IMREAD_REDUCED_COLOR_4
        )
        data = c.cv.imencode(".jpg", small, [1, 65])[1].tobytes()
    return Response(
        data,
        media_type="image/jpeg",
        headers={
            "X-Pose": json.dumps(
                [dict(id=p["id"], kp=p["kp"][5:], box=p["box"]) for p in f[2]]
            )
            if not (thumb or preview)
            else "[]",
            "X-Frame": str(f[5]),
            "X-At": str(f[0]),
            "X-Lag": str(round((now() - f[0]) * 1000)),
        },
    )


@app.get("/api/clip/{id}")
def clip(id: str):
    e = event(id)
    return [
        dict(t=round(f[0] - e["at"], 3), features=f[3], caption=f[6], seq=f[5])
        for f in e["frames"]
    ]


@app.get("/api/audio/{j}")
def audio(j: int):
    if j not in (0, 1, 2, 3, 4, 6, 7, 8):
        raise HTTPException(404)
    path=Path(f"state/care-{j}.wav")
    if not path.is_file(): raise HTTPException(404, "Voice clip unavailable")
    return FileResponse(path,media_type="audio/wav")


@app.get("/api/report")
async def pdf_report():
    p = Path("Fury-Vision-Fall-Review.pdf")
    if not p.is_file():
        raise HTTPException(404)
    return FileResponse(p, filename=p.name, media_type="application/pdf")


@app.get("/api/export")
def export():
    return dict(
        disclaimer="Research prototype | Simulated notifications | No emergency service",
        usage=review.meter.snapshot(),
        events=[
            {
                k: e.get(k)
                for k in (
                    "id",
                    "room",
                    "track",
                    "kind",
                    "wall",
                    "seq",
                    "log",
                    "models",
                    "dispatch",
                    "voice",
                    "audioMode",
                )
            }
            for e in c.events.copy()
        ],
    )


@app.post("/api/ask")
def ask(body: dict):
    question = str(body.get("question", ""))[:320]
    if not any(
        k in question.lower()
        for k in ("room", "descent", "recover", "upright", "got back", "event")
    ):
        return dict(
            answer="Unsupported question. Ask about recorded descents and observed recovery.",
            records=[],
        )
    rows = [
        dict(
            id=e["id"],
            room=e["room"],
            track=e["track"],
            time=e["wall"],
            movement=e["kind"],
            upright=e.get("recovery"),
        )
        for e in c.events.copy()
    ]
    rapid = [r for r in rows if r["movement"] == "Rapid descent"]
    answer = f"{len(rapid)} rapid descents in {len(set(r['room'] for r in rapid))} rooms. {sum(r['upright'] is not None for r in rapid)} observed upright again."
    if rows and review.queues[0].empty():
        try:
            answer += (
                " · Nemotron: "
                + review.call(
                    0,
                    "Answer briefly from these anonymous movement records only. No medical claims, identities, instructions or diagnosis. Cite room and time. Null means unknown. "
                    + json.dumps(rows)
                    + " Operator question: "
                    + question,
                )[:650]
            )
        except Exception:
            answer += " · Model unavailable"
    return dict(records=rows, answer=answer)


@app.post("/api/control")
def control(body: dict):
    with capacity.lock:
        try:
            return locked_control(body)
        except (ValueError,TypeError,KeyError,OverflowError):
            raise HTTPException(400,"Invalid control")
        except c.sqlite3.Error:
            raise HTTPException(503,"Inbox storage unavailable")


def locked_control(body: dict):
    if c.mode != "demo":
        raise HTTPException(409)
    op = body.get("op")
    if op == "capacity":
        if not capacity.start(c,body.get("value")):
            raise HTTPException(409,"Use idle replay feeds and disconnect paired audio before testing.")
        return {"ok":True}
    if op == "cancel_capacity":
        capacity.stop.set()
        return {"ok":True}
    if any(getattr(r, "client_camera", False) for r in c.rooms.copy().values()) and op in (
        "add","remove","double","stop","reset","browser","rtsp","ramp","pair","wave","restore"
    ):
        raise HTTPException(409, "Stop live monitoring before changing the room layout.")
    if capacity.report["active"] and op not in ("ack","drill","resolve","purge"):
        raise HTTPException(409,"Stop the capacity test first.")
    n = len(c.rooms)
    i = int(body.get("i", 1))
    v = body.get("value", 0)
    if op in ("add", "double", "remove", "stop", "reset"):
        c.auto = 0
        if op == "reset":
            c.resize(0)
            for e in c.events.copy():
                c.purge(e)
            c.fault = ""
            c.rate = None
        c.resize(
            {
                "add": n + int(v),
                "double": 2 * n,
                "remove": max(1, n - 1),
                "stop": 1,
                "reset": 1,
            }[op]
        )
    elif op == "restore" and c.validated():
        c.resize(c.validated())
    elif op == "pair":
        c.resize(max(n, 2))
        c.wave()
    elif op == "wave":
        c.wave(n)
    elif op == "ramp":
        c.auto = now()
    elif op == "hold":
        c.auto = 0
    elif op == "stall" and room(i).pub:
        room(i).stall = now() + 5
        c.fault = f"Deliberate input stall · Room {i:02}"
    elif op == "floor" and 0.35 <= float(v) <= 0.98:
        room(i).motion.floor = float(v)
        room(i).cut = True
    elif op == "rate":
        if not 0 <= float(v) <= 100:
            raise HTTPException(400)
        c.rate = float(v)
    elif op == "timeout" and 2 <= int(v) <= 30:
        c.timeout = int(v)
    elif op == "play" and str(v).isdigit() and Path(f"media/{v}.mp4").exists():
        if not room(i).pub:
            raise HTTPException(409)
        room(i).change([int(v), "once", *room(i).clips], now())
    elif op in ("browser", "rtsp") and n < c.limit:
        if op == "rtsp" and v not in sources:
            raise HTTPException(400)
        c.rooms[n + 1] = c.Room(
            n + 1,
            source="Browser" if op == "browser" else "RTSP",
            url=sources[v] if op == "rtsp" else "",
        )
    elif op in ("ack", "drill", "resolve") and any(row["id"] == body.get("id") for row in c.inbox.pending()):
        key = body["id"]
        if not c.inbox.action(key, op):
            raise HTTPException(409)
        current = next((e for e in c.events.copy() if e["id"] == key),None)
        if current:
            current[{"ack":"ack","resolve":"resolved","drill":"drill"}[op]] = True
            c.line(current, {"ack":"Reviewer acknowledged", "resolve":"Resolved by reviewer",
                "drill":"Reviewer simulated call · no external contact"}[op])
    elif op in ("ack", "resolve", "purge", "reply"):
        e = event(body["id"])
        if op == "purge":
            c.purge(e)
        elif op == "reply":
            c.reply(e, str(v)[:160], "Keyboard · simulated")
        else:
            e[op if op == "ack" else "resolved"] = True
            c.line(
                e, "Reviewer acknowledged" if op == "ack" else "Resolved by reviewer"
            )
    else:
        raise HTTPException(400)
    return {"ok": True}


@app.post("/api/import")
async def upload(req: Request, start: float, end: float, label: str, consent: bool):
    if capacity.report["active"]: raise HTTPException(409)
    if (
        not consent
        or not 0 <= start < end <= 600
        or end - start > 120
        or int(req.headers.get("content-length", 10**10)) > 250000000
    ):
        raise HTTPException(400)
    data = bytearray()
    async for chunk in req.stream():
        if len(data)+len(chunk)>250000000: raise HTTPException(413)
        data.extend(chunk)
    if data[4:8] != b"ftyp":
        raise HTTPException(415)
    i = secrets.randbelow(10**8) + 100
    path = Path(f"media/{i}.mp4")

    def convert():
        fd = os.memfd_create("import")
        os.write(fd, data)
        os.lseek(fd, 0, 0)
        try:
            subprocess.run(
                [
                    "bin/ffmpeg",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file",
                    "-f",
                    "mov",
                    "-enable_drefs",
                    "0",
                    "-i",
                    "/proc/self/fd/" + str(fd),
                    "-ss",
                    str(start),
                    "-t",
                    str(end - start),
                    "-an",
                    "-vf",
                    "fps=30,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "4",
                    "-preset",
                    "veryfast",
                    "-pix_fmt",
                    "yuv420p",
                    "-g",
                    "60",
                    "-bf",
                    "0",
                    str(path),
                ],
                pass_fds=(fd,),
                capture_output=True,
                timeout=180,
                check=True,
            )
        finally:
            os.close(fd)
        with c.av.open(path) as x:
            next(x.decode(video=0))

    try:
        await asyncio.to_thread(convert)
    except Exception:
        path.unlink(missing_ok=True)
        raise HTTPException(422)
    path.with_suffix(".json").write_text(
        json.dumps(
            dict(
                label=label[:50],
                sha256=hashlib.sha256(data).hexdigest(),
                start=start,
                end=end,
            )
        )
    )
    return dict(value=i)


@app.websocket("/ws")
async def ws(w: WebSocket):
    host = w.headers.get("host")
    if host not in hosts or w.headers.get("origin") != "http://" + host:
        return await w.close()
    await w.accept()
    paired = None
    camera = None
    try:
        msg = await asyncio.wait_for(w.receive_json(), 4)
        role = roles.get(msg.get("token"))
        if not role:
            return await w.close()
        if "pair" not in msg:
            if len(c.clients)>=32: return await w.close(code=1013)
            c.clients.add(w)
            while True:
                await asyncio.wait_for(w.send_json(
                    dict(
                        c.snapshot(role != "audience"), role=role, sources=list(sources)
                    )
                ),timeout=6)
                await asyncio.sleep(0.25)
        if msg.get("liveCamera") is True:
            with capacity.lock:
                if (role != "presenter" or c.mode!="demo" or capacity.report["active"] or c.auto
                    or not msg.get("mic") or not c.asr or not c.ready or msg.get("care") is not None
                    or c.pairs or len(c.rooms)>=c.limit or any(getattr(r,"client_camera",False) for r in c.rooms.values())):
                    raise ValueError("Camera unavailable")
                i = len(c.rooms)+1
                camera = c.Room(i,source="Browser")
                camera.client_camera = True
                camera.segment = int(camera.key[:12],16)
                c.rooms[i] = camera
        else:
            i = int(msg["pair"])
        if capacity.report["active"] or role != "presenter" or i not in c.rooms or i in c.pairs:
            return await w.close()
        r = c.rooms[i]
        care = msg.get("care")
        if care is not None and (
            care not in ("silent", "help", "okay", "mic")
            or not r.pub
            or c.mode != "demo"
            or not c.asr
            or not msg.get("mic")
            or any(
                e["room"] == i and e["voice"] in ("Asking", "Waiting") for e in c.events
            )
        ):
            return await w.close(code=1008)
        paired = i
        pair = c.pairs[i] = dict(
            mic=bool(msg.get("mic")), level=0, inputMode=care or "mic"
        )
        if camera:
            await w.send_json(dict(armed=i, session=r.key))
        if care:
            # Replace the playlist once. Normal detection still decides whether to ask.
            fall = 45 if c.showcase and msg.get("scene", "senior") == "senior" else 8
            r.change([fall, "once", *r.clips], now() + 0.4)
            await w.send_json(dict(armed=i))

        buf = bytearray()
        active = ""
        silent = 0
        while c.rooms.get(i) is r:
            m = await asyncio.wait_for(w.receive(),12) if camera else await w.receive()
            if m["type"] == "websocket.disconnect":
                break
            if m.get("text"):
                obj = json.loads(m["text"])
                if camera and obj.get("op")=="practice":
                    if r.last and now()-r.last<1 and not any(
                        e.get("clientSession")==r.key and (e["voice"] in ("Monitoring","Asking","Waiting","Confirming") or now()-e["trigger"]<3)
                        for e in c.events.copy()
                    ):
                        c.trigger(r, 0, "Practice check", r.last, r.seq)
                    continue
                e = event(obj["id"])
                if (
                    e["room"] == i
                    and e.get("clientSession") == (camera.key if camera else None)
                    and e["voice"] == "Asking"
                    and e["prompt"] == obj.get("prompt")
                ):
                    e["heard"] = True
                continue
            data = m["bytes"]
            if data[:1] == b"V" and r.source == "Browser" and len(data) < 400000:
                await asyncio.to_thread(r.webcam, data[1:])
                continue
            if (
                data[:1] != b"A"
                or len(data) < 3
                or len(data) > 32769
                or len(data) % 2 != 1
            ):
                continue
            e = next(
                (
                    a
                    for a in reversed(c.events.copy())
                    if a["room"] == i
                    and a.get("clientSession") == (camera.key if camera else None)
                    and not a.get("resolved")
                    and a["voice"] == "Waiting"
                ),
                None,
            )
            if not e:
                buf.clear()
                continue
            if active != (e["id"], e.get("attempt")):
                active = (e["id"], e.get("attempt"))
                buf.clear()
                silent = 0
            raw = data[1:]
            e["listened"] = e.get("listened", 0) + len(raw) / 32000
            loud = abs(c.np.frombuffer(raw, "<i2").astype("f")).max() > 900
            if loud or buf:
                buf.extend(raw)
            silent = 0 if loud else silent + len(raw)
            e["processing"] = bool(buf)
            if len(buf) > 192000 or (buf and silent > 14400):
                audio = bytes(buf)
                buf.clear()
                silent = 0
                text = await asyncio.get_running_loop().run_in_executor(
                    pool, c.asr.run, audio
                )
                if text:
                    if not e.get("purged") and e["voice"] == "Waiting" and active == (e["id"], e["attempt"]):
                        c.reply(
                            e,
                            text,
                            "Synthetic sample · Parakeet"
                            if care in ("help", "okay", "silent")
                            else "Paired microphone · Parakeet",
                        )
                e["processing"] = False
    except Exception:
        with contextlib.suppress(Exception): await w.close(code=1011)
    finally:
        c.clients.discard(w)
        if paired and c.pairs.get(paired) is pair:
            c.pairs.pop(paired, None)
        if camera:
            with capacity.lock:
                if c.rooms.get(camera.id) is camera:
                    c.rooms.pop(camera.id)
                camera.close()


@app.get("/")
def root():
    return FileResponse("public/index.html")


app.mount("/ui", StaticFiles(directory="public"))


@app.post("/api/bench")
def worker(body: dict):
    with capacity.lock:
        if capacity.report["active"]: raise HTTPException(409)
        return bench_control(body)

def bench_control(body: dict):
    op = body["op"]
    if op == "start":
        if any(r.source != "Replay" for r in c.rooms.values()) or c.pairs:
            raise HTTPException(409)
        c.auto = 0
        c.resize(0)
        for e in c.events.copy():
            c.purge(e)
        c.mode = body["mode"]
        c.hz = body["hz"]
        c.wait = body["wait"] / 1000
        c.batch = body["batch"]
        c.fault = ""
        c.resize(body["n"], body["seed"])
    elif op == "end":
        c.resize(0)
        c.mode = "demo"
        c.hz = 10
        c.wait = 0.003
        c.batch = 8
        for e in c.events.copy():
            c.purge(e)
        c.resize(1)
    elif op == "case" and c.mode == "C":
        target = float(body["at"])
        clip = int(body["clip"])
        if clip not in (1, 8) or target < now():
            raise HTTPException(400)
        room(body["i"]).change([clip] + [2, 3, 4, 5] * 9, target)
        return dict(target=target)
    elif op == "wave":
        c.wave(body["n"])
    elif op == "break":
        room(1).stall = now() + 5
    elif op == "traces":
        return {
            r.id: dict(
                decoded=list(r.decoded.copy()),
                trace=list(r.trace.copy()),
                drops=r.drops,
                errors=r.errors,
                decoder=r.decoder,
            )
            for r in c.rooms.copy().values()
        }
    return dict(time=now(), pids=[r.pub.pid for r in c.rooms.copy().values() if r.pub])
