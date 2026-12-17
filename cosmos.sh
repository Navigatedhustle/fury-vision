#!/bin/bash
# Optional server for a legitimately provisioned, pinned Cosmos-Reason2-8B directory.
set -euo pipefail
source env.sh
dir=models/Cosmos-Reason2-8B
[[ $(cat "$dir/revision") == a9fae2cf89dc64db96b12860417f0eb403013bb9 ]]
[[ $(nvidia-smi -i "$FURY_GPU_UUID" --query-gpu=memory.free --format=csv,noheader,nounits) -gt 65536 ]]
[[ -s state/ckey ]] || openssl rand -hex 32 >state/ckey
export CPATH="/usr/include/python3.12:/usr/include"
export PATH="$PWD/.vl/bin:$PATH" LD_PRELOAD="$PWD/bin/local.so" VLLM_HOST_IP=127.0.0.1
export VLLM_API_KEY=$(cat state/ckey)
exec .vl/bin/vllm serve "$dir" --host 127.0.0.1 --port 18788 --served-model-name Cosmos-Reason2-8B --dtype bfloat16 --max-num-seqs 2 --max-model-len 16384 --gpu-memory-utilization .16 --no-enable-prefix-caching --mm-processor-cache-gb 0 --enforce-eager --kernel-config '{"enable_flashinfer_autotune":false}' --media-io-kwargs '{"video":{"fps":4,"num_frames":48}}' --no-enable-log-requests --disable-uvicorn-access-log
