import cv2 as cv, numpy as np, time
from pathlib import Path
from cuda.bindings import runtime as cu
import tensorrt as trt

cv.setNumThreads(1)


def cuda(r):
    if int(r[0]):
        raise RuntimeError(str(r[0]))
    return r[1] if len(r) > 1 else None


class Engine:
    def __init__(self, name):
        self.log = trt.Logger(trt.Logger.ERROR)
        self.rt = trt.Runtime(self.log)
        self.e = self.rt.deserialize_cuda_engine(
            Path("models/" + name + ".plan").read_bytes()
        )
        self.ctx = self.e.create_execution_context()
        self.keys = list(self.e)
        self.s = cuda(cu.cudaStreamCreate())
        self.buff = {}
        self.shape = tuple(self.e.get_tensor_shape("input"))[1:]
        self.ctx.set_input_shape("input", (8, *self.shape))
        for k in self.keys:
            self.buff[k] = cuda(
                cu.cudaMalloc(int(np.prod(self.ctx.get_tensor_shape(k))) * 4)
            )
            self.ctx.set_tensor_address(k, self.buff[k])

    def __call__(self, x):
        x = np.ascontiguousarray(x, dtype=np.float32)
        assert 1 <= len(x) <= 8 and x.shape[1:] == self.shape
        self.ctx.set_input_shape("input", x.shape)
        cuda(
            cu.cudaMemcpyAsync(
                self.buff["input"],
                x.ctypes.data,
                x.nbytes,
                cu.cudaMemcpyKind.cudaMemcpyHostToDevice,
                self.s,
            )
        )
        assert self.ctx.execute_async_v3(self.s)
        res = []
        for k in self.keys:
            if k == "input":
                continue
            a = np.empty(tuple(self.ctx.get_tensor_shape(k)), np.float32)
            cuda(
                cu.cudaMemcpyAsync(
                    a.ctypes.data,
                    self.buff[k],
                    a.nbytes,
                    cu.cudaMemcpyKind.cudaMemcpyDeviceToHost,
                    self.s,
                )
            )
            res.append(a)
        cuda(cu.cudaStreamSynchronize(self.s))
        return res


def prep(images, pose=False):
    x = np.stack(images).astype("f")
    if pose:
        x = x[:, :, :, ::-1].copy()
    x -= [123.675, 116.28, 103.53] if pose else [103.53, 116.28, 123.675]
    x /= [58.395, 57.12, 57.375] if pose else [57.375, 57.12, 58.395]
    return np.ascontiguousarray(x.transpose(0, 3, 1, 2))


class Vision:
    def __init__(self):
        self.det = Engine("raw")
        self.pose = Engine("pose")

    def __call__(self, images):
        ins = []
        scales = []
        for im in images:
            h, w = im.shape[:2]
            s = 640 / max(w, h)
            x = np.full((640, 640, 3), 114, "uint8")
            a = cv.resize(im, (round(w * s), round(h * s)))
            x[: len(a), : a.shape[1]] = a
            ins.append(x)
            scales.append(s)
        boxes, scores = self.det(prep(ins))
        out = []
        work = []
        crops = []
        for im, s, bb, sc in zip(images, scales, boxes, scores):
            h, w = im.shape[:2]
            persons = []
            objects = []
            out.append((persons, objects))
            ids = np.flatnonzero(sc.max(1) > 0.3)
            conf = sc[ids].max(1)
            cat = sc[ids].argmax(1)
            b = bb[ids] / s
            b[:, ::2] = b[:, ::2].clip(0, w)
            b[:, 1::2] = b[:, 1::2].clip(0, h)
            rect = b.copy()
            rect[:, 2:] -= b[:, :2]
            for j in cv.dnn.NMSBoxesBatched(
                rect.tolist(), conf.tolist(), cat.tolist(), 0.3, 0.5
            ):
                x, y, X, Y = map(float, b[j])
                l = int(cat[j])
                box = [x / w, y / h, X / w, Y / h]
                if l:
                    objects.append((l, box))
                    continue
                if Y - y < 26 or len(persons) >= 8:
                    continue
                f = 256 / (max(Y - y, (X - x) * 4 / 3) * 1.25)
                tx = 96 - f * (x + X) / 2
                ty = 128 - f * (y + Y) / 2
                crops.append(
                    cv.warpAffine(im, np.array([[f, 0, tx], [0, f, ty]]), (192, 256))
                )
                p = dict(box=box, conf=float(conf[j]))
                persons.append(p)
                work.append((p, f, tx, ty, w, h))
        for i in range(0, len(crops), 8):
            xs, ys = self.pose(prep(crops[i : i + 8], True))
            for x, y, (p, f, tx, ty, w, h) in zip(xs, ys, work[i:]):
                p["kp"] = (
                    np.stack(
                        (
                            (x.argmax(1) / 2 - tx) / f / w,
                            (y.argmax(1) / 2 - ty) / f / h,
                            np.minimum(x.max(1), y.max(1)),
                        ),
                        1,
                    )
                    .round(4)
                    .tolist()
                )
        return out


if __name__ == "__main__":
    import json

    v = Vision()
    for i in range(8):
        c = cv.VideoCapture(f"media/{i}.mp4")
        ims = []
        r = []
        while c.grab():
            if (int(c.get(1)) - 1) % 3:
                continue
            ims.append(cv.resize(c.retrieve()[1], (960, 540)))
            if len(ims) == 4:
                r.extend(v(ims))
                ims = []
        if ims:
            r.extend(v(ims))
        Path(f"state/public{i}.json").write_text(json.dumps(r))
        print(i, len(r), sum(bool(p) for p, o in r), flush=True)
