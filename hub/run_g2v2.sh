#!/bin/bash
cd ~/c27_ops/g2 || exit 1
PY=~/c27_data/venv-data/bin/python; SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json
echo "start $(date +%H:%M:%S)"
$PY -u g2_det2.py $SF $TP ~/c27_data/g2 || { echo "DET2_FAIL $?"; exit 1; }
echo "det2 done $(date +%H:%M:%S)"
$PY -u g2_verify.py $SF $TP ~/c27_data/g2 || { echo "VERIFY_FAIL $?"; exit 1; }
echo "G2V2_DONE $(date +%H:%M:%S)"
