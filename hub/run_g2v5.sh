#!/bin/bash
# G2 v5: det5 then verify4 in a fresh run dir; provisional marker only if both exit 0 AND flags OK (G2_CONSENSUS_PASS is separate).
# C27-G2-16: resolve our own path BEFORE any cd (a relative $0 resolved after cd pointed into g2/ and failed the marker step).
SCRIPT=$(readlink -f "$0" 2>/dev/null || realpath "$0")
cd ~/c27_ops/g2 || exit 1
# Preflight (fail fast, before hours of det5/verify4): everything the marker step hashes must exist now.
for fn in "$SCRIPT" g2_det5.py g2_det4.py g2_det3.py g2_verify4.py g2_verify3.py g2_verify2.py g2_prep_det.py g2_readers_g2.py canon_memo.py sig.py; do
  [ -f "$fn" ] || { echo "G2V5_FAIL preflight: missing $fn"; exit 1; }
done
PY=~/c27_data/venv-data/bin/python; SF=~/c27_data/final/split_families.json; TP=~/c27_data/vaultart/train_pilot_assigned.json
UP=${C27_G2_UNITS:?D011-29: set C27_G2_UNITS (rebuilt units.jsonl) and C27_G2_UNITS_SHA256}
[ -n "${C27_G2_UNITS_SHA256:-}" ] || { echo "G2V5_FAIL preflight: C27_G2_UNITS_SHA256 unset (D011-29 units binding)"; exit 1; }
_ush=$(sha256sum < "$UP" | cut -c1-64); [ "$_ush" = "$C27_G2_UNITS_SHA256" ] || { echo "G2V5_FAIL preflight: units sha256 mismatch (D011-29)"; exit 1; }
if [ -n "${C27_G2_EXCLUDE:-}" ]; then
  [ -n "${C27_G2_EXCLUDE_SHA256:-}" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE set but C27_G2_EXCLUDE_SHA256 unset"; exit 1; }
  [ -f "$C27_G2_EXCLUDE" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE file missing"; exit 1; }
  _exsh=$(sha256sum < "$C27_G2_EXCLUDE" | cut -c1-64); [ "$_exsh" = "$C27_G2_EXCLUDE_SHA256" ] || { echo "G2V5_FAIL preflight: C27_G2_EXCLUDE sha256 mismatch"; exit 1; }
fi
RD=~/c27_data/g2/run_$(date +%Y%m%d_%H%M%S); echo "start $(date +%H:%M:%S) rundir=$RD"
export PYTHONHASHSEED=0
$PY -u g2_det5.py $SF $TP $UP $RD; e1=$?; echo "det5 exit=$e1 $(date +%H:%M:%S)"
[ -f $RD/trainside_filter.json ] || { echo "G2V5_FAIL no filter"; exit 1; }
$PY -u g2_verify4.py $SF $TP $UP $RD; e2=$?; echo "verify4 exit=$e2 $(date +%H:%M:%S)"
$PY - "$RD" "$SF" "$TP" "$UP" "$SCRIPT" <<'PYEOF'
import json, sys, hashlib, os
rd, sf, tp, up, run_script = sys.argv[1:6]
py_ver = sys.version.split()[0]
py_hashseed = os.environ.get("PYTHONHASHSEED", "")
d = json.load(open(f"{rd}/g2_det_result.json")); v = json.load(open(f"{rd}/g2_verify_result.json"))
fs = hashlib.sha256(open(f"{rd}/trainside_filter.json", "rb").read()).hexdigest()
base_ok = (d["counts"]["G2_DET_STOPS_ZERO"] == 1 and v["counts"]["G2_VERIFY_ZERO"] == 1
           and d["nonce"] == v["nonce"] and d["filter_sha256"] == v["filter_sha256"] == fs)
# D011-34: both engines must report the same exclusion; a marker needs the exclusion active (test-only opt-out env)
exc_env_sha = os.environ.get("C27_G2_EXCLUDE_SHA256", "").strip()
if d.get("exclusions") != v.get("exclusions"):
    print("G2V5_FAIL marker: det5/verify4 exclusions differ"); base_ok = False
elif d.get("exclusions") is None and os.environ.get("C27_G2_MARKER_ALLOW_NO_EXCLUDE") != "1":
    print("G2V5_FAIL marker: D011-34 exclusion inactive; no marker"); base_ok = False
elif d.get("exclusions") is not None and d["exclusions"].get("sha256") != exc_env_sha:
    print("G2V5_FAIL marker: exclusion sha differs from env"); base_ok = False
marker_ok = False
if base_ok:
    g2dir = os.getcwd()
    code_files = ["g2_det5.py", "g2_det4.py", "g2_det3.py", "g2_verify4.py", "g2_verify3.py", "g2_verify2.py", "g2_prep_det.py", "g2_readers_g2.py", "canon_memo.py", "sig.py"]
    code_sha = {}
    missing = False
    for fn in code_files:
        p = os.path.join(g2dir, fn)
        if not os.path.isfile(p):
            missing = True
            break
        code_sha[fn] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    if not missing and os.path.isfile(run_script):
        code_sha["run_g2v5.sh"] = hashlib.sha256(open(run_script, "rb").read()).hexdigest()
    else:
        missing = True
    if not missing:
        key_names = ["hold_keys.bin", "hold_tabs.bin", "keyhash_det.jsonl", "keyhash_verify.jsonl"]
        key_sha = {}
        for kn in key_names:
            kp = os.path.join(rd, kn)
            if not os.path.isfile(kp):
                missing = True
                break
            key_sha[kn] = hashlib.sha256(open(kp, "rb").read()).hexdigest()
        if not missing:
            input_sha256 = {
                "split_families.json": hashlib.sha256(open(sf, "rb").read()).hexdigest(),
                "train_pilot_assigned.json": hashlib.sha256(open(tp, "rb").read()).hexdigest(),
                "units.jsonl": hashlib.sha256(open(up, "rb").read()).hexdigest(),
            }
            input_paths = {
                "split_families.json": sf,
                "train_pilot_assigned.json": tp,
                "units.jsonl": up,
            }
            exc_path = os.environ.get("C27_G2_EXCLUDE", "").strip()
            exc_sha = os.environ.get("C27_G2_EXCLUDE_SHA256", "").strip()
            exclusions_families_n = None
            if exc_path and exc_sha:
                input_sha256["exclusions.json"] = exc_sha
                input_paths["exclusions.json"] = os.path.realpath(exc_path)
                try:
                    exclusions_families_n = len(json.load(open(exc_path)).get("families") or [])
                except (OSError, ValueError):
                    exclusions_families_n = None
            record = {
                "kind": "G2V5_DET_VERIFY_OK_PROVISIONAL",
                "nonce": d["nonce"],
                "rundir": os.path.basename(rd),
                "filter_sha256": fs,
                "code_sha256": code_sha,
                "input_sha256": input_sha256,
                "input_paths": input_paths,
                "run_script_path": run_script,
                "python_version": py_ver,
                "pythonhashseed": py_hashseed,
                "key_sha256": key_sha,
                "det_counts_sha256": hashlib.sha256(json.dumps(d["counts"], sort_keys=True).encode()).hexdigest(),
                "verify_counts_sha256": hashlib.sha256(json.dumps(v["counts"], sort_keys=True).encode()).hexdigest(),
            }
            if exclusions_families_n is not None:
                record["exclusions_families_n"] = exclusions_families_n
                record["exclusions_counts"] = {
                    "det5": {k: d["counts"][k] for k in sorted(d["counts"]) if "excluded" in k or k in ("hold_families", "trainside_families")},
                    "verify4": {k: v["counts"][k] for k in sorted(v["counts"]) if "excluded" in k},
                }
            line2 = json.dumps(record, sort_keys=True)
            marker = os.path.join(rd, "G2V5_DET_VERIFY_OK_PROVISIONAL")
            tmp = marker + ".tmp"
            with open(tmp, "w") as f:
                f.write(d["nonce"] + "\n")
                f.write(line2 + "\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, marker)
            os.chmod(marker, 0o600)
            marker_ok = True
print("G2V5_FLAGS", "OK_PROVISIONAL" if marker_ok else "FAIL")
PYEOF
if [ $e1 -eq 0 ] && [ $e2 -eq 0 ] && [ -f $RD/G2V5_DET_VERIFY_OK_PROVISIONAL ]; then echo "G2V5_DONE_OK_PROVISIONAL $RD"; exit 0; else echo "G2V5_DONE_FAIL $RD"; exit 1; fi
