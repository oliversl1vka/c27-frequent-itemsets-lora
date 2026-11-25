#!/bin/bash
# Diagnostic vLLM on GPU0 (train slot, idle; inference allowed when no training is leased) with fp32 GDN/SSM state.
# One factor vs the GPU2 server: --mamba-ssm-cache-dtype float32. Refuses if GPU0 has >1500 MiB in use or a training process of ours runs.
set -euo pipefail
P=~/c27_pilot; GPU_UUID=GPU-bb14ea93-9651-d79d-f4bf-1c414662998b
if pgrep -u "$USER" -f "pilot_train.py" >/dev/null; then echo "REFUSE: training running"; exit 3; fi
USED=$(nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u=$GPU_UUID '$1==u{print $2}')
[ "$USED" -le 1500 ] || { echo "REFUSE: GPU0 has ${USED} MiB in use"; exit 4; }
export PATH=$P/venv-vllm/bin:$PATH CUDA_VISIBLE_DEVICES=$GPU_UUID HF_HOME=$P/hf HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
mkdir -p ~/c27_runs/pstack
setsid nohup $P/venv-vllm/bin/vllm serve Qwen/Qwen3.5-9B --revision c202236235762e1c871ad0ccb60c8ee5ba337b9a --host 127.0.0.1 --port 8128 --dtype bfloat16 --max-model-len 262144 --gpu-memory-utilization 0.90 --limit-mm-per-prompt '{"image":0,"video":0}' --enable-prefix-caching --served-model-name qwen3.5-9b --seed 0 --mamba-ssm-cache-dtype float32 > ~/c27_runs/pstack/vllm_gpu0_fp32ssm.log 2>&1 < /dev/null &
echo "pid $!"
