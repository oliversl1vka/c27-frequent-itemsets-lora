#!/bin/bash
# D010 final path (prepared 07:0x CET, NOT run until LC-1 merge is final): split_families -> thresholds -> bundle -> power re-check -> package.
# Usage (Hub): final_bundle.sh LICENCE_MERGED_JSON RECIPIENT_FILE QUOTAS_JSON    Output: ~/c27_data/final/ ; log ~/c27_ops/final.out
set -euo pipefail
LIC=$1; R=$2; Q=$3; P=~/c27_data/venv-data/bin/python; F=~/c27_data/final; mkdir -p $F
$P - "$LIC" <<'Q'   # guard: LC-1 merge must be complete and clean
import json, sys; s = json.load(open(sys.argv[1]))["summary"]
assert "sensitivity" in s, "not an LC-1 merged file"
assert all(v == 0 for v in s["problems"].values()), s["problems"]
assert s["sensitivity"]["reaudit_pending"] == 0, "777 re-audit pending (LC-1d)"
print("guard ok", s["verdicts"])
Q
unset C27_FEAS_ALL_W2   # the licence filter is ON for the real split
cd ~/c27_ops/w2 && $P build_split_families.py pool_open_after_mc.json "$LIC" $F/split_families.json ~/c27_data/bundle_feas/feasible.json
$P size_thresholds_d010.py $F/split_families.json $F/split_thresholds.json $F/sizing_sim.json "$Q" > /dev/null
$P - $F/sizing_sim.json <<'Q'   # PW-7: every source must be feasible at P(short) <= 1 %
import json, sys; sim = json.load(open(sys.argv[1]))["sim"]
bad = [s for s, v in sim.items() if not v.get("feasible")]
print({s: {k: v.get(k) for k in ("eligible", "quota", "p_test", "p_short")} for s, v in sim.items()})
sys.exit(f"SHORT: {bad} -> PW-7 / BK-1, stop" if bad else 0)
Q
cd ~/c27_ops/sampler && $P src/sampler/build_bundle.py $F/split_families.json $F/bundle
$P src/sampler/expected_composition.py $F/split_families.json $F/split_thresholds.json $F/bundle/units.jsonl "$Q" 1000 $F/expected_composition.json
bash src/sampler/package_bundle.sh $F/bundle "$R"
echo FINAL_PATH_DONE
