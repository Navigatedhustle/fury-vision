#!/bin/bash
set -eo pipefail
source env.sh
uname -m
nvidia-smi -i "$FURY_GPU_UUID" --query-gpu=name,driver_version,memory.free,memory.total,temperature.gpu --format=csv
df -h .
systemctl --user show -p Version
sha256sum -c --quiet replay.sha256
if [[ -e state/engines.sha256 ]]; then
 sha256sum -c --quiet state/engines.sha256
 bin/uv pip check --python .venv/bin/python
 python -c 'import av,tensorrt,sherpa_onnx;print("PyAV",av.__version__,"TensorRT",tensorrt.__version__,"ASR",sherpa_onnx.__version__)'
else echo "Setup still needed"; fi
