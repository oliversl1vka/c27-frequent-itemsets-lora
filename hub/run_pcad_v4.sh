#!/bin/bash
# D011-4 PC-AD on real PILOT cases (Δ25 / D006 AD-4). GPU0 by UUID; refuses if GPU0 is busy (>1500 MiB) or a GPU0 job of ours runs.
# 1 render 8 PILOT cases (G2-filtered) -> 2 serve the MERGED pstack checkpoint on 8128 -> greedy outputs -> stop our server ->
# 3 teacher-force through HF base+PEFT and HF base. Pass: argmax(vs PEFT) >= 0.99 AND measurably different from base.
set -euo pipefail
# v4 (D011-13): usage run_pcad_v4.sh G2_V4_RUNDIR; render_pilot_v4 refuses unless that run dir PASSED det4+verify3.
G2RD=${1:?usage: run_pcad_v4.sh G2_V4_RUNDIR}; [ -f "$G2RD/G2V4_DET_VERIFY_PASS" ] || { echo "REFUSE: no G2 v4 PASS marker"; exit 2; }
# D011-38: plan-G2 guard (pins the v5 marker) -> this superseded v4 chain now always refuses; intentional fail-closed.
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
PY=~/c27_data/venv-data/bin/python
[ -x "$PY" ] || PY=python
GATE_PY="$SCRIPT_DIR/../src/h1render/plan_g2_gate.py"
"$PY" "$GATE_PY" --g2-rundir "$G2RD" || { echo "REFUSE: plan-G2 not PASS (run_pcad_v4)"; exit 2; }
P=~/c27_pilot; GPU_UUID=GPU-bb14ea93-9651-d79d-f4bf-1c414662998b; R=~/c27_runs/pcad; mkdir -p $R
if pgrep -u "$USER" -f "pilot_train.py|merge_parity.py|port 8128" >/dev/null; then echo "REFUSE: GPU0 job of ours running"; exit 3; fi
USED=$(nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u=$GPU_UUID '$1==u{print $2}')
[ "$USED" -le 1500 ] || { echo "REFUSE: GPU0 has ${USED} MiB in use"; exit 4; }
~/c27_data/venv-data/bin/python ~/c27_ops/pcad/render_pilot_v4.py ~/c27_data/final/bundle/units.jsonl ~/c27_data/vaultart/train_pilot_assigned.json "$G2RD" $R/pilot_cases.json 8
bash ~/c27_pilot/launch_vllm_gpu0_merged.sh ~/c27_runs/merged_pstack_adapter vllm_gpu0_pcad
for i in $(seq 1 120); do curl -sf http://127.0.0.1:8128/v1/models >/dev/null && break; sleep 10; done
curl -sf http://127.0.0.1:8128/v1/models >/dev/null || { echo "vLLM 8128 not ready"; exit 5; }
HF_HOME=$P/hf HF_HUB_OFFLINE=1 $P/venv-vllm/bin/python ~/c27_ops/pcad/pcad_vllm.py --cases $R/pilot_cases.json --tag real8
VP=$(pgrep -u "$USER" -f "vllm serve .*--port 8128" | head -1); [ -n "$VP" ] && kill $VP; sleep 20
pgrep -u "$USER" -f "port 8128" >/dev/null && { pkill -u "$USER" -f "vllm serve .*--port 8128"; sleep 15; }
export HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 CUDA_VISIBLE_DEVICES=$GPU_UUID; unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
. $P/venv/bin/activate; export C27_MODEL_PATH=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a
python ~/c27_ops/src/pstack/parity_hf.py --inp $R/pcad_vllm_real8.json --tag pcad_real8_hfpeft --adapter $P/out/pstack_adapter_save/adapter
python ~/c27_ops/src/pstack/parity_hf.py --inp $R/pcad_vllm_real8.json --tag pcad_real8_hfbase
echo PCAD_DONE
