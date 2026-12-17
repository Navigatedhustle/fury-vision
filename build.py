import onnx as o, numpy as np, tensorrt as t
from pathlib import Path

o.utils.extract_model("models/det.onnx", "models/raw.onnx", ["input"], ["1124", "1097"])
m = o.load("models/raw.onnx")
for v in [*m.graph.input, *m.graph.output]:
    v.type.tensor_type.shape.dim[0].dim_param = "batch"
del m.graph.value_info[:]
for i in m.graph.initializer:
    if i.name in ("1054", "1078"):
        a = o.numpy_helper.to_array(i).copy()
        a[0] = 0
        i.CopyFrom(o.numpy_helper.from_array(a, i.name))
o.save(m, "models/raw.onnx")
L = t.Logger(t.Logger.WARNING)
for file, shape in [("raw", (3, 640, 640)), ("pose", (3, 256, 192))]:
    b = t.Builder(L)
    n = b.create_network(0)
    p = t.OnnxParser(n, L)
    if not p.parse_from_file("models/" + file + ".onnx"):
        for i in range(p.num_errors):
            print(p.get_error(i))
        raise ValueError
    c = b.create_builder_config()
    c.set_flag(t.BuilderFlag.FP16)
    c.builder_optimization_level = 2
    c.set_memory_pool_limit(t.MemoryPoolType.WORKSPACE, 2**30)
    pr = b.create_optimization_profile()
    pr.set_shape("input", (1, *shape), (2, *shape), (8, *shape))
    c.add_optimization_profile(pr)
    plan = b.build_serialized_network(n, c)
    assert plan
    Path("models/" + file + ".plan").write_bytes(bytes(plan))
