#!/usr/bin/env bash
# D011-90: TEST fork of audit/d050/trace/d68_ft_eval.sh. Args: ARM DRAW_INDEX (ARM in base|E4_s1|E4_s2; DRAW_INDEX must be 0).
# Same B*, serving, base_eval and lock as DEV. Differences: cases = worker-decrypted TEST prompts in /dev/shm (no gold),
# out = private ~/c27_runs/test_eval, n=735, no merge (merged E4 weights must already exist), base arm serves the base snapshot,
# no think capture. Idempotent/resumable. State: ~/c27_ops/status/TEST_EVAL_STATE.json (+ .log).
set -uo pipefail
exec 9>~/c27_ops/status/ft_eval.lock; flock -n 9 || { echo "REFUSE: orchestrator already running"; exit 2; }
CO=~/c27_ops/d50/co2; GATE=~/c27_data/h1render/d50; P=~/c27_pilot; PORT=8132
UUID=GPU-25d67594-bd8b-e300-d3e1-2f603942aad9
M=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a
CASES=/dev/shm/c27_test/test_eval/test_prompts.jsonl; ST=~/c27_ops/status/TEST_EVAL_STATE.json; LG=~/c27_ops/d90/TEST_EVAL_D90.log
ARM=${1:?arm}; DI=${2:?draw index}; THINK=; [ "$DI" = 0 ] || { echo "REFUSE: draw-index must be 0"; exit 2; }
declare -A RUN=([E4_s1]=E4_s1_20261112_143748 [E4_s2]=E4_s2_20261116_060321 [base]=base); A1=${RUN[$ARM]:?REFUSE unknown arm}; declare -A AD=([1]=$A1)
[ -s "$CASES" ] && [ "$(stat -c %a "$CASES")" = 600 ] || { echo "REFUSE: TEST prompts missing or not mode 600"; exit 2; }
umask 077; mkdir -p ~/c27_runs/test_eval; chmod 700 ~/c27_runs/test_eval
st(){ printf '{"t":"%s","adapter":"%s","phase":"%s","detail":"%s","pid":%d}\n' "$(date -Is)" "$1" "$2" "$3" $$ > $ST.tmp && mv $ST.tmp $ST; echo "$(date -Is) $1 $2 $3" >> $LG; }
gpuused(){ nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u=$UUID '$1==u{print $2}'; }
stopv(){ for p in $(pgrep -u "$USER" -f "[v]llm serve .*--port $PORT"); do kill -TERM $p; done; for i in $(seq 1 24); do pgrep -u "$USER" -f "[v]llm serve .*--port $PORT" >/dev/null || return 0; sleep 5; done; return 1; }
export C27_UNITS_REBUILT=~/c27_data/p1/units_det_20261030_124847/UNITS_REBUILT_DET.json C27_G2_DIR=~/c27_ops/g2
export C27_MODEL_PATH=$M C27_H1RENDER_DIR=$CO/src/h1render HF_HUB_OFFLINE=1 HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_DISABLE_IMPLICIT_TOKEN=1
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
for k in 1; do
  A=${AD[$k]}; OUT=~/c27_runs/test_eval/${A}_B32768; MG=~/c27_runs/merged/$A; [ "$A" = base ] && MG=$M
  if [ -s $OUT/summary.json ] && python3 -c "import json,sys;s=json.load(open('$OUT/summary.json'));sys.exit(0 if s.get('n_missing')==0 and s.get('n_expected')==735 else 1)"; then st $A done "complete"; continue; fi
  pgrep -u "$USER" -f "[b]ase_eval.py|[t]rain_real.py|[p]ilot_train.py" >/dev/null && { st $A blocked "own eval/train running"; exit 3; }
  [ -s $MG/config.json ] || { st $A failed "no merged weights (TEST never merges)"; exit 5; }
  if ! curl -sf -m5 http://127.0.0.1:$PORT/v1/models | grep -q "$MG"; then
    pgrep -u "$USER" -f "[v]llm serve .*--port $PORT" >/dev/null && stopv
    U=$(gpuused); [ "${U:-99999}" -le 1500 ] || { st $A blocked "GPU2 ${U}MiB in use before serve"; exit 4; }
    st $A serving "port $PORT"; bash $CO/hub/launch_vllm_gpub_base.sh $UUID $MG $PORT vllm_ft_$A >> $LG 2>&1
    ok=0; for i in $(seq 1 120); do curl -sf -m5 http://127.0.0.1:$PORT/v1/models | grep -q "$MG" && { ok=1; break; }; sleep 10; done
    [ $ok = 1 ] || { st $A failed "vLLM not healthy in 20 min"; stopv; exit 6; }
  fi
  st $A evaluating "$OUT draw-index $DI"; mkdir -p $OUT; sha256sum $CASES | sed "s#$HOME#~#" > $OUT/cases.sha256
  $P/venv/bin/python $CO/src/pstack/base_eval.py --cases $CASES --gate-dir $GATE --out $OUT --port $PORT \
     --rungs 32768 --draws 3 --draw-index $DI ${THINK:+--save-think-dir $THINK} >> $OUT/base_eval.log 2>&1; rc=$?
  if [ $rc -ne 0 ]; then st $A failed "base_eval rc=$rc (see $OUT/errors.jsonl); resumable"; stopv; exit 7; fi
  stopv; st $A done "complete"
done
st ALL done "$A1 TEST outputs at 32768 complete (draw $DI)"
