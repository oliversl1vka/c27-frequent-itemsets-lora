#!/bin/bash
# D010 BB-1 continuation of final_bundle.sh after build_bundle.py: cap stored open rows -> expected composition -> package.
# Usage (Hub): final_bundle_rest.sh RECIPIENT_FILE QUOTAS_JSON     log ~/c27_ops/final.out
set -euo pipefail
R=$1; Q=$2; P=~/c27_data/venv-data/bin/python; F=~/c27_data/final
cd ~/c27_ops/sampler
$P src/sampler/cap_units.py $F/bundle 2000
$P src/sampler/expected_composition.py $F/split_families.json $F/split_thresholds.json $F/bundle/units.jsonl "$Q" 1000 $F/expected_composition.json
bash src/sampler/package_bundle.sh $F/bundle "$R"
echo FINAL_PATH_DONE
