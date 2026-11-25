#!/bin/bash
# G2 v4: det4 then verify3 in a fresh run dir; PASS marker only if both exit 0 AND both flags read back as 1 with matching nonce/filter sha.
cd ~/c27_ops/g2 || exit 1
PY=~/c27_data/venv-data/bin/python; SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json; UP=~/c27_data/final/bundle/units.jsonl
RD=~/c27_data/g2/run_$(date +%Y%m%d_%H%M%S); echo "start $(date +%H:%M:%S) rundir=$RD"
$PY -u g2_det4.py $SF $TP $UP $RD; e1=$?; echo "det4 exit=$e1 $(date +%H:%M:%S)"
[ -f $RD/trainside_filter.json ] || { echo "G2V4_FAIL no filter"; exit 1; }
$PY -u g2_verify3.py $SF $TP $UP $RD; e2=$?; echo "verify3 exit=$e2 $(date +%H:%M:%S)"
$PY - "$RD" <<'PYEOF'
import json, sys, hashlib
rd = sys.argv[1]; d = json.load(open(f"{rd}/g2_det_result.json")); v = json.load(open(f"{rd}/g2_verify_result.json"))
fs = hashlib.sha256(open(f"{rd}/trainside_filter.json", "rb").read()).hexdigest()
ok = d["counts"]["G2_DET_STOPS_ZERO"] == 1 and v["counts"]["G2_VERIFY_ZERO"] == 1 and d["nonce"] == v["nonce"] and d["filter_sha256"] == v["filter_sha256"] == fs
print("G2V4_FLAGS", "PASS" if ok else "FAIL")
if ok:
    import os
    with open(f"{rd}/G2V4_DET_VERIFY_PASS", "w") as f: f.write(d["nonce"] + "\n"); f.flush(); os.fsync(f.fileno())
PYEOF
if [ $e1 -eq 0 ] && [ $e2 -eq 0 ] && [ -f $RD/G2V4_DET_VERIFY_PASS ]; then echo "G2V4_DONE_PASS $RD"; exit 0; else echo "G2V4_DONE_FAIL $RD"; exit 1; fi
