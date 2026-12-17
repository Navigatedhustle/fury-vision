from collections import deque
from math import hypot, atan2, degrees

names = [
    "Standing",
    "Walking",
    "Sitting",
    "Using an object",
    "Lying / resting",
    "No person visible",
    "Unclear / other",
    "Possible fall · review",
]


def bounded(x):
    return round(max(0.0, min(100.0, x)), 1)


def blank(missing=False):
    return dict(
        scores=[0, 0, 0, None, 0, 0 if missing else 100, 100 if missing else 0, 0],
        facts=["No usable pose"] * 8,
        caption="Pose unavailable" if missing else "No person visible",
        change="No clear change",
        features={},
    )


class Motion:
    def __init__(self, floor=0.68):
        self.floor = floor
        self.next = 0
        self.tracks = {}
        self.last = -1

    def step(self, t, persons, objects, cut=False):
        if cut or t - self.last > 0.75:
            self.tracks.clear()
        self.last = t
        self.tracks = {i: a for i, a in self.tracks.items() if t - a["t"] < 0.65}
        used = set()
        rows = []
        events = []
        visible = []
        for p in persons:
            a, b, c, d = p["box"]
            x = (a + c) / 2
            h = max(0.05, d - b)
            k = p["kp"]

            def mid(i):
                q = [j for j in k[i : i + 2] if j[2] > 0.26]
                return tuple(sum(z) / len(z) for z in zip(*q))[:2] if q else None

            hip = mid(11)
            shoulder = mid(5)
            if not hip or not shoulder:
                continue
            distance, i = min(
                [
                    (hypot((x - v["x"]) * 1.7, (d - v["d"]) * 0.8), j)
                    for j, v in self.tracks.items()
                    if j not in used
                ]
                + [(0.29, None)],
                key=lambda z: z[0],
            )
            if i is None:
                if p["conf"] < 0.48:
                    continue
                self.next += 1
                i = self.next
                self.tracks[i] = dict(q=deque(), mode="", up=0, obj=None)
            r = self.tracks[i]
            q = r["q"]
            p["id"] = i
            used.add(i)
            visible.append(p)
            r.update(t=t, x=x, d=d)
            while q and t - q[0][0] > 2:
                q.popleft()
            hx, y = hip
            sx, s = shoulder
            tilt = degrees(atan2(abs(hx - sx) * 1.78, max(0.001, y - s)))
            height = max([h] + [z[4] for z in q])
            past = [z for z in q if 0.25 <= t - z[0] <= 1.25]
            prev = min(past, key=lambda z: z[1], default=(t, y, s, x, h))
            dt = max(0.05, t - prev[0])
            drop = (y - prev[1]) / height
            sd = (s - prev[2]) / height
            speed = max([(y - z[1]) / (t - z[0]) / height for z in past] + [0])
            travel = abs(x - prev[3]) * 1.78 / height / dt
            ratio = (c - a) * 1.78 / h
            low = y >= self.floor and d > 0.77
            lying = low and (tilt > 57 or ratio > 1.55) and s > self.floor - 0.08
            seated = low and y - s > 0.105 and (not mid(13) or mid(13)[1] < y + 0.09)
            upright = not low and tilt < 45 and h > 0.45
            hand = False
            obj = None
            motion = False
            for wx, wy, conf in k[9:11]:
                if conf < 0.3:
                    continue
                hand |= wy > self.floor + 0.08
                for label, (l, u, v, w) in objects:
                    if label in (56, 57, 59, 60, 62) or v - l > 0.34:
                        continue
                    ox = (l + v) / 2
                    oy = (u + w) / 2
                    if hypot((ox - wx) * 1.78, oy - wy) < height * 0.21:
                        obj = (label, ox, oy, wx, wy)
                        if r["obj"] and r["obj"][0] == label:
                            _, X, Y, W, H = r["obj"]
                            motion = (
                                hypot(ox - X - wx + W, oy - Y - wy + H) < 0.045
                                and hypot(wx - W, wy - H) > 0.009
                            )
            r["obj"] = obj
            new = not q
            if low and not r.get("down"):
                r["down"] = t
            if not low:
                r["down"] = 0
            rapid = (
                drop > 0.21
                and sd > 0.32
                and speed > 0.43
                and s > 0.58
                and (tilt > 43 or ratio > 1.15 or sd > 0.42)
            )
            if (
                not r["mode"]
                and low
                and past
                and drop > 0.18
                and (sd > 0.12 or seated)
                and h < 0.89 * height
            ):
                r.setdefault(
                    "candidate", ("Rapid descent" if rapid else "Ambiguous lowering", t)
                )
                if rapid:
                    r["candidate"] = ("Rapid descent", r["candidate"][1])
            if (
                not r["mode"]
                and low
                and "candidate" in r
                and t - r["candidate"][1] >= 0.12
            ):
                category = r["candidate"][0]
                if seated and tilt < 39 and sd < 0.35:
                    category = "Ambiguous lowering"
                r.update(mode=category, trigger=t)
                events.append((i, category))
            if not low:
                r.pop("candidate", None)
            if upright:
                if not r["up"]:
                    r["up"] = t
                if r["mode"] and t - r["up"] > 0.55:
                    events.append((i, "Upright again"))
                    r["mode"] = ""
                    r.pop("candidate", None)
            else:
                r["up"] = 0
            witnessed = r["mode"] == "Rapid descent"
            alert = witnessed and t - r["trigger"] < 2
            score = [
                bounded(86 - tilt * 0.65 - travel * 90) if upright else 5,
                bounded(travel * 340) if upright else 2,
                86 if seated else 40 if low and not lying else 4,
                80 if motion else 38 if obj else 0,
                87 if lying else 5,
                0,
                66 if not (upright or lying or seated) else 8,
                96 if alert else 43 if witnessed else 19 if r["mode"] else 0,
            ]
            cap = (
                "Rapid descent · low posture"
                if alert
                else "Already down, onset unseen"
                if lying and not r["mode"]
                else "Rising movement"
                if drop < -0.17
                else "Bent torso"
                if tilt > 48 and not low
                else names[score.index(max(score))]
            )
            feat = dict(
                hip=round(y, 3),
                shoulder=round(s, 3),
                tilt=round(tilt),
                drop=round(drop, 2),
                duration=round(dt, 2),
                speed=round(speed, 2),
                ratio=round(ratio, 2),
                floor=self.floor,
                hand_low=hand,
                down=round(t - r["down"], 1) if low else 0,
            )
            facts = [
                f"Torso {tilt:.0f}° from vertical",
                f"Lateral {travel:.2f} heights/s",
                f"Hip y {y:.2f} · knee relation",
                "Wrist + co-motion"
                if motion
                else "Wrist nearby"
                if obj
                else "No nearby object",
                f"Box W/H {ratio:.2f} · low {feat['down']}s",
                f"Track {i}",
                f"Shoulder y {s:.2f}",
                f"Hip Δ {drop:.2f} in {dt:.2f}s · hand low {hand}",
            ]
            rows.append(
                dict(
                    track=i,
                    scores=score,
                    facts=facts,
                    caption=cap,
                    features=feat,
                    change="Someone entered"
                    if new
                    else "Movement / posture change"
                    if abs(drop) > 0.09 or travel > 0.12
                    else "No clear change",
                )
            )
            q.append((t, y, s, x, h))
        return (
            max(
                rows,
                key=lambda z: (z["scores"][7], max(z["scores"])),
                default=blank(bool(persons)),
            ),
            visible,
            events,
            rows,
        )
