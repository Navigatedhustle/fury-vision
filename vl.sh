#!/bin/bash
set -e
source env.sh
export CPATH="/usr/include/python3.12:/usr/include"
sha256sum -c --quiet audited.sha256
export VLLM_API_KEY=$(cat state/vkey)
export PATH="$PWD/.vl/bin:$PATH"
export LD_PRELOAD="$PWD/bin/local.so" VLLM_HOST_IP=127.0.0.1
exec .vl/bin/vllm serve models/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4 --host 127.0.0.1 --port 18787 --served-model-name nemotron-3.5-super-vl --trust-remote-code --kernel-config '{"enable_flashinfer_autotune":false}' --max-model-len 16384 --max-num-seqs 3 --max-num-batched-tokens 8192 --gpu-memory-utilization 0.58 --no-enable-prefix-caching --mm-processor-cache-gb 0 --limit-mm-per-prompt '{"video":1,"image":0,"audio":0}' --enforce-eager --mamba-backend flashinfer --mamba-ssm-cache-dtype float16 --video-pruning-rate 0.5 --media-io-kwargs '{"video":{"fps":2,"num_frames":32}}' --reasoning-parser nemotron_v3 --no-enable-log-requests --disable-uvicorn-access-log
