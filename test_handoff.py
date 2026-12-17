import core as c
from handoff import Inbox
from speech import classify


def test_turns_and_privacy():
    e = dict(trigger=c.now(), attempt=1, voice="Waiting", id="fixture", log=[], frames=[])
    c.reply(e, "I tripped and fell", "Fixture · Parakeet")
    assert e["voice"] == "Confirming" and not e.get("receipt")
    e.update(voice="Waiting",attempt=2)
    c.reply(e, "Yes, please.", "Fixture · Parakeet")
    assert e["voice"] == "Help requested" and e["dispatch"]["simulated"]
    assert "details" not in c.public_event(e,False)
    assert "transcript" not in c.public_event(e,False)
    assert c.public_event(e,True)["details"] == "I tripped and fell"


def test_direct_request_and_confirmation():
    for x in ["I need help", "Call an ambulance", "I can't get up", "Please help me"]:
        assert classify(x) == "Help requested"
    for x in ["yes", "no", "I'm not sure", "Do you need help? Please say yes or no."]:
        assert classify(x) == "Unclear"
    assert classify("No thanks",True) == "Declined help"
    assert classify("Yes",True) == "Help requested"
    assert classify("I don't need help",True) == "Unclear"


def test_persistent_inbox(tmp_path):
    path=tmp_path / "alerts.sqlite"
    box=Inbox(path)
    e=dict(room=2,id="a",voice="No response",transcript="private")
    box.post(e)
    box.post(e)
    assert not box.action("a","drill")
    assert not box.action("a","resolve")
    assert box.action("a","ack")
    box.db.close()
    box=Inbox(path)
    assert len(box.pending())==1 and "private" not in str(box.pending())
    assert box.action("a","drill")
    assert not box.action("a","drill")
    assert box.action("a","resolve") and not box.pending()
    box.post(dict(e,id="b",voice="Audio unavailable"))
    assert box.action("b","ack") and not box.action("b","drill")
