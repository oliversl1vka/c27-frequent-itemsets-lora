#!/bin/bash
# D011-26 / Sonnet q4 item 1+10: repeat verify4 on run 11's rundir with PYTHONHASHSEED=1 into suffixed outputs; compare with the seed-0 pass.
set -u
RD="$1"; PY=~/c27_data/venv-data/bin/python
SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json
UP=${C27_G2_UNITS:?D011-29: set C27_G2_UNITS (rebuilt units.jsonl) and C27_G2_UNITS_SHA256}
[ -n "${C27_G2_UNITS_SHA256:-}" ] || { echo "G2V5_FAIL preflight: C27_G2_UNITS_SHA256 unset (D011-29 units binding)"; exit 1; }
_ush=$(sha256sum < "$UP" | cut -c1-64); [ "$_ush" = "$C27_G2_UNITS_SHA256" ] || { echo "G2V5_FAIL preflight: units sha256 mismatch (D011-29)"; exit 1; }
cd ~/c27_ops/g2 || exit 1
echo "start $(date +%H:%M:%S) rd=$RD"
PYTHONHASHSEED=1 G2V4_OUTSUFFIX=seed1 $PY -u g2_verify4.py "$SF" "$TP" "$UP" "$RD"; e=$?; echo "verify4_seed1 exit=$e $(date +%H:%M:%S)"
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
