"""Fetch only pinned core dependencies. Never execute an unverified download."""
import hashlib, os, subprocess, zipfile, shutil, sys, tarfile, tempfile
from pathlib import Path

UV_URL = "https://files.pythonhosted.org/packages/21/56/9daf8bbe4a9a36eb0b9257cf5e1e20f9433d0ce996778ccf1929cbe071a4/uv-0.9.17-py3-none-manylinux_2_17_aarch64.manylinux2014_aarch64.musllinux_1_1_aarch64.whl"
hashes = {p:h for h,p in (s.split() for s in Path("assets.sha256").read_text().splitlines())}

def matches(path):
    p=Path(path)
    if not p.is_file(): return False
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()==hashes[str(p)]

def fetch(name,url):
    if matches(name): return
    path=Path(name)
    tmp=path.with_suffix(path.suffix+".part")
    subprocess.run(["curl","--proto","=https","--proto-redir","=https","-fsSL","--retry","4","--retry-all-errors","--connect-timeout","20","--max-time","1800",url,"-o",str(tmp)],check=True)
    with tmp.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=hashes[name]:
            tmp.unlink()
            raise SystemExit("Digest mismatch for "+name)
    tmp.replace(path)

def install():
    if not matches('bin/uv'):
        fetch("state/uv.whl",UV_URL)
        with zipfile.ZipFile("state/uv.whl") as z:
            exe=Path('bin/uv')
            exe.write_bytes(z.read(next(k for k in z.namelist() if k.endswith('/uv'))))
            if not matches(exe): raise SystemExit("Invalid uv binary")
            exe.chmod(0o700)
    fetch("models/det.onnx","https://huggingface.co/bukuroo/RTMDet-ONNX/resolve/main/rtmdet-s-coco.onnx")
    fetch("state/pose.zip","https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.zip")
    if not matches("models/pose.onnx"):
        with zipfile.ZipFile("state/pose.zip") as z:
            Path("models/pose.onnx").write_bytes(z.read(next(k for k in z.namelist() if k.endswith('.onnx'))))
    if not matches("models/pose.onnx"): raise SystemExit("Invalid pose model")
    fetch("state/asr.tar.bz2","https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2")
    fetch("bin/mediamtx_v1.22.1_linux_arm64.tar.gz","https://github.com/bluenviron/mediamtx/releases/download/v1.22.1/mediamtx_v1.22.1_linux_arm64.tar.gz")
    for archive,root,prefix in [("state/asr.tar.bz2","models","models/sherpa-"),("bin/mediamtx_v1.22.1_linux_arm64.tar.gz","bin","bin/mediamtx")]:
        if all(matches(p) for p in hashes if p.startswith(prefix)):continue
        with tarfile.open(archive) as tf:
            tf.extractall(root,filter="data")
    Path('bin/mediamtx').chmod(0o700)
    for p in hashes:
        if p!="state/uv.whl" and not matches(p): raise SystemExit("Invalid asset "+p)
if __name__=="__main__": install()
