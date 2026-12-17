#!/bin/bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
umask 077
mkdir -p state runs bin models
chmod 700 state runs models
exec 9>state/setup.lock
flock -n 9 || { echo "Another setup is running."; exit 1; }
[[ $(uname -m) == aarch64 && $EUID != 0 ]] || { echo "Run as the Fury user on Linux ARM64."; exit 1; }
for tool in nvidia-smi curl python3.12 sha256sum gcc systemctl; do command -v "$tool" >/dev/null || { echo "Missing $tool. See docs/Install.pdf."; exit 1; }; done
source env.sh
systemctl --user show-environment >/dev/null || { echo "Log in directly as your desktop user with a running systemd user manager."; exit 1; }
if systemctl --user is-active --quiet "fury-vision-$PORT-app.service"; then echo 'Stop this installation before setup.'; exit 1; fi
[[ $(df --output=avail -k . | tail -1) -gt 15728640 ]] || { echo "Reserve at least 15 GiB free."; exit 1; }
sha256sum -c --quiet replay.sha256
gcc -shared -fPIC -O2 offline.c -ldl -o bin/local.so.new
mv bin/local.so.new bin/local.so
python3.12 install_assets.py
[[ -x .venv/bin/python ]] || bin/uv venv --python /usr/bin/python3.12 .venv
bin/uv pip install --python .venv/bin/python -r requirements.lock
bin/uv pip check --python .venv/bin/python
ln -sf "$(python -c 'import imageio_ffmpeg as f;print(f.get_ffmpeg_exe())')" bin/ffmpeg
cp voices/care-*.wav state/
signature=$( { nvidia-smi -i "$FURY_GPU_UUID" --query-gpu=uuid,driver_version --format=csv,noheader; sha256sum build.py requirements.lock models/{det,pose}.onnx; } | sha256sum )
if [[ "$signature" != "$(cat state/engine.id 2>/dev/null || true)" ]] || ! sha256sum -c --quiet state/engines.sha256 2>/dev/null; then
 echo "Building TensorRT engines on this device"
 python build.py
 sha256sum models/{pose,raw}.plan >state/engines.sha256
 echo "$signature" >state/engine.id
fi
python - <<'PY'
from vision import Vision
from speech import ASR
import numpy as np, av
from av.codec.hwaccel import HWAccel
Vision()([np.zeros((540,960,3),np.uint8)])
ASR()
with av.open("media/45.mp4",hwaccel=HWAccel("cuda", allow_software_fallback=False)) as c:
    if not c.streams.video[0].codec_context.is_hwaccel: raise RuntimeError("Hardware decode unavailable")
    next(c.decode(video=0))
PY
if [[ ${1:-} == --review ]]; then bash setup_review.sh; fi
echo "Setup complete. Run ./fury start"
