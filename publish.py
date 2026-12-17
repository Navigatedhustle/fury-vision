import av, time, sys, struct, os
from fractions import Fraction
from pathlib import Path

now = time.monotonic
tag = b"fury-clock-v0001"


def stamp(seq, at, cut):
    data = tag + b"%012d%019d%d" % (seq, round(at * 1e9), int(cut))
    nal = bytes([6, 5, len(data)]) + data + b"\x80"
    return struct.pack(">I", len(nal)) + nal


def read(payload):
    j = payload.find(tag)
    if j < 0:
        return None
    b = payload[j + len(tag) :]
    return int(b[:12]), int(b[12:31]) / 1e9, b[31:32] == b"1"


def run(url, clips, offset=0, control=None):
    out = av.open(url, "w", format="rtsp", options={"rtsp_transport": "tcp"})
    seq = 0
    epoch = 0
    i = 0
    while True:
        with av.open("media/" + str(clips[i % len(clips)]) + ".mp4") as src:
            st = src.streams.video[0]
            if not seq:
                stream = out.add_stream_from_template(st)
                out.start_encoding()
                epoch = now() + 0.05
            if offset:
                src.seek(int(offset * 1e6))
                offset = 0
            for j, p in enumerate(src.demux(st)):
                if not p.size:
                    continue
                at = epoch + seq / 30
                if at > now():
                    time.sleep(max(0, at - now()))
                if control and seq % 3 == 0 and control.exists():
                    change = control.read_text().split()
                    target = float(change[0])
                    if now() >= target:
                        control.unlink(missing_ok=True)
                        clips = change[1:]
                        i = -1
                        break
                pkt = av.Packet(stamp(seq, at, j == 0) + bytes(p))
                pkt.stream = stream
                pkt.time_base = Fraction(1, 90000)
                pkt.pts = pkt.dts = seq * 3000
                pkt.duration = 3000
                pkt.is_keyframe = p.is_keyframe
                out.mux(pkt)
                seq += 1
        i += 1
        if i == 1 and len(clips) > 2 and clips[1] == "once":
            clips = clips[2:]
            i = 0


if __name__ == "__main__":
    run(
        sys.argv[1],
        sys.argv[2].split(","),
        float(sys.argv[3]),
        Path(sys.argv[4]) if len(sys.argv) > 4 else None,
    )
