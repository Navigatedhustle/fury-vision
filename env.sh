umask 077
export CUDA_DEVICE_ORDER=PCI_BUS_ID HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 VLLM_DISABLE_COMPILE_CACHE=0 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
export PATH="$PWD/bin:$PWD/.venv/bin:/usr/local/cuda/bin:$PATH"
export PORT=${PORT:-8787} RTSP_PORT=${RTSP_PORT:-18554}
select_gpu(){
 local detected
 detected=$(nvidia-smi --query-gpu=name,uuid --format=csv,noheader | awk -F', ' -v requested="${FURY_GPU_UUID:-}" '/GB300/ && (!requested || requested==$2) {print $2; exit}')
 [[ "$detected" == GPU-* ]] || { echo "No GB300 found. Check nvidia-smi and FURY_GPU_UUID." >&2; return 1; }
 export FURY_GPU_UUID="$detected" CUDA_VISIBLE_DEVICES="$detected"
}
select_gpu || return 1
