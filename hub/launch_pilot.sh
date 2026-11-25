#!/bin/bash
# PROVISIONAL — shared card, not a gated P3 measurement. Picks GPU0/GPU1 with most free memory at launch.
P=~/c27_pilot; QUANT=${1:-bf16}; MAXLEN=${2:-4096}; TAG=${3:-run1}
export HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 TRITON_CACHE_DIR=$P/triton TORCHINDUCTOR_CACHE_DIR=$P/inductor
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
export C27_MODEL_PATH=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a
export C27_DATA=$P/c27gen_pilot_train.jsonl
read IDX UUID FREE <<<$(nvidia-smi --query-gpu=index,uuid,memory.free --format=csv,noheader,nounits | awk -F', ' '$1<=1' | sort -t, -k3 -nr | head -1 | tr -d ',')
CAP=$(python3 -c "print(round(min(26.0,($FREE-3072)/1024),1))")
OUT=$P/out/$TAG; mkdir -p $OUT
nvidia-smi > $OUT/nvidia_smi_prelaunch.txt
echo "picked idx=$IDX uuid=$UUID free=${FREE}MiB cap=${CAP}GB quant=$QUANT maxlen=$MAXLEN" | tee $OUT/launch.txt
. $P/venv/bin/activate
setsid nohup python $P/pilot_train.py --gpu_uuid $UUID --cap_gb $CAP --quant $QUANT --max_len $MAXLEN --out $OUT > $OUT/train.log 2>&1 < /dev/null &
echo "pid $!" | tee -a $OUT/launch.txt
