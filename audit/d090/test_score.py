"""D011-90 pre-registered TEST scoring + analysis. Runs ONLY inside the c27-vault score-test job.
Inputs: decrypted test_cases.jsonl (with gold) and the decrypted, sealed Hub outputs (raw/ per arm).
Output: aggregates and per-case 0/1 vectors keyed by sha16(case sha256). Never writes gold, prompts or answers.
Analysis mirrors d85_score.py: case-level exact-all at B*=32768, draw-index 0, SAP-A contrast (paired sign-flip
p, B=100,000; cell-cluster bootstrap CIs, 10,000 resamples; seed 0)."""
import argparse, collections, hashlib, json, os, statistics as S, sys
HERE = os.path.abspath(os.path.dirname(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [os.path.join(REPO, "src"), HERE]
import test_extract as TX
from sapa import primary_analysis as A

N_CASES = 735
CASES_SHA256 = "01a60d24c9da6ee22efb9f14a0a41e25716c4847ee449ac9045b8bf7ce9a290b"   # manifests/test_sample_summary.json
ARMS = ("base", "E4_s1", "E4_s2")
MAX_MISSING_FRAC = 0.05
ALPHA = 0.05

def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--cases", required=True); p.add_argument("--raw-root", required=True); p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    cases = [json.loads(l) for l in open(a.cases) if l.strip()]
    assert len(cases) == N_CASES, len(cases)
    assert hashlib.sha256("\n".join(sorted(c["sha256"] for c in cases)).encode()).hexdigest() == CASES_SHA256
    for c in cases:
        assert hashlib.sha256(c["rendered"].encode()).hexdigest() == c["sha256"]
    tab = {k: TX.extract(a.cases, os.path.join(a.raw_root, k, "raw"), 3, rungs=[32768], draw_index=0) for k in ARMS}
    ids = tab["base"]["case_ids"]
    for k in ARMS: A.require_aligned(ids, tab[k]["case_ids"])
    out = {"kind": "C27_D090_TEST_SCORES", "decision_id": "D011-90", "n_cases": N_CASES, "cases_sha256": CASES_SHA256,
           "missing": {k: tab[k]["n_missing_raw"] for k in ARMS},
           "infra_rung_gaps": {k: tab[k]["n_infra_rung_gaps"] for k in ARMS}}
    over = [k for k in ARMS if tab[k]["n_missing_raw"] > MAX_MISSING_FRAC * N_CASES]
    if over:
        out.update(status="INCOMPLETE", reason=f"missing raw > 5% in {over}; no analysis (pre-registered stop)")
        json.dump(out, open(a.out, "w"), indent=1); print(json.dumps(out)); return 3
    sc = {k: tab[k]["scores"]["32768"] for k in ARMS}; cells = tab["base"]["cells"]
    sc["E4_pooled"] = [(x + y) / 2 for x, y in zip(sc["E4_s1"], sc["E4_s2"])]
    def con(x, y, alternative="greater"):
        X, Y = sc[x], sc[y]
        return {"a": x, "b": y, "n": len(X), "mean_a": S.mean(X), "mean_b": S.mean(Y),
                "contrast": A.contrast(X, Y, cells=cells, alternative=alternative),
                "discordant_a_only": sum(p > q for p, q in zip(X, Y)), "discordant_b_only": sum(p < q for p, q in zip(X, Y))}
    prim = con("E4_pooled", "base")
    pc = prim["contrast"]
    reject = (pc["p"] < ALPHA) and (pc["ci95"]["lo"] > 0)
    def breakdown(dim):
        idx = {"source_type": 0, "surface": 1, "gold_bin": 2}[dim]; g = collections.defaultdict(list)
        for i, c in enumerate(cells): g[c[idx] if c else "unassigned"].append(i)
        return {lvl: {"n": len(ix), **{k: S.mean(sc[k][i] for i in ix) for k in sc}} for lvl, ix in sorted(g.items())}
    out.update(status="COMPLETE",
        exact_all_mean={k: S.mean(v) for k, v in sc.items()},
        exact_all_correct={k: int(round(sum(sc[k]))) for k in ARMS},
        primary_E4_pooled_vs_base=prim,
        decision={"rule": "reject H0 iff one-sided p < 0.05 AND 95% CI lower bound > 0", "reject_H0": reject,
                  "reading": "E4 pooled beats base on TEST" if reject else "TEST does not show E4 pooled beating base (not a confirmed deficit)"},
        secondary_descriptive={"E4_s1_vs_base": con("E4_s1", "base"), "E4_s2_vs_base": con("E4_s2", "base"),
                               "E4_s2_vs_E4_s1": con("E4_s2", "E4_s1", alternative="two-sided")},
        breakdown={d: breakdown(d) for d in ("source_type", "surface", "gold_bin")},
        case_ids_sha16=ids, case_scores={k: sc[k] for k in ARMS},
        note="One look. Secondaries and breakdowns are descriptive, not multiplicity-adjusted. E4 was selected on DEV; E9 not evaluated on TEST; base TEST inference is new.")
    json.dump(out, open(a.out, "w"), indent=1)
    # One look: nothing result-bearing goes to the job log; results exist only in the released TEST_SCORES.json.
    print(json.dumps({"status": "COMPLETE", "n_cases": N_CASES, "missing": out["missing"]}))
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as e:  # never echo case text, answers or gold in a traceback
        print(f"SCORER_ERROR {type(e).__name__}", file=sys.stderr); sys.exit(1)
