#!/bin/bash
# D011-33: run11_v4seed.sh variant for overlapping with run 13: verify4 PYTHONHASHSEED=1 (suffix seed1) starts as soon as run 13's
# det5 is done (trainside_filter.json present); the comparison waits until run 13's own seed-0 verify4 result exists (atomic
# os.replace), or aborts if the chain writes $C27_CHAIN_ABORT, or fails after 48 h. Engine, args and compare are unchanged.
set -u
RD="$1"; PY=~/c27_data/venv-data/bin/python
SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json
UP=${C27_G2_UNITS:?D011-29: set C27_G2_UNITS (rebuilt units.jsonl) and C27_G2_UNITS_SHA256}
[ -n "${C27_G2_UNITS_SHA256:-}" ] || { echo "G2V5_FAIL preflight: C27_G2_UNITS_SHA256 unset (D011-29 units binding)"; exit 1; }
_ush=$(sha256sum < "$UP" | cut -c1-64); [ "$_ush" = "$C27_G2_UNITS_SHA256" ] || { echo "G2V5_FAIL preflight: units sha256 mismatch (D011-29)"; exit 1; }
if [ -n "${C27_G2_EXCLUDE:-}" ]; then
  [ -n "${C27_G2_EXCLUDE_SHA256:-}" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE set but C27_G2_EXCLUDE_SHA256 unset"; exit 1; }
  [ -f "$C27_G2_EXCLUDE" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE file missing"; exit 1; }
  _exsh=$(sha256sum < "$C27_G2_EXCLUDE" | cut -c1-64); [ "$_exsh" = "$C27_G2_EXCLUDE_SHA256" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE sha256 mismatch"; exit 1; }
fi
cd ~/c27_ops/g2 || exit 1
[ -f "$RD/trainside_filter.json" ] || { echo "V4SEED_FAIL no trainside_filter.json"; exit 1; }
echo "start $(date +%H:%M:%S) rd=$RD"
PYTHONHASHSEED=1 G2V4_OUTSUFFIX=seed1 $PY -u g2_verify4.py "$SF" "$TP" "$UP" "$RD"; e=$?; echo "verify4_seed1 exit=$e $(date +%H:%M:%S)"
W0=$(date +%s)
while [ ! -f "$RD/g2_verify_result.json" ] || [ ! -f "$RD/keyhash_verify.jsonl" ]; do
  if [ -n "${C27_CHAIN_ABORT:-}" ] && [ -f "$C27_CHAIN_ABORT" ]; then echo "V4SEED_ABORT chain abort $(date +%H:%M:%S)"; exit 3; fi
  if [ $(( $(date +%s) - W0 )) -gt ${C27_V4SEED_MAX_WAIT_S:-172800} ]; then echo "V4SEED_FAIL seed-0 verify4 result not present after max wait"; exit 3; fi
  sleep ${C27_V4SEED_POLL_S:-60}
done
echo "seed0 verify4 result present $(date +%H:%M:%S)"
$PY - "$RD" <<'PYEOF'
import json, sys, hashlib, os
rd = sys.argv[1]
sh = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
a, b = os.path.join(rd, "keyhash_verify.jsonl"), os.path.join(rd, "keyhash_verifyseed1.jsonl")
va, vb = json.load(open(os.path.join(rd, "g2_verify_result.json"))), json.load(open(os.path.join(rd, "g2_verify_resultseed1.json")))
r = {"keyhash_verify_sha256": [sh(a), sh(b)], "byte_identical": sh(a) == sh(b), "counts_equal": va["counts"] == vb["counts"],
     "counts_diff": {k: [va["counts"].get(k), vb["counts"].get(k)] for k in sorted(set(va["counts"]) | set(vb["counts"])) if va["counts"].get(k) != vb["counts"].get(k)},
     "python_version": sys.version.split()[0]}
json.dump(r, open(os.path.join(rd, "v4seed_cmp.json"), "w"), indent=1, sort_keys=True); print("V4SEED_CMP", json.dumps(r, sort_keys=True))
PYEOF
echo RUN11_V4SEED_FINISHED
