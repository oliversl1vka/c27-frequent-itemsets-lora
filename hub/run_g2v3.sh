#!/bin/bash
# G2 v3: det3 then verify2 in a fresh run dir; PASS marker only if both exit 0 AND both flags read back as 1 with matching nonce/filter sha.
cd ~/c27_ops/g2 || exit 1
PY=~/c27_data/venv-data/bin/python; SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json; UP=~/c27_data/final/bundle/units.jsonl
RD=~/c27_data/g2/run_$(date +%Y%m%d_%H%M%S); echo "start $(date +%H:%M:%S) rundir=$RD"
$PY -u g2_det3.py $SF $TP $UP $RD; e1=$?; echo "det3 exit=$e1 $(date +%H:%M:%S)"
[ -f $RD/trainside_filter.json ] || { echo "G2V3_FAIL no filter"; exit 1; }
$PY -u g2_verify2.py $SF $TP $UP $RD; e2=$?; echo "verify2 exit=$e2 $(date +%H:%M:%S)"
$PY - "$RD" <<'PYEOF'
import json, sys, hashlib
rd = sys.argv[1]; d = json.load(open(f"{rd}/g2_det_result.json")); v = json.load(open(f"{rd}/g2_verify_result.json"))
fs = hashlib.sha256(open(f"{rd}/trainside_filter.json", "rb").read()).hexdigest()
ok = d["counts"]["G2_DET_STOPS_ZERO"] == 1 and v["counts"]["G2_VERIFY_ZERO"] == 1 and d["nonce"] == v["nonce"] and d["filter_sha256"] == v["filter_sha256"] == fs
print("G2V3_FLAGS", "PASS" if ok else "FAIL")
if ok: open(f"{rd}/G2V3_DET_VERIFY_PASS", "w").write(d["nonce"] + "\n")
PYEOF
[ $e1 -eq 0 ] && [ $e2 -eq 0 ] && [ -f $RD/G2V3_DET_VERIFY_PASS ] && echo "G2V3_DONE_PASS $RD" || echo "G2V3_DONE_FAIL $RD"
