#!/bin/bash
# Continuation after cap_units.py (BB-1 done): parallel expected composition (same per-k computation) -> package.
set -euo pipefail
R=$1; Q=$2; P=~/c27_data/venv-data/bin/python; F=~/c27_data/final
cd ~/c27_ops/sampler
$P src/sampler/expected_composition_par.py $F/split_families.json $F/split_thresholds.json $F/bundle/units.jsonl "$Q" 1000 $F/expected_composition.json 24
bash src/sampler/package_bundle.sh $F/bundle "$R"
echo FINAL_PATH_DONE
