#!/bin/bash
# HF base+PEFT teacher-forced parity on GPU0 for vLLM runtime-LoRA outputs.
set -euo pipefail
P=~/c27_pilot; GPU_UUID=GPU-bb14ea93-9651-d79d-f4bf-1c414662998b
if pgrep -u "$USER" -f "pilot_train.py|merge_parity.py|port 8128" >/dev/null; then echo "REFUSE: GPU0 job of ours running"; exit 3; fi
USED=$(nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u=$GPU_UUID '$1==u{print $2}')
[ "$USED" -le 1500 ] || { echo "REFUSE: GPU0 has ${USED} MiB in use"; exit 4; }
export HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 CUDA_VISIBLE_DEVICES=$GPU_UUID
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
. $P/venv/bin/activate
C27_MODEL_PATH=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a python ~/c27_ops/src/pstack/parity_hf.py --inp ~/c27_runs/pstack/parity_vllm_lora8.json --tag lora8_hfpeft --adapter $P/out/pstack_adapter_save/adapter
C27_MODEL_PATH=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a python ~/c27_ops/src/pstack/parity_hf.py --inp ~/c27_runs/pstack/parity_vllm_lora8.json --tag lora8_hfbase
