"""Quick test behaviour and replay-safe regression checks."""
from types import SimpleNamespace
import capacity


def test_quick_history_survives_reruns():
    last = dict(seconds=60, phase="Complete", best=9, failed=10, started="today",
                file="long.json", stages=[dict(n=4)], samples=[dict(cpu=4)])
    summary = capacity.last_long_run(last)
    assert summary["best"] == 9 and summary["failed"] == 10
    assert "stages" not in summary and "samples" not in summary
    for seconds, phase in [(3, "Complete"), (10, "Stopped by presenter")]:
        assert capacity.last_long_run(dict(last, seconds=seconds, phase=phase, lastLong=summary)) == summary


def test_camera_excludes_stress(monkeypatch):
    monkeypatch.setattr(capacity, "report", {"active": False})
    c = SimpleNamespace(ready=True, mode="demo", auto=0, pairs={5: {}},
                        rooms={1: SimpleNamespace(pub=True)})
    assert not capacity.start(c, 3)
    c.pairs.clear()
    c.rooms[5] = SimpleNamespace(pub=None)
    assert not capacity.start(c, 3)


def test_sample_frequency_and_cap(monkeypatch):
    monkeypatch.setattr(capacity, "report", {"samples": []})
    c = SimpleNamespace(rooms={1: None}, stats={"gpu": 12})
    for t in range(125):
        c.stats["stamp"] = t
        capacity.record(c)
        capacity.record(c)
    data = capacity.report["samples"]
    assert [sample["stamp"] for sample in data] == list(range(5, 125))
    assert data[-1]["gpu"] == 12 and data[-1]["feeds"] == 1


def test_practice_never_requests_model_and_uses_voice(monkeypatch,tmp_path):
    import core
    from handoff import Inbox
    monkeypatch.setattr(core,"inbox", Inbox(tmp_path/"checks.sqlite"))
    seen = []
    r = SimpleNamespace(client_camera=True, id=5, key="camera-id", ring=[], packets=[], segment=42)
    monkeypatch.setattr(core, "events", [])
    monkeypatch.setattr(core, "mode", "demo")
    monkeypatch.setattr(core, "db", SimpleNamespace(execute=lambda *args: None, commit=lambda: None))
    monkeypatch.setattr(core, "spawn", lambda fn,e: seen.append((fn,e)))
    monkeypatch.setattr(core.review, "request", lambda *args: seen.append("model"))
    core.trigger(r, 0, "Practice check", core.now(), 12)
    assert seen == [(core.handle, core.events[0])]
    assert core.events[0]["clientSession"] == "camera-id"
