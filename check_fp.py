from vision import *
import onnxruntime as ort, json

report = {}
for model in ["raw", "pose"]:
    e = Engine(model)
    ref = ort.InferenceSession(
        f"models/{model}.onnx", providers=["CPUExecutionProvider"]
    )
    batch = []
    for i, t in [(6, 0), (6, 1.4), (1, 6.5), (3, 1)]:
        c = cv.VideoCapture(f"media/{i}.mp4")
        c.set(1, int(t * 30))
        im = cv.resize(c.read()[1], (960, 540))
        if model == "raw":
            x = np.full((640, 640, 3), 114, "uint8")
            x[:360] = cv.resize(im, (640, 360))
        else:
            a, b, w, h = json.load(open(f"state/public{i}.json"))[round(t * 10)][0][0][
                "box"
            ]
            s = 256 / (max((h - b) * 540, (w - a) * 1280) * 1.25)
            x = cv.warpAffine(
                im,
                np.array(
                    [[s, 0, 96 - s * (a + w) * 480], [0, s, 128 - s * (b + h) * 270]]
                ),
                (192, 256),
            )
        batch.append(x)
    x = prep(batch, model == "pose")
    out = e(x)
    r = ref.run(None, {"input": x})
    d = {}
    report[model] = d
    if model == "raw":
        for name, k in zip(["fp16", "fp32"], [out, r]):
            d[name] = [
                list(map(float, b[s[:, 0].argmax()])) + [float(s[:, 0].max())]
                for b, s in zip(*k)
            ]
    else:
        dist = np.linalg.norm(
            np.array([a.argmax(-1) - b.argmax(-1) for a, b in zip(out, r)]) / 2, axis=0
        )
        d.update(mean_px=dist.mean(), max_px=dist.max())
    for n in (1, 2, 4, 8):
        q = np.stack([x[0]] * n)
        e(q)
        t = time.monotonic()
        for j in range(30):
            e(q)
        d[f"batch{n}_ms"] = (time.monotonic() - t) * 1000 / 30
print(json.dumps(report, indent=2))
