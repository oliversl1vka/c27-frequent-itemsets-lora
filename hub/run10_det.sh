#!/bin/bash
set -u
PY=~/c27_data/venv-data/bin/python
SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json; UP=~/c27_data/final/bundle/units.jsonl
RD10=~/c27_data/g2/run10_det_$(date +%Y%m%d_%H%M%S)
mkdir -p "$RD10"; echo "start $(date +%H:%M:%S) rundir=$RD10"
cd ~/c27_ops/g2
$PY -u g2_det5.py "$SF" "$TP" "$UP" "$RD10"
echo "det5 exit=$? $(date +%H:%M:%S)"
echo RUN10_FINISHED
