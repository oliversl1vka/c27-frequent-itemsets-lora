#!/bin/bash
# C27 real-data fine-tune launcher — GPU-A train slot. H1-render gate enforced in train_real.py (no bypass).
set -euo pipefail
ARM=${1:?usage: launch_train_real.sh ARM SEED DATA GATE_DIR GPU_UUID [CAP_GB]}
SEED=${2:?}
DATA=${3:?}
GATE_DIR=${4:?}
GPU_UUID=${5:?}
CAP_GB=${6:-44.0}  # D011-50: P3 peak 36.0 GB @24,576 tokens; 26 GB default would OOM on real renders
P=~/c27_pilot
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
export HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
  TRITON_CACHE_DIR=$P/triton TORCHINDUCTOR_CACHE_DIR=$P/inductor
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
export CUDA_VISIBLE_DEVICES=$GPU_UUID  # executor review: pin before python/torch starts
export C27_MODEL_PATH=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a
USED=$(nvidia-smi --query-compute-apps=gpu_uuid,used_memory --format=csv,noheader,nounits | awk -F', ' -v u="$GPU_UUID" '$1==u{sum+=$2} END{print sum+0}')
if [ "${USED:-0}" -gt 1500 ]; then
  echo "REFUSE: GPU $GPU_UUID already has ${USED} MiB in use (limit 1500 MiB)" >&2
  exit 3
fi
# D011-50: gate code from this checkout (deployed ~/c27_ops/h1render may differ -> gate_code_sha256 mismatch)
export C27_H1RENDER_DIR=${C27_H1RENDER_DIR:-$(cd "$SCRIPT_DIR/../src/h1render" && pwd)}
# D011-70: also docs/ prefix (reports; not imported by train_real).
# D011-69: also RUNLOG.md (ops log; not imported by train_real).
# D011-67: allowlist extended by exact path for files NOT imported by train_real (ops tooling, eval, SAP-A, data-side
# trace construction); train_real imports only src/h1render gate files (h1render_gate -> plan_g2_gate, devtest_ledger;
# plan_g2_gate -> g2_consensus) + itself.
# D011-50 N5 handling (Sonnet consult g2v5_sonnet_d050n5): clean checkout; diff vs the G2 receipt sha limited to an allowlist
RECEIPT_SHA=${C27_RECEIPT_SHA:-6b52d6cd515149c7fd686820ca9e82d95175a4db}
REPO=$(cd "$SCRIPT_DIR/.." && pwd)
[ -z "$(git -C "$REPO" status --porcelain --untracked-files=no)" ] || { echo "REFUSE: checkout not clean (N5)" >&2; exit 4; }
BAD=$(git -C "$REPO" diff --name-only "$RECEIPT_SHA" HEAD | grep -Ev '^(audit/|decisions/|docs/|tests/|hub/train_real\.py$|hub/launch_train_real\.sh$|src/h1render/h1render_gate\.py$|src/h1render/h1render_r4_rowsize\.py$|src/h1render/h1render_trainside_drop\.py$|hub/hubctl\.py$|ops/status/(WORKSTATE\.json|c27_status_check\.sh|hub_status\.py)$|src/c27/trace_v1\.py$|src/pstack/base_eval\.py$|src/sapa/(cell_weights|floor_ceiling|null_simulation|plateau_bstar|primary_analysis)\.py$|RUNLOG\.md$)' || true)
[ -z "$BAD" ] || { echo "REFUSE: files changed since receipt outside N5 allowlist: $BAD" >&2; exit 4; }
PY=~/c27_data/venv-data/bin/python
[ -x "$PY" ] || PY=python
GATE_PY="$SCRIPT_DIR/../src/h1render/plan_g2_gate.py"
"$PY" "$GATE_PY" --gate-dir "$GATE_DIR" --data "$DATA" || { echo "REFUSE: plan-G2 not PASS (launch_train_real)"; exit 2; }
TAG="${ARM}_s${SEED}_$(date +%Y%m%d_%H%M%S)"
OUT=~/c27_runs/real/$TAG
SMOKE_ARGS=()
if [ -n "${C27_SMOKE_N:-}" ]; then  # D011-50 §12: pre-R0 2-epoch smoke on the first N kept examples
  OUT=~/c27_runs/smoke/$TAG; SMOKE_ARGS=(--smoke "$C27_SMOKE_N")
fi
# D011-75/76: S6-family mix sha checks BEFORE mkdir so a refusal does not leave an empty rundir.
if [ "$ARM" = S6 ] || [ "$ARM" = E1 ]; then
  PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db
  POOL=~/c27_data/train_render/d74_s6_c27gen/s6_c27gen_pool.jsonl
  POOL_SHA=f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8
  MIX_SHA=516aea3dd5a1284c499fc0ea13b7d4e7cbc859680df1ad8f9d77b785d6c82c5b
  MIX=~/c27_data/train_render/d74_s6_c27gen/train_render_trace_v1_S6mix.jsonl
  DATA_SHA=$(sha256sum "$DATA" | awk '{print $1}')
  [ "$DATA_SHA" = "$PARENT_SHA" ] || { echo "REFUSE: S6 --data sha $DATA_SHA != parent $PARENT_SHA" >&2; exit 6; }
  [ -f "$POOL" ] || { echo "REFUSE: S6 pool missing: $POOL" >&2; exit 6; }
  POOL_GOT=$(sha256sum "$POOL" | awk '{print $1}')
  [ "$POOL_GOT" = "$POOL_SHA" ] || { echo "REFUSE: S6 pool sha $POOL_GOT != $POOL_SHA" >&2; exit 6; }
  [ -f "$MIX" ] || { echo "REFUSE: S6 mix missing: $MIX" >&2; exit 6; }
  MIX_GOT=$(sha256sum "$MIX" | awk '{print $1}')
  [ "$MIX_GOT" = "$MIX_SHA" ] || { echo "REFUSE: S6 mix sha $MIX_GOT != $MIX_SHA" >&2; exit 6; }
  if [ -n "${C27_SYNTHETIC_DATA:-}" ] && [ "${C27_SYNTHETIC_DATA}" != "$POOL" ]; then
    echo "REFUSE: C27_SYNTHETIC_DATA already set to a different path" >&2; exit 6
  fi
  if [ -n "${C27_S6_MIX_SHA256:-}" ] && [ "${C27_S6_MIX_SHA256}" != "$MIX_SHA" ]; then
    echo "REFUSE: C27_S6_MIX_SHA256 already set to a different sha" >&2; exit 6
  fi
fi
# D011-77: E2 uses the same parent/pool and a new 8k/20% mix pin. Checks BEFORE mkdir.
if [ "$ARM" = E2 ]; then
  PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db
  POOL=~/c27_data/train_render/d74_s6_c27gen/s6_c27gen_pool.jsonl
  POOL_SHA=f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8
  MIX_SHA=4a070e1b6264e2011f874b21e98944edf7c608300a168c23fff2e1648178a3f3
  MIX=~/c27_data/train_render/d77_e2_c27gen/train_render_trace_v1_E2mix.jsonl
  DATA_SHA=$(sha256sum "$DATA" | awk '{print $1}')
  [ "$DATA_SHA" = "$PARENT_SHA" ] || { echo "REFUSE: E2 --data sha $DATA_SHA != parent $PARENT_SHA" >&2; exit 6; }
  [ -f "$POOL" ] || { echo "REFUSE: E2 pool missing: $POOL" >&2; exit 6; }
  POOL_GOT=$(sha256sum "$POOL" | awk '{print $1}')
  [ "$POOL_GOT" = "$POOL_SHA" ] || { echo "REFUSE: E2 pool sha $POOL_GOT != $POOL_SHA" >&2; exit 6; }
  [ -f "$MIX" ] || { echo "REFUSE: E2 mix missing: $MIX" >&2; exit 6; }
  MIX_GOT=$(sha256sum "$MIX" | awk '{print $1}')
  [ "$MIX_GOT" = "$MIX_SHA" ] || { echo "REFUSE: E2 mix sha $MIX_GOT != $MIX_SHA" >&2; exit 6; }
  if [ -n "${C27_SYNTHETIC_DATA:-}" ] && [ "${C27_SYNTHETIC_DATA}" != "$POOL" ]; then
    echo "REFUSE: C27_SYNTHETIC_DATA already set to a different path" >&2; exit 6
  fi
  if [ -n "${C27_S6_MIX_SHA256:-}" ] && [ "${C27_S6_MIX_SHA256}" != "$MIX_SHA" ]; then
    echo "REFUSE: C27_S6_MIX_SHA256 already set to a different sha" >&2; exit 6
  fi
fi
# D011-78: E6 uses the extended pool and a new 16k/20% mix pin. Checks BEFORE mkdir.
# D011-82: E4 reuses that same E6 16k pin (steps-matched control; epochs=4 is a trainer-spec only).
# D011-84: E8 reuses that same E6 16k pin (duration axis continued; epochs=6 is a trainer-spec only).
# D011-86: E5 reuses that same E6 16k pin (LoRA rank 32→64 at 4 epochs; r/alpha are a trainer-spec only).
if [ "$ARM" = E6 ] || [ "$ARM" = E4 ] || [ "$ARM" = E8 ] || [ "$ARM" = E5 ]; then
  PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db
  POOL=~/c27_data/train_render/d78_e6_c27gen/s6_c27gen_pool_ext4000.jsonl
  POOL_SHA=7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab
  MIX_SHA=24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd
  MIX=~/c27_data/train_render/d78_e6_c27gen/train_render_trace_v1_E6mix.jsonl
  DATA_SHA=$(sha256sum "$DATA" | awk '{print $1}')
  [ "$DATA_SHA" = "$PARENT_SHA" ] || { echo "REFUSE: $ARM --data sha $DATA_SHA != parent $PARENT_SHA" >&2; exit 6; }
  [ -f "$POOL" ] || { echo "REFUSE: $ARM pool missing: $POOL" >&2; exit 6; }
  POOL_GOT=$(sha256sum "$POOL" | awk '{print $1}')
  [ "$POOL_GOT" = "$POOL_SHA" ] || { echo "REFUSE: $ARM pool sha $POOL_GOT != $POOL_SHA" >&2; exit 6; }
  [ -f "$MIX" ] || { echo "REFUSE: $ARM mix missing: $MIX" >&2; exit 6; }
  MIX_GOT=$(sha256sum "$MIX" | awk '{print $1}')
  [ "$MIX_GOT" = "$MIX_SHA" ] || { echo "REFUSE: $ARM mix sha $MIX_GOT != $MIX_SHA" >&2; exit 6; }
  if [ -n "${C27_SYNTHETIC_DATA:-}" ] && [ "${C27_SYNTHETIC_DATA}" != "$POOL" ]; then
    echo "REFUSE: C27_SYNTHETIC_DATA already set to a different path" >&2; exit 6
  fi
  if [ -n "${C27_S6_MIX_SHA256:-}" ] && [ "${C27_S6_MIX_SHA256}" != "$MIX_SHA" ]; then
    echo "REFUSE: C27_S6_MIX_SHA256 already set to a different sha" >&2; exit 6
  fi
fi
# D011-80: E7 uses the further-extended pool and a new 32k/20% mix pin. Checks BEFORE mkdir.
# D011-87: E9 reuses that same E7 32k pin (duration axis on 32k; epochs=4 is a trainer-spec only).
# D011-88: E9 seed 2 uses that same pin; the block already applies for any E9 seed.
if [ "$ARM" = E7 ] || [ "$ARM" = E9 ]; then
  PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db
  POOL=~/c27_data/train_render/d80_e7_c27gen/s6_c27gen_pool_ext8000.jsonl
  POOL_SHA=0a1628ea900b7f4b32a1e981590cabb11334e8f76c0a081c30077ab7f2771048
  MIX_SHA=37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927
  MIX=~/c27_data/train_render/d80_e7_c27gen/train_render_trace_v1_E7mix.jsonl
  DATA_SHA=$(sha256sum "$DATA" | awk '{print $1}')
  [ "$DATA_SHA" = "$PARENT_SHA" ] || { echo "REFUSE: E7 --data sha $DATA_SHA != parent $PARENT_SHA" >&2; exit 6; }
  [ -f "$POOL" ] || { echo "REFUSE: E7 pool missing: $POOL" >&2; exit 6; }
  POOL_GOT=$(sha256sum "$POOL" | awk '{print $1}')
  [ "$POOL_GOT" = "$POOL_SHA" ] || { echo "REFUSE: E7 pool sha $POOL_GOT != $POOL_SHA" >&2; exit 6; }
  [ -f "$MIX" ] || { echo "REFUSE: E7 mix missing: $MIX" >&2; exit 6; }
  MIX_GOT=$(sha256sum "$MIX" | awk '{print $1}')
  [ "$MIX_GOT" = "$MIX_SHA" ] || { echo "REFUSE: E7 mix sha $MIX_GOT != $MIX_SHA" >&2; exit 6; }
  if [ -n "${C27_SYNTHETIC_DATA:-}" ] && [ "${C27_SYNTHETIC_DATA}" != "$POOL" ]; then
    echo "REFUSE: C27_SYNTHETIC_DATA already set to a different path" >&2; exit 6
  fi
  if [ -n "${C27_S6_MIX_SHA256:-}" ] && [ "${C27_S6_MIX_SHA256}" != "$MIX_SHA" ]; then
    echo "REFUSE: C27_S6_MIX_SHA256 already set to a different sha" >&2; exit 6
  fi
fi
mkdir -p "$OUT"
nvidia-smi > "$OUT/nvidia_smi_prelaunch.txt"
{ echo "head $(git -C "$REPO" rev-parse HEAD) receipt $RECEIPT_SHA h1render_dir $C27_H1RENDER_DIR"; git -C "$REPO" diff --name-only "$RECEIPT_SHA" HEAD; } > "$OUT/launch_git.txt"
echo "arm=$ARM seed=$SEED data=$DATA gate=$GATE_DIR uuid=$GPU_UUID cap=${CAP_GB}GB out=$OUT" | tee "$OUT/launch.txt"
# D011-75/76: S6-family mix pin (S6 and exploratory E1 only; does not affect R0/RT/S3/S5).
# --data must be the parent real render; swap+trace_v1 rewrite happen in train_real after plan-G2.
# Explicit --max_len 24576 (G3 cap). E1 changes only lr (2e-4); mix pins are identical.
EXTRA_ARGS=()
if [ "$ARM" = S6 ] || [ "$ARM" = E1 ]; then
  POOL=~/c27_data/train_render/d74_s6_c27gen/s6_c27gen_pool.jsonl
  POOL_SHA=f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8
  MIX_SHA=516aea3dd5a1284c499fc0ea13b7d4e7cbc859680df1ad8f9d77b785d6c82c5b
  PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db
  export C27_SYNTHETIC_DATA="$POOL"
  export C27_S6_MIX_SHA256="$MIX_SHA"
  EXTRA_ARGS=(--max_len 24576)
  echo "s6_pin pool=$POOL pool_sha=$POOL_SHA mix_sha=$MIX_SHA parent_sha=$PARENT_SHA max_len=24576" | tee -a "$OUT/launch.txt"
fi
if [ "$ARM" = E2 ]; then
  POOL=~/c27_data/train_render/d74_s6_c27gen/s6_c27gen_pool.jsonl
  POOL_SHA=f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8
  MIX_SHA=4a070e1b6264e2011f874b21e98944edf7c608300a168c23fff2e1648178a3f3
  PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db
  export C27_SYNTHETIC_DATA="$POOL"
  export C27_S6_MIX_SHA256="$MIX_SHA"
  EXTRA_ARGS=(--max_len 24576)
  echo "e2_pin pool=$POOL pool_sha=$POOL_SHA mix_sha=$MIX_SHA parent_sha=$PARENT_SHA max_len=24576 n=8000" | tee -a "$OUT/launch.txt"
fi
if [ "$ARM" = E6 ] || [ "$ARM" = E4 ] || [ "$ARM" = E8 ] || [ "$ARM" = E5 ]; then
  POOL=~/c27_data/train_render/d78_e6_c27gen/s6_c27gen_pool_ext4000.jsonl
  POOL_SHA=7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab
  MIX_SHA=24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd
  PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db
  export C27_SYNTHETIC_DATA="$POOL"
  export C27_S6_MIX_SHA256="$MIX_SHA"
  EXTRA_ARGS=(--max_len 24576)
  if [ "$ARM" = E4 ]; then
    echo "e4_pin pool=$POOL pool_sha=$POOL_SHA mix_sha=$MIX_SHA parent_sha=$PARENT_SHA max_len=24576 n=16000 epochs=4" | tee -a "$OUT/launch.txt"
  elif [ "$ARM" = E8 ]; then
    echo "e8_pin pool=$POOL pool_sha=$POOL_SHA mix_sha=$MIX_SHA parent_sha=$PARENT_SHA max_len=24576 n=16000 epochs=6" | tee -a "$OUT/launch.txt"
  elif [ "$ARM" = E5 ]; then
    echo "e5_pin pool=$POOL pool_sha=$POOL_SHA mix_sha=$MIX_SHA parent_sha=$PARENT_SHA max_len=24576 n=16000 epochs=4 lora_r=64 lora_alpha=64" | tee -a "$OUT/launch.txt"
  else
    echo "e6_pin pool=$POOL pool_sha=$POOL_SHA mix_sha=$MIX_SHA parent_sha=$PARENT_SHA max_len=24576 n=16000" | tee -a "$OUT/launch.txt"
  fi
fi
if [ "$ARM" = E7 ] || [ "$ARM" = E9 ]; then
  POOL=~/c27_data/train_render/d80_e7_c27gen/s6_c27gen_pool_ext8000.jsonl
  POOL_SHA=0a1628ea900b7f4b32a1e981590cabb11334e8f76c0a081c30077ab7f2771048
  MIX_SHA=37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927
  PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db
  export C27_SYNTHETIC_DATA="$POOL"
  export C27_S6_MIX_SHA256="$MIX_SHA"
  EXTRA_ARGS=(--max_len 24576)
  if [ "$ARM" = E9 ]; then
    echo "e9_pin pool=$POOL pool_sha=$POOL_SHA mix_sha=$MIX_SHA parent_sha=$PARENT_SHA max_len=24576 n=32000 epochs=4" | tee -a "$OUT/launch.txt"
  else
    echo "e7_pin pool=$POOL pool_sha=$POOL_SHA mix_sha=$MIX_SHA parent_sha=$PARENT_SHA max_len=24576 n=32000" | tee -a "$OUT/launch.txt"
  fi
fi
if [ -f "$P/venv/bin/activate" ]; then
  # shellcheck source=/dev/null
  . "$P/venv/bin/activate"
fi
setsid nohup python "$SCRIPT_DIR/train_real.py" \
  --arm "$ARM" --seed "$SEED" --data "$DATA" --gate-dir "$GATE_DIR" \
  --gpu_uuid "$GPU_UUID" --cap_gb "$CAP_GB" --out "$OUT" "${SMOKE_ARGS[@]}" ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"} \
  > "$OUT/train.log" 2>&1 < /dev/null &
echo "pid $!" | tee -a "$OUT/launch.txt"
