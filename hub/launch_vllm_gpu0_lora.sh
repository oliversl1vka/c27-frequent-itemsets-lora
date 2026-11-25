#!/bin/bash
# Diagnostic vLLM on GPU0 (train slot; no training of ours running) serving a merged adapter checkpoint. Base model + runtime LoRA (one factor vs merged serving).
set -euo pipefail
P=~/c27_pilot; GPU_UUID=GPU-bb14ea93-9651-d79d-f4bf-1c414662998b; A=${1:?adapter dir}; LOG=${2:-vllm_gpu0_lora}
if pgrep -u "$USER" -f "pilot_train.py|merge_parity.py|port 8128" >/dev/null; then echo "REFUSE: GPU0 job of ours running"; exit 3; fi
USED=$(nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u=$GPU_UUID '$1==u{print $2}')
[ "$USED" -le 1500 ] || { echo "REFUSE: GPU0 has ${USED} MiB in use"; exit 4; }
export PATH=$P/venv-vllm/bin:$PATH CUDA_VISIBLE_DEVICES=$GPU_UUID HF_HOME=$P/hf HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
MM="--limit-mm-per-prompt {\"image\":0,\"video\":0}"
setsid nohup $P/venv-vllm/bin/vllm serve Qwen/Qwen3.5-9B --revision c202236235762e1c871ad0ccb60c8ee5ba337b9a --host 127.0.0.1 --port 8128 --dtype bfloat16 --max-model-len 262144 --gpu-memory-utilization 0.90 $MM --enable-prefix-caching --served-model-name qwen3.5-9b --seed 0 --enable-lora --max-lora-rank 32 --lora-modules c27=$A > ~/c27_runs/pstack/$LOG.log 2>&1 < /dev/null &
echo "pid $!"
