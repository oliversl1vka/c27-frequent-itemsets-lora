# D011-90 runner diffs (generated 2026-11-22 22:42 CET)

Only split/path selection changes. Scorer logic, exact-all, generation (base_eval.py) and serving are untouched.

## audit/d050/sapa/dev_dryrun.py -> audit/d090/test_extract.py
```diff
--- audit/d050/sapa/dev_dryrun.py	2026-11-16 11:40:45.498612557 +0100
+++ audit/d090/test_extract.py	2026-11-22 22:31:57.559192184 +0100
@@ -1,15 +1,16 @@
-"""D011-63 DEV dry-run of SAP-A primary analysis. Aggregates only; never prints gold or answers.
+"""D011-90 TEST fork of audit/d050/sapa/dev_dryrun.py (D011-63). Aggregates only; never prints gold or answers.
 
-Extract mode (Hub): read a lawful DEV cases file + base_eval raw dir, write a score table
-(per-case means at each rung + cell labels). Analyze mode: run H1, floor/ceiling, cell weights.
-H2 against a fine-tuned adapter is a separate call after that adapter's eval completes.
+Only the split/path selection differs from the DEV file: the DEV TEST-path guard is replaced by a guard that
+REQUIRES a TEST eval location and refuses every DEV/P1 location, and the case key falls back to the sampler's
+`sha256` field because TEST cases (vault test_sample.py output) carry no `case_id`. Extraction, exact-all and the
+analysis helpers are byte-identical to the DEV file. Runs inside the vault score-test job, never on the Hub.
 """
 from __future__ import annotations
 
 import argparse, hashlib, json, os, re, sys
 
 HERE = os.path.abspath(os.path.dirname(__file__))
-REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
+REPO = os.path.abspath(os.path.join(HERE, "..", ".."))  # D011-90: file lives one level higher (audit/d090)
 sys.path.insert(0, os.path.join(REPO, "src", "sapa"))
 sys.path.insert(0, os.path.join(REPO, "src"))
 
@@ -23,17 +24,14 @@
 
 
 def refuse_test_path(path, role):
-    """Refuse TEST-looking paths. Called from extract() (not only main)."""
+    """D011-90: inverse of the DEV guard. Require a TEST eval location; refuse DEV/P1 locations."""
     real = os.path.realpath(path)
     low = real.lower().replace("\\", "/")
-    tokens = [tok for tok in re.split(r"[^a-z0-9]+", low) if tok]
-    if any(tok in REFUSE_LABEL_TOKS for tok in tokens):
-        raise SystemExit(f"REFUSE: path looks like TEST ({path} -> {real})")
     comps = set(low.split("/"))
-    if role == "cases" and not (comps & {"p1_eval", "dev_eval"}):
-        raise SystemExit(f"REFUSE: cases path is not a known DEV/P1 location ({path})")
-    if role == "raw" and not (comps & {"base_eval", "ft_eval"}):
-        raise SystemExit(f"REFUSE: raw path is not a known DEV eval location ({path})")
+    if comps & {"p1_eval", "dev_eval", "base_eval", "ft_eval"}:
+        raise SystemExit(f"REFUSE: path is a DEV/P1 location, not TEST ({path})")
+    if "test_eval" not in comps:
+        raise SystemExit(f"REFUSE: {role} path is not under a test_eval directory ({path})")
 
 
 def draw_list(draws, draw_index=None):
@@ -97,7 +95,7 @@
     extra_draw_files = 0
     id_keys = []
     for c in cases:
-        key = sha16(c["case_id"])
+        key = sha16(c.get("case_id") or c["sha256"])  # D011-90: TEST cases key on sampler sha256
         id_keys.append(key)
         gold = A.gold_set(c["gold"])
         recs = []
```

## audit/d050/trace/d68_ft_eval.sh -> audit/d090/d90_test_eval.sh
```diff
--- audit/d050/trace/d68_ft_eval.sh	2026-11-16 11:40:51.286644486 +0100
+++ audit/d090/d90_test_eval.sh	2026-11-22 22:31:57.559192184 +0100
@@ -1,14 +1,18 @@
 #!/usr/bin/env bash
-# D011-68: parameterized clone of the D011-62/67 FT eval. Args: ADAPTER_RUN DRAW_INDEX [THINK_DIR]. Same cases, B*, merge, serving, lock.
-# Sequential on GPU2 only: merge (parity) -> vLLM :8132 -> base_eval --draw-index -> stop own vLLM. Idempotent/resumable.
-# State: ~/c27_ops/status/FT_EVAL_STATE.json (+ .log). Refuses if another instance or any eval of ours runs.
+# D011-90: TEST fork of audit/d050/trace/d68_ft_eval.sh. Args: ARM DRAW_INDEX (ARM in base|E4_s1|E4_s2; DRAW_INDEX must be 0).
+# Same B*, serving, base_eval and lock as DEV. Differences: cases = worker-decrypted TEST prompts in /dev/shm (no gold),
+# out = private ~/c27_runs/test_eval, n=735, no merge (merged E4 weights must already exist), base arm serves the base snapshot,
+# no think capture. Idempotent/resumable. State: ~/c27_ops/status/TEST_EVAL_STATE.json (+ .log).
 set -uo pipefail
 exec 9>~/c27_ops/status/ft_eval.lock; flock -n 9 || { echo "REFUSE: orchestrator already running"; exit 2; }
 CO=~/c27_ops/d50/co2; GATE=~/c27_data/h1render/d50; P=~/c27_pilot; PORT=8132
 UUID=GPU-25d67594-bd8b-e300-d3e1-2f603942aad9
 M=$P/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a
-CASES=~/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl; ST=~/c27_ops/status/FT_EVAL_STATE.json; LG=~/c27_ops/d68/FT_EVAL_D68.log
-A1=${1:?adapter run}; DI=${2:?draw index}; THINK=${3:-}; declare -A AD=([1]=$A1)
+CASES=/dev/shm/c27_test/test_eval/test_prompts.jsonl; ST=~/c27_ops/status/TEST_EVAL_STATE.json; LG=~/c27_ops/d90/TEST_EVAL_D90.log
+ARM=${1:?arm}; DI=${2:?draw index}; THINK=; [ "$DI" = 0 ] || { echo "REFUSE: draw-index must be 0"; exit 2; }
+declare -A RUN=([E4_s1]=E4_s1_20261112_143748 [E4_s2]=E4_s2_20261116_060321 [base]=base); A1=${RUN[$ARM]:?REFUSE unknown arm}; declare -A AD=([1]=$A1)
+[ -s "$CASES" ] && [ "$(stat -c %a "$CASES")" = 600 ] || { echo "REFUSE: TEST prompts missing or not mode 600"; exit 2; }
+umask 077; mkdir -p ~/c27_runs/test_eval; chmod 700 ~/c27_runs/test_eval
 st(){ printf '{"t":"%s","adapter":"%s","phase":"%s","detail":"%s","pid":%d}\n' "$(date -Is)" "$1" "$2" "$3" $$ > $ST.tmp && mv $ST.tmp $ST; echo "$(date -Is) $1 $2 $3" >> $LG; }
 gpuused(){ nvidia-smi --query-gpu=uuid,memory.used --format=csv,noheader,nounits | awk -F', ' -v u=$UUID '$1==u{print $2}'; }
 stopv(){ for p in $(pgrep -u "$USER" -f "[v]llm serve .*--port $PORT"); do kill -TERM $p; done; for i in $(seq 1 24); do pgrep -u "$USER" -f "[v]llm serve .*--port $PORT" >/dev/null || return 0; sleep 5; done; return 1; }
@@ -16,16 +20,10 @@
 export C27_MODEL_PATH=$M C27_H1RENDER_DIR=$CO/src/h1render HF_HUB_OFFLINE=1 HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_DISABLE_IMPLICIT_TOKEN=1
 unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
 for k in 1; do
-  A=${AD[$k]}; OUT=~/c27_runs/ft_eval/${A}_B32768; MG=~/c27_runs/merged/$A
-  if [ -s $OUT/summary.json ] && python3 -c "import json,sys;s=json.load(open('$OUT/summary.json'));sys.exit(0 if s.get('n_missing')==0 and s.get('n_expected')==193 else 1)"; then st $A done "complete"; continue; fi
+  A=${AD[$k]}; OUT=~/c27_runs/test_eval/${A}_B32768; MG=~/c27_runs/merged/$A; [ "$A" = base ] && MG=$M
+  if [ -s $OUT/summary.json ] && python3 -c "import json,sys;s=json.load(open('$OUT/summary.json'));sys.exit(0 if s.get('n_missing')==0 and s.get('n_expected')==735 else 1)"; then st $A done "complete"; continue; fi
   pgrep -u "$USER" -f "[b]ase_eval.py|[t]rain_real.py|[p]ilot_train.py" >/dev/null && { st $A blocked "own eval/train running"; exit 3; }
-  if [ ! -s $MG/config.json ]; then
-    pgrep -u "$USER" -f "[v]llm serve .*--port $PORT" >/dev/null && stopv
-    U=$(gpuused); [ "${U:-99999}" -le 1500 ] || { st $A blocked "GPU2 ${U}MiB in use (foreign?)"; exit 4; }
-    st $A merging "$MG"; mkdir -p ~/c27_runs/merged
-    CUDA_VISIBLE_DEVICES=$UUID $P/venv/bin/python $CO/src/pstack/merge_parity.py --adapter ~/c27_runs/real/$A/adapter \
-      --inp ~/c27_runs/pstack/parity_vllm_base8.json --out $MG --tag ft_$A > ~/c27_runs/merged/$A.merge.log 2>&1 || { st $A failed "merge rc!=0"; exit 5; }
-  fi
+  [ -s $MG/config.json ] || { st $A failed "no merged weights (TEST never merges)"; exit 5; }
   if ! curl -sf -m5 http://127.0.0.1:$PORT/v1/models | grep -q "$MG"; then
     pgrep -u "$USER" -f "[v]llm serve .*--port $PORT" >/dev/null && stopv
     U=$(gpuused); [ "${U:-99999}" -le 1500 ] || { st $A blocked "GPU2 ${U}MiB in use before serve"; exit 4; }
@@ -39,4 +37,4 @@
   if [ $rc -ne 0 ]; then st $A failed "base_eval rc=$rc (see $OUT/errors.jsonl); resumable"; stopv; exit 7; fi
   stopv; st $A done "complete"
 done
-st ALL done "$A1 DEV outputs at 32768 complete (draw $DI)"
+st ALL done "$A1 TEST outputs at 32768 complete (draw $DI)"
```
