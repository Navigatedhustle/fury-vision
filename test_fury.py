from motion import Motion
from speech import classify
import core as c, review
from publish import stamp, read
from bench import gate, full_gate
import pytest, json, time, queue, copy
from pathlib import Path
from client import *


def test_stamp_and_sampling():
    for i in (1, 30, 10000000):
        t = i / 30 + 4567.89
        seq, s, cut = read(stamp(i, t, True))
        assert seq == i and abs(t - s) < 1e-8 and cut
    for hz in [4, 10, 30]:
        assert sum(c.sample(i, hz) for i in range(1800)) == 60 * hz


def test_spoken_negation():
    for x in ["I'm not okay", "I need help", "help me", "not ok"]:
        assert classify(x) == "Help requested"
    for x in [
        "Please say I am okay or I need help",
        "I do not need help",
        "I might be okay",
        "",
    ]:
        assert classify(x) == "Unclear"
    assert classify("I'm okay") == "Reports okay"


def test_no_mic():
    e = dict(room=8, kind="Rapid descent", log=[], trigger=c.now(), id="test")
    c.handle(e)
    assert e["voice"] == "Audio unavailable" and e["receipt"]


def test_silence(monkeypatch):
    monkeypatch.setattr(c, "asr", object())
    monkeypatch.setattr(c, "timeout", 0.15)
    e = dict(room=8, kind="Rapid descent", log=[], trigger=c.now(), id="test")
    c.pairs[8] = {"mic": True}
    t = c.spawn(c.handle, e)
    for i in range(30):
        time.sleep(0.03)
        e.update(heard=True, listened=e.get("listened", 0) + 0.03)
        if not t.is_alive():
            break
    del c.pairs[8]
    assert e["voice"] == "No response" and e["receipt"]


def test_public_motion():
    for i, expected in [
        (1, ["Ambiguous lowering"]),
        (6, ["Rapid descent"]),
        (3, []),
        (7, []),
    ]:
        m = Motion()
        events = []
        data = json.loads(Path(f"state/public{i}.json").read_text())
        for n, (p, o) in enumerate(data):
            if i == 6:
                second = copy.deepcopy(data[0][0][0])
                second["box"][0] += 0.55
                second["box"][2] += 0.55
                for k in second["kp"]:
                    k[0] += 0.55
                p.append(second)
            events.extend(k for tid, k in m.step(n / 10, p, o)[2])
        assert events == expected
        assert not m.step(300, *data[-1], cut=True)[2]


def test_repeat():
    m = Motion()
    data = json.loads(Path("state/public6.json").read_text())
    out = []
    for j, (p, o) in enumerate(data * 2):
        out.extend(m.step(j / 10, p, o, j % len(data) == 0)[2])
    assert len(out) == 2 and out[0][0] != out[1][0]


def test_ring_and_pinning(monkeypatch):
    import numpy as np

    monkeypatch.setattr(c, "mode", "B")
    r = c.Room(1, source="Browser")
    im = np.zeros((60, 100, 3), "uint8")
    for j in range(450):
        t = j / 10
        r.apply((r, j, t, t, t, im, False), ([], []), t, t, 1)
        if j == 230:
            c.trigger(r, 1, "Rapid descent", t, j)
    assert (
        r.ring[0][0] > 23 and len(r.ring) == 201 and c.events[-1]["frames"][0][0] <= 3.1
    )
    c.purge(c.events[-1])
    assert not c.events


def test_schema():
    raw = dict(
        track=1,
        start=0.0,
        end=2.0,
        descent="rapid",
        support="unknown",
        posture="lying",
        recovery="unknown",
        visibility="clear",
        timestamps=[1.0],
        uncertainty="partial",
        brief="Observed descent.",
    )
    assert review.validate(json.dumps(raw), 1, 2)["track"] == 1
    for a in [(2, 2, False), (1, 1, False), (1, 2, True)]:
        with pytest.raises(ValueError):
            review.validate(json.dumps(raw), *a)
    with pytest.raises(ValueError):
        review.validate("{}", 1, 2)


def test_gate():
    profile = dict(mode="B", hz=10)
    r = dict(
        trace=[(i / 10, i, 0, 0, 0, 0, i / 10 + 0.04, 1, 1, 0) for i in range(600)],
        decoded=[(i / 30, i, 0, 0, 16000) for i in range(1800)],
        errors=0,
        drops=0,
        decoder="1920×1080 h264",
    )
    assert not gate(r, 0, profile)["issues"]
    del r["trace"][300:313]
    assert "gap >1s" in gate(r, 0, profile)["issues"]
    r["drops"] = 1
    assert "error or queue loss" in gate(r, 0, profile)["issues"]
    assert not full_gate([], 0)
    good = dict(both=True, contact_delay=1, voice=True, qa=True, seconds=6)
    assert full_gate([good], 1)
    assert not full_gate([{**good, "seconds": 11}], 1)
    assert not full_gate([good], 2)


def test_auth():
    assert httpx.get(origin + "/api/state", trust_env=False).status_code == 401
    for h in [headers("audience"), {**headers(), "Origin": "http://attacker.invalid"}]:
        assert (
            httpx.post(
                origin + "/api/control", headers=h, json={"op": "pair"}, trust_env=False
            ).status_code
            == 403
        )


def test_redaction():
    r = c.Room(3, source="RTSP")
    r.error = "Reconnect · TimeoutError"
    assert "rtsp://" not in json.dumps(r.summary(c.now())).lower()


def test_bounded_queue():
    r = c.Room(1, source="Browser")
    for j in range(7):
        r.push(j, 0, 0, 0, None, False)
    assert r.drops == 4 and r.q.qsize() == 3


def test_evaluator_and_denied_coverage():
    from validation import evaluate, schedule

    plan = schedule(1, 22)
    assert [x["clip"] for x in plan] == [8, 1, 8]
    labels = {"8": dict(contact=6, onset=5), "1": dict(contact=6, onset=5)}
    ev = []
    for i, x in enumerate(plan):
        x["start"] = x["at"]
        t = x["start"] + 6
        ev.append(
            dict(
                id=i,
                room=1,
                at=t,
                trigger=t,
                models=[
                    dict(done=t + 4, status="Returned"),
                    dict(done=t + 6, status="Returned"),
                ],
                kind="Rapid descent" if i != 1 else "Ambiguous lowering",
                voice={
                    "help": "Help requested",
                    "silence": "No response",
                    "okay": "Reports okay",
                }[x["audio"]],
                receipt=False if i == 1 else True,
            )
        )
    assert not evaluate(plan, labels, ev)[0]
    assert "miss" in evaluate(plan, labels, ev[:2])[0]
    assert "duplicate" in evaluate(plan, labels, ev + [ev[0]])[0]
    ev[0]["voice"] = "Audio unavailable"
    assert "voice workload" in evaluate(plan, labels, ev)[0]
    ev[2]["models"][0]["done"] += 15
    assert (
        "dual review deadline or incomplete workload" in evaluate(plan, labels, ev)[0]
    )


def test_real_fault_records():
    data = json.loads(Path("fixtures/faults.json").read_text())
    assert data["gap"] > 5 and "stale room" in data["issues"]
    assert any(m["elapsed"]>50 and "Rejected" in m["status"] for m in data["reviews"])


def test_offline_guard():
    import subprocess, os

    code = """import socket,errno
s=socket.socket();s.settimeout(0.5)
assert s.connect_ex(('192.0.2.1',1))==errno.ENETUNREACH
"""
    subprocess.run(
        [".venv/bin/python", "-c", code],
        env={**os.environ, "LD_PRELOAD": str(Path("bin/local.so").resolve())},
        check=True,
    )


def test_care_meter():
    from usage import Meter

    m = Meter()
    m.record(None, "queries", 3)
    assert m.snapshot()["unknown"] == 1 and not m.snapshot()["requests"]
    for i in range(20):
        m.record(dict(prompt_tokens=130, completion_tokens=4), "reviews", 1)
    s = m.snapshot()
    assert s["total"] == 2680 and s["reviews"] == 20 and len(s["recent"]) == 16


def test_only_simulate_requests_and_timeouts():
    for v in ("Audio unavailable", "Unclear", "No response", "Help requested"):
        e = dict(id="test", trigger=c.now(), log=[], voice=v)
        c.receipt(e)
        c.receipt(e)
        assert bool(e.get("dispatch")) == (v in ("No response", "Help requested"))
        if "dispatch" in e:
            assert e["dispatch"]["simulated"]
            assert len(e["log"]) == 2
    assert classify("Do you need help?") == "Unclear"
    assert classify("Are you okay? Did you fall? Do you need help?") == "Unclear"
