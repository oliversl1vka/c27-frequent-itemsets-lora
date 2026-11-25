"""D095 (23 Nov 2026): export per-case DEV exact-all 0/1 vectors for every scored DEV run, with the UNCHANGED registered
extractor (audit/d050/sapa/dev_dryrun.extract, D011-63) and the registered run/draw pairings used by the d6x/d8x scorers.
CPU only, read-only on ~/c27_runs; DEV only (extract() refuses TEST-looking paths/labels). Output carries no case content:
case keys are the scorer's own sha16(case_id) keys (as in TEST_SCORES.json), plus the SAP-A analysis cell of each case.
Integrity check: every vector's mean must equal the committed aggregate in audit/d050/**/D*_SCORES.json (asserted on the box
side by check_dev_case_vectors.py). Run on the Hub with the checkout at ~/c27_ops/d50/co2 (1a07346; extractor unchanged)."""
import glob, json, os, sys, hashlib
H = os.path.expanduser("~"); CO = H + "/c27_ops/d50/co2"; sys.path[:0] = [CO + "/src", CO + "/audit/d050/sapa"]
import dev_dryrun as DD
CASES = H + "/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT = H + "/c27_runs/ft_eval"
BASE = H + "/c27_runs/base_eval/d50_20261104_174758/raw"
FAILED = "E4_s2_20261113_043928"
# registered sampling-draw pairing: star seed k -> DEV draw k-1 (R0, RT, R0M); S3/S5/S6 and every E-series run -> draw 0
DRAW = {"R0_s1": 0, "R0_s2": 1, "R0_s3": 2, "RT_s1": 0, "RT_s2": 1, "R0M_s1": 0, "R0M_s2": 1}
out = {"kind": "C27_DEV_CASE_VECTORS_D095", "extractor": "audit/d050/sapa/dev_dryrun.py extract(draws=3, rungs=[32768])",
       "cases_sha256": hashlib.sha256(open(CASES, "rb").read()).hexdigest(), "budget": 32768, "runs": {}, "scores": {}}
keys = cells = None
def add(label, raw, di, run):
    global keys, cells
    t = DD.extract(CASES, raw, 3, rungs=[32768], draw_index=di)
    assert t["n_missing_raw"] == 0, (label, t["n_missing_raw"])
    if keys is None: keys, cells = t["case_ids"], t["cells"]
    assert t["case_ids"] == keys, label
    s = [int(x) for x in t["scores"]["32768"]]; assert set(s) <= {0, 1}
    out["scores"][label] = s; out["runs"][label] = {"run": run, "dev_draw": di, "n": len(s), "correct": sum(s), "mean": sum(s) / len(s)}
for d in (0, 1, 2): add(f"base_d{d}", BASE, d, "base_eval/d50_20261104_174758")
for p in sorted(glob.glob(FT + "/*_B32768")):
    run = os.path.basename(p)[:-len("_B32768")]
    if run.startswith(FAILED): continue
    arm_seed = "_".join(run.split("_")[:2])
    add(arm_seed, p + "/raw", DRAW.get(arm_seed, 0), run)
out["case_keys"] = keys; out["cells"] = cells
o = H + "/c27_ops/d95/DEV_CASE_VECTORS.json"; json.dump(out, open(o + ".tmp", "w")); os.replace(o + ".tmp", o)
print(json.dumps({k: (v["correct"], v["dev_draw"]) for k, v in out["runs"].items()}))
