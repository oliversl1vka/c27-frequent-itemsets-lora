#!/bin/bash
# PROVISIONAL dry-runs against run 6 (counts only; writes only ~/c27_dryrun/*). No GPU/vLLM/HF.
RD=~/c27_data/g2/run_20261027_164156; PY=~/c27_data/venv-data/bin/python; O=~/c27_ops/dry6.log
NW=~/c27_ops/dry6_nowrite_probe
rm -rf $NW
{ echo "start $(date +%H:%M:%S)"
  bash ~/c27_ops/run_pcad_v5.sh $RD --provisional-dryrun; echo "pcad_rc=$?"
  $PY ~/c27_ops/h1render/h1render_prep.py ~/c27_data/final/bundle/units.jsonl ~/c27_data/final/split_families.json ~/c27_data/vaultart/train_pilot_assigned.json ~/c27_data/vaultart/dev_assigned.json $RD $NW --provisional-dryrun; echo "h1_rc=$?"
  [ -e $NW ] && echo "OUTDIR_WRITTEN" || echo "outdir_untouched"
  ls -d ~/c27_dryrun/*_$(date +%Y%m%d)_* 2>/dev/null | tail -2
  # refusal check: real mode must refuse without G2_CONSENSUS_PASS
  bash ~/c27_ops/run_pcad_v5.sh $RD; echo "pcad_real_rc=$?"
  $PY ~/c27_ops/h1render/h1render_prep.py ~/c27_data/final/bundle/units.jsonl ~/c27_data/final/split_families.json ~/c27_data/vaultart/train_pilot_assigned.json ~/c27_data/vaultart/dev_assigned.json $RD $NW; echo "h1_real_rc=$?"; [ -e $NW ] && echo "OUTDIR_WRITTEN_REAL" || echo "outdir_untouched_real"
  echo "end $(date +%H:%M:%S)"; } > $O 2>&1
