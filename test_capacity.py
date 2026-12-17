from types import SimpleNamespace
from pathlib import Path
import wave
import capacity
from client import client,headers

def test_audio_on_deployed_server():
    import io
    for idx in (0,1,2,3,4,6,7,8):
        r=client.get(f"/api/audio/{idx}",headers=headers("presenter"))
        assert r.status_code==200
        with wave.open(io.BytesIO(r.content),"rb") as w:
            assert w.getnchannels()==1 and w.getnframes()>5000

def test_measurement():
    room=SimpleNamespace(id=1,decoder='1920×1080 h264',drops=0,errors=0,error='',
        decoded=[(i/30,i) for i in range(300)],
        trace=[(i/10,i,0,0,0,0,i/10+.04) for i in range(100)])
    score=lambda:capacity.assess(room,0,10,(0,0))
    assert score()['issues']==[] and score()['p95']==40
    room.drops+=1
    assert score()['issues']
    room.drops=0
    room.trace[30:50]=[]
    assert score()['gap']>1 and score()['fps']==8
    room.trace=[]
    assert score()['p95'] is None and score()['issues']

def test_inbox_access():
    assert client.post('/api/control',json={"op":"capacity","value":10},headers=headers('audience')).status_code==403
    assert client.post('/api/control',json={"op":"capacity","value":0},headers=headers('presenter')).status_code==409
