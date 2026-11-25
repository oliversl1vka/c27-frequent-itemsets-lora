"""Recompute the TEST results from the released per-case scores.

Reads audit/d090/test_scores/TEST_SCORES.json and recomputes, with the registered analysis code
(src/sapa/primary_analysis.py, same B and seeds as the pre-registration D011-90):
  - exact-all per arm,
  - the confirmatory contrast E4 pooled - base (one-sided sign-flip p, 95% interval),
  - the descriptive contrasts E4_s1 - base, E4_s2 - base and E4_s2 - E4_s1,
and compares them with the values stored in the file.

Estimates and p-values must match exactly. The released file carries no per-case strata
(source x surface x gold bin), so the intervals are recomputed without stratification and agree
with the stored, stratified intervals only approximately (about +/-0.003).

usage: python3 tools/recompute_test_primary.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from sapa import primary_analysis as A  # noqa: E402

T = json.load(open(os.path.join(ROOT, "audit/d090/test_scores/TEST_SCORES.json")))
S = T["case_scores"]
S["E4_pooled"] = [(a + b) / 2 for a, b in zip(S["E4_s1"], S["E4_s2"])]
bad = 0


def check(label, got, want, tol):
    global bad
    ok = abs(got - want) <= tol
    bad += not ok
    print(f"{'OK  ' if ok else 'DIFF'} {label:42s} recomputed {got:.6f}  stored {want:.6f}")


for arm in ("base", "E4_s1", "E4_s2", "E4_pooled"):
    m = sum(S[arm]) / len(S[arm])
    check(f"exact-all {arm}", m, T["exact_all_mean"][arm], 1e-12)

jobs = [("primary_E4_pooled_vs_base", "E4_pooled", "base", "greater", T["primary_E4_pooled_vs_base"]["contrast"])]
for key, (a, b, alt) in {"E4_s1_vs_base": ("E4_s1", "base", "greater"),
                         "E4_s2_vs_base": ("E4_s2", "base", "greater"),
                         "E4_s2_vs_E4_s1": ("E4_s2", "E4_s1", "two-sided")}.items():
    jobs.append((key, a, b, alt, T["secondary_descriptive"][key]["contrast"]))

for key, a, b, alt, stored in jobs:
    c = A.contrast(S[a], S[b], alternative=alt, B=stored["B"], n_boot=stored["ci95"]["n_boot"])
    check(f"{key} estimate", c["estimate"], stored["estimate"], 1e-12)
    check(f"{key} p", c["p"], stored["p"], 1e-12)
    check(f"{key} 95% CI low (unstratified)", c["ci95"]["lo"], stored["ci95"]["lo"], 0.005)
    check(f"{key} 95% CI high (unstratified)", c["ci95"]["hi"], stored["ci95"]["hi"], 0.005)

print(f"mismatches: {bad}")
sys.exit(1 if bad else 0)
