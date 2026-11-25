"""Check DEV_CASE_VECTORS.json against the committed DEV score files (repo-relative; no Hub needed).
1) every arm mean in every audit/d050/**/D*_SCORES.json exact_all_mean equals the vector mean;
2) every primary_*/secondary_*/additional_*/descriptive_*/pooled_* contrast whose two arms are vectors is recomputed with the
   registered src/sapa/primary_analysis.contrast (same B, seeds, stratification) and compared (estimate, p, 95% CI).
usage: python3 audit/d095/check_dev_case_vectors.py [--quick]   (--quick: means + estimates only, no resampling)"""
import json, glob, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path.insert(0, ROOT + "/src")
from sapa import primary_analysis as A
V = json.load(open(ROOT + "/audit/d095/DEV_CASE_VECTORS.json")); S = dict(V["scores"]); cells = V["cells"]
S["base"] = S["base_d0"]; S["RT"] = S["RT_s1"]
for arm in ("E4", "E6", "E7", "E9"):
    if arm + "_s1" in S and arm + "_s2" in S: S[arm + "_pooled"] = [(a + b) / 2 for a, b in zip(S[arm + "_s1"], S[arm + "_s2"])]
quick = "--quick" in sys.argv; bad = 0; n_mean = n_con = 0
def mean(x): return sum(x) / len(x)
files = sorted(glob.glob(ROOT + "/audit/d050/trace/D*_SCORES.json"))
for f in files:
    d = json.load(open(f)); name = os.path.basename(f)
    for arm, m in d.get("exact_all_mean", {}).items():
        if arm in S:
            n_mean += 1
            if abs(mean(S[arm]) - m) > 1e-12: bad += 1; print("MEAN MISMATCH", name, arm, m, mean(S[arm]))
    for k, v in d.items():
        if not isinstance(v, dict) or "_vs_" not in k or "contrast" not in v: continue
        parts = k.split("_", 1)[1].split("_vs_")
        if len(parts) != 2: continue
        a, b = parts
        if a == "E4" and k.startswith("pooled_"): a = "E4_pooled"
        if a not in S or b not in S: continue
        c = v["contrast"]; est = mean([x - y for x, y in zip(S[a], S[b])])
        if abs(est - c["estimate"]) > 1e-12: bad += 1; print("EST MISMATCH", name, k); continue
        n_con += 1
        if quick: continue
        r = A.contrast(S[a], S[b], cells=cells, alternative=c.get("alternative", "greater"))
        ok = abs(r["p"] - c["p"]) < 1e-12 and all(abs(r["ci95"][q] - c["ci95"][q]) < 1e-12 for q in ("lo", "hi"))
        if not ok: bad += 1
        print(("OK  " if ok else "DIFF"), name, k, round(c["estimate"], 4), c["p"], [round(c["ci95"]["lo"], 3), round(c["ci95"]["hi"], 3)])
d63 = json.load(open(ROOT + "/audit/d050/sapa/D63_R0_SCORES.json"))
for s in ("s1", "s2", "s3"):
    n_mean += 1
    if abs(mean(S["R0_" + s]) - d63[s]["mean_T"]) > 1e-12: bad += 1; print("MEAN MISMATCH D63", s)
print(f"means checked {n_mean}, contrasts checked {n_con}, mismatches {bad}"); sys.exit(1 if bad else 0)
