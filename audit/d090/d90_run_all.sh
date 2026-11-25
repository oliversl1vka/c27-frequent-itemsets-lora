#!/usr/bin/env bash
# D011-90 Hub TEST worker step 2: base -> E4_s1 -> E4_s2, one job at a time on GPU2 (d90_test_eval.sh), draw 0, B*=32768.
# Start detached: setsid nohup bash ~/c27_ops/d90/d90_run_all.sh > ~/c27_ops/d90/run_all.log 2>&1 < /dev/null &
# Infra crash before scores (vLLM/HTTP/OOM/Hub cull; not a content-dependent choice): re-run this script unchanged; base_eval
# resumes only missing items with the identical config. At most 2 resumes per arm; every resume is logged in the RUNLOG.
set -uo pipefail
CO=~/c27_ops/d50/co2; D=~/c27_ops/d90; mkdir -p $D
exec 7>$D/run_all.lock; flock -n 7 || { echo "REFUSE: run_all already running"; exit 2; }
pin(){ echo "$1  $2" | sha256sum -c --quiet - || { echo "REFUSE: pin mismatch $2"; exit 4; }; }
pin 367cf427e0c0fac0daf59e942e42dc3100bf72c01218f376abc3f50fd5b57521 $D/d90_test_eval.sh
pin 55764b031c3009e2bccb6a293b96a28d43c4e2112cefa6df8e0b1359fd5965de $CO/src/pstack/base_eval.py
pin 8218da6a9f2cd35ef9b4d9ae18dfdbf9250066d559fdefe62d741b32462e481a $CO/hub/launch_vllm_gpub_base.sh
pin 6d2ccb0a3eaeee9a0194242d1091b0c0476bb717b323ad8227077a157bcd4eff $CO/src/c27/gen.py
weights(){ sed "s#  ~/#  $HOME/#" $D/model_hashes.txt | sha256sum -c --quiet - || { echo "REFUSE: weights/config hash mismatch ($1)"; exit 4; }; echo "$(date -Is) weights+configs verified ($1)"; }
weights start
for arm in base E4_s1 E4_s2; do
  echo "$(date -Is) START $arm"
  bash $D/d90_test_eval.sh $arm 0; rc=$?
  echo "$(date -Is) END $arm rc=$rc"
  [ $rc -eq 0 ] || { echo "$(date -Is) STOP (rc=$rc); not continuing"; exit $rc; }
done
weights end
echo "$(date -Is) ALL_ARMS_DONE"
