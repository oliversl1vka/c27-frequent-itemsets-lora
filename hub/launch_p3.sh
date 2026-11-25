#!/bin/bash
# P-stack 50-step training + P3 memory probe at 24,576 on the TRAIN SLOT (GPU0 by UUID), while vLLM serves on GPU2 (interference check).
# Refuses if GPU0 has >1500 MiB in use or if another of our training processes is running (single train slot).
set -euo pipefail
P=~/c27_pilot; TAG=${1:-pstack_p3_gpu0}; GPU_UUID=GPU-bb14ea93-9651-d79d-f4bf-1c414662998b
if pgrep -u "$USER" -f "pilot_train.py" >/dev/null; then echo "REFUSE: a training process of ours is already running"; exit 3; fi
USED=$(nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u=$GPU_UUID '$1==u{print $2}')
FREE=$(nvidia-smi --query-gpu=uuid,memory.free --format=csv,noheader,nounits | awk -F', ' -v u=$GPU_UUID '$1==u{print $2}')
[ "$USED" -le 1500 ] || { echo "REFUSE: GPU0 has ${USED} MiB in use"; exit 4; }
export HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 TRITON_CACHE_DIR=$P/triton TORCHINDUCTOR_CACHE_DIR=$P/inductor
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
export C27_MODEL_PATH=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a
export C27_DATA=$P/c27gen_pilot_train.jsonl
CAP=$(python3 -c "print(round(min(43.0,($FREE-3072)/1024),1))")
OUT=$P/out/$TAG; mkdir -p $OUT; nvidia-smi > $OUT/nvidia_smi_prelaunch.txt
echo "uuid=$GPU_UUID used=${USED}MiB free=${FREE}MiB cap=${CAP}GB maxlen=4096 steps=50 probes=${PROBES-24576,8192,16384} extra=${EXTRA:-none} date=$(date -Is)" | tee $OUT/launch.txt
. $P/venv/bin/activate
setsid nohup python $P/pilot_train.py --gpu_uuid $GPU_UUID --cap_gb $CAP --quant bf16 --max_len 4096 --steps 50 --accum 8 --probe_lens "${PROBES-24576,8192,16384}" ${EXTRA:-} --out $OUT > $OUT/train.log 2>&1 < /dev/null &
echo "pid $!" | tee -a $OUT/launch.txt
