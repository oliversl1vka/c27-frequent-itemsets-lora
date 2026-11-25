#!/bin/bash
# Inference-lane vLLM (GPU-B): base Qwen3.5-9B snapshot, no adapter. GPU UUID and model path required.
set -euo pipefail
P=~/c27_pilot
GPU_UUID=${1:?GPU UUID required}
M=${2:?base model snapshot dir}
PORT=${3:-8129}
LOG=${4:-vllm_gpub_base}
if pgrep -u "$USER" -f "port ${PORT}" >/dev/null; then echo "REFUSE: vLLM of ours on port ${PORT}"; exit 3; fi
USED=$(nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u="$GPU_UUID" '$1==u{print $2}')
[ "${USED:-999999}" -le 1500 ] || { echo "REFUSE: GPU ${GPU_UUID} has ${USED} MiB in use"; exit 4; }
export PATH=$P/venv-vllm/bin:$PATH CUDA_VISIBLE_DEVICES=$GPU_UUID HF_HOME=$P/hf HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
MM=""; grep -q vision_config "$M/config.json" 2>/dev/null && MM="--limit-mm-per-prompt {\"image\":0,\"video\":0}"
mkdir -p ~/c27_runs/pstack
setsid nohup $P/venv-vllm/bin/vllm serve "$M" --host 127.0.0.1 --port "$PORT" --dtype bfloat16 --max-model-len 262144 --gpu-memory-utilization 0.90 $MM --enable-prefix-caching --served-model-name qwen3.5-9b --seed 0 > ~/c27_runs/pstack/"$LOG".log 2>&1 < /dev/null &
echo "pid $!"
