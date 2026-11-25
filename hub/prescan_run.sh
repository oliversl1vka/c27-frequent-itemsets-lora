#!/bin/bash
# D011-27 reader-coverage pre-scan: det5 and verify4 engines in parallel over all open HOLD+TRAIN records (oversize deferred), then merge.
# usage: prescan_run.sh <codedir under ~/c27_ops> <tag> [workers] [extra prescan args, e.g. "--include-oversize --only id12,.."]
set -u
CODE=~/c27_ops/$1; TAG=$2; W=${3:-48}; EXTRA=${4:-}
PY=~/c27_data/venv-data/bin/python; SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json; UP=~/c27_data/final/bundle/units.jsonl
OUT=~/c27_data/g2/prescan_${TAG}_$(date +%Y%m%d_%H%M%S); mkdir -m 700 -p $OUT
cd $CODE || exit 1
export PYTHONHASHSEED=0
echo "start $(date +%H:%M:%S) out=$OUT code=$CODE sha16 det5=$(sha256sum g2_det5.py|cut -c1-16) v4=$(sha256sum g2_verify4.py|cut -c1-16) rg=$(sha256sum g2_readers_g2.py|cut -c1-16)"
$PY -u g2_prescan.py --engine det5 --sf $SF --tp $TP --up $UP --out $OUT/det5 --workers $W $EXTRA > $OUT/det5.log 2>&1 &
p1=$!
G2V4_OUTSUFFIX=prescan $PY -u g2_prescan.py --engine verify4 --sf $SF --tp $TP --up $UP --out $OUT/v4 --workers $W $EXTRA > $OUT/v4.log 2>&1 &
p2=$!
wait $p1; e1=$?; wait $p2; e2=$?
echo "det5 exit=$e1 v4 exit=$e2 $(date +%H:%M:%S)"
$PY g2_prescan.py --merge $OUT/det5 $OUT/v4 --out $OUT/merged.json
echo "PRESCAN_DONE $(date +%H:%M:%S)"
