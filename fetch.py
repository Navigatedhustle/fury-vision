"""Optional review weights and model code, restricted to a pinned manifest."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib, subprocess

NAME = "NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4"
REV = "ae1368329b1fc76b71534c5d04b87b35d9cc6e15"
ROOT = Path("models")/NAME

def verify(path,digest):
    if not path.is_file(): return False
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()==digest

def fetch(row):
    digest,filename=row.split()
    p=Path(filename)
    if p.parent!=ROOT: raise ValueError("Unexpected model path")
    if verify(p,digest): return
    tmp=p.with_name(p.name+".part")
    url=f"https://huggingface.co/nvidia/{NAME}/resolve/{REV}/{p.name}"
    subprocess.run(["curl","-fLsS","--retry","4","--retry-all-errors","--proto","=https","--proto-redir","=https","--connect-timeout","25","--max-time","3600","-o",str(tmp),url],check=True)
    if not verify(tmp,digest):
        tmp.unlink()
        raise ValueError("Model checksum mismatch for "+p.name)
    tmp.replace(p)
    print("Verified",p.name,flush=True)

if __name__=="__main__":
    ROOT.mkdir(exist_ok=True)
    rows=Path("review.sha256").read_text().splitlines()
    if len(rows)!=105: raise ValueError("Incomplete review manifest")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch,rows))
    (ROOT/"revision").write_text(REV)
