#!/bin/bash
# D011-32: heavy re-prescan of taxi 1e6117aa1802, cba6cf72b7a5 and b119fbb6c9e9 on the D011-32 stage (g2_stage32: oversize
# 8 h / 384 GiB, big pool 1). Engines run sequentially, one record at a time (nothing else of ours concurrently). Started by the chain.
# Usage: prescan_heavy32.sh OUTDIR
set -u
OUT=${1:?OUTDIR}
CODE=~/c27_ops/g2_stage32; IDS=1e6117aa1802,cba6cf72b7a5,b119fbb6c9e9
PY=~/c27_data/venv-data/bin/python; SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json; UP=~/c27_data/final/bundle/units.jsonl
mkdir -m 700 -p $OUT; cd $CODE || exit 1
export PYTHONHASHSEED=0
echo "start $(date +%H:%M:%S) out=$OUT sha16 det5=$(sha256sum g2_det5.py|cut -c1-16) v4=$(sha256sum g2_verify4.py|cut -c1-16) rg=$(sha256sum g2_readers_g2.py|cut -c1-16) ps=$(sha256sum g2_prescan.py|cut -c1-16)"
$PY -u g2_prescan.py --engine det5 --sf $SF --tp $TP --up $UP --out $OUT/det5 --workers 1 --include-oversize --only $IDS > $OUT/det5.log 2>&1; e1=$?
echo "det5 exit=$e1 $(date +%H:%M:%S)"
G2V4_OUTSUFFIX=prescan $PY -u g2_prescan.py --engine verify4 --sf $SF --tp $TP --up $UP --out $OUT/v4 --workers 1 --include-oversize --only $IDS > $OUT/v4.log 2>&1; e2=$?
echo "v4 exit=$e2 $(date +%H:%M:%S)"
$PY g2_prescan.py --merge $OUT/det5 $OUT/v4 --out $OUT/merged.json
echo "PRESCAN_DONE $(date +%H:%M:%S)"
