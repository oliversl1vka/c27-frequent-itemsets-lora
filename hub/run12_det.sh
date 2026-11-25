#!/bin/bash
set -u
PY=~/c27_data/venv-data/bin/python
SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json
UP=${C27_G2_UNITS:?D011-29: set C27_G2_UNITS (rebuilt units.jsonl) and C27_G2_UNITS_SHA256}
[ -n "${C27_G2_UNITS_SHA256:-}" ] || { echo "G2V5_FAIL preflight: C27_G2_UNITS_SHA256 unset (D011-29 units binding)"; exit 1; }
_ush=$(sha256sum < "$UP" | cut -c1-64); [ "$_ush" = "$C27_G2_UNITS_SHA256" ] || { echo "G2V5_FAIL preflight: units sha256 mismatch (D011-29)"; exit 1; }
if [ -n "${C27_G2_EXCLUDE:-}" ]; then
  [ -n "${C27_G2_EXCLUDE_SHA256:-}" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE set but C27_G2_EXCLUDE_SHA256 unset"; exit 1; }
  [ -f "$C27_G2_EXCLUDE" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE file missing"; exit 1; }
  _exsh=$(sha256sum < "$C27_G2_EXCLUDE" | cut -c1-64); [ "$_exsh" = "$C27_G2_EXCLUDE_SHA256" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE sha256 mismatch"; exit 1; }
fi
RD12=~/c27_data/g2/run12_det_$(date +%Y%m%d_%H%M%S)
mkdir -p "$RD12"; echo "start $(date +%H:%M:%S) rundir=$RD12"
cd ~/c27_ops/g2
export PYTHONHASHSEED=1
$PY -u g2_det5.py "$SF" "$TP" "$UP" "$RD12"
echo "det5 exit=$? $(date +%H:%M:%S)"
echo RUN12_FINISHED
