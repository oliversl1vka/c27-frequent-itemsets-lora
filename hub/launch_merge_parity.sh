#!/bin/bash
# Merge parity + merged-model save on GPU0 (train slot) by UUID. Refuses if GPU0 is in use or a training/vLLM process of ours runs.
set -euo pipefail
P=~/c27_pilot; GPU_UUID=GPU-bb14ea93-9651-d79d-f4bf-1c414662998b
if pgrep -u "$USER" -f "pilot_train.py|port 8128" >/dev/null; then echo "REFUSE: GPU0 job of ours running"; exit 3; fi
USED=$(nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u=$GPU_UUID '$1==u{print $2}')
[ "$USED" -le 1500 ] || { echo "REFUSE: GPU0 has ${USED} MiB in use"; exit 4; }
export HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 CUDA_VISIBLE_DEVICES=$GPU_UUID
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
export C27_MODEL_PATH=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a
. $P/venv/bin/activate
setsid nohup python ~/c27_ops/src/pstack/merge_parity.py --adapter $P/out/pstack_adapter_save/adapter --inp ~/c27_runs/pstack/parity_vllm_base8.json \
  --out ~/c27_runs/merged_pstack_adapter --tag adapter_save > ~/c27_runs/pstack/merge_parity.log 2>&1 < /dev/null &
echo "pid $!"
