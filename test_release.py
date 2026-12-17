from pathlib import Path
import sqlite3
import subprocess
import core
from handoff import Inbox

def test_fixture_integrity():
    subprocess.run(["sha256sum","--quiet","-c","replay.sha256"],check=True)
    assert all(Path(f"media/{i}.mp4").exists() for i in [*range(9),*range(40,50)])

def test_read_error_retains_last_inbox(tmp_path):
    box=Inbox(tmp_path/"demo.sqlite")
    box.post(dict(id="1", room=1, voice="Help requested"))
    assert not box.unavailable and len(box.pending())==1
    box.db.close()
    assert len(box.pending())==1 and box.unavailable

def test_failed_write_is_not_reported_as_sent(tmp_path,monkeypatch):
    box=Inbox(tmp_path/"handoff.sqlite")
    row=dict(id="fixture",trigger=core.now(),room=1,voice="No response",log=[])
    monkeypatch.setattr(core, "events", [row])
    monkeypatch.setattr(core, "inbox", box)
    monkeypatch.setattr(core, "mode", "demo")
    box.db.execute("pragma query_only=ON")
    core.receipt(row)
    assert row["deliveryFailed"] and not row.get("receipt") and not row.get("dispatch")
    box.db.execute("pragma query_only=OFF")
    core.receipt(row)
    assert row["dispatch"]["simulated"] and len(box.pending())==1

def test_reject_bad_controls():
    from client import client,headers
    for body in [{"op":"timeout","value":None},{"op":"unknown"},{"op":"play","i":"bad"}]:
        assert client.post("/api/control",json=body,headers=headers("presenter")).status_code==400

def test_interruption_recovered_once_in_human_queue(tmp_path):
    path=tmp_path/"checks.sqlite"
    box=Inbox(path)
    for k in ("aborted","normal","help"):
        box.begin_check(dict(id=k,room=3))
    box.post(dict(id="help",room=3,voice="Help requested"))
    box.finish_check("normal")
    box.db.close()
    box=Inbox(path)
    box.recover()
    box.recover()
    assert [(r["id"],r["reason"]) for r in box.pending()]==[
        ("help","Help requested"),("aborted","Voice check interrupted")]
    assert box.action("aborted","ack")
    assert not box.action("aborted","drill")
