"""D011-90 TEST fork of audit/d050/sapa/dev_dryrun.py (D011-63). Aggregates only; never prints gold or answers.

Only the split/path selection differs from the DEV file: the DEV TEST-path guard is replaced by a guard that
REQUIRES a TEST eval location and refuses every DEV/P1 location, and the case key falls back to the sampler's
`sha256` field because TEST cases (vault test_sample.py output) carry no `case_id`. Extraction, exact-all and the
analysis helpers are byte-identical to the DEV file. Runs inside the vault score-test job, never on the Hub.
"""
from __future__ import annotations

import argparse, hashlib, json, os, re, sys

HERE = os.path.abspath(os.path.dirname(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))  # D011-90: file lives one level higher (audit/d090)
sys.path.insert(0, os.path.join(REPO, "src", "sapa"))
sys.path.insert(0, os.path.join(REPO, "src"))

import primary_analysis as A
import cell_weights as W
import floor_ceiling as F


RUNGS = A.RUNGS
REFUSE_LABEL_TOKS = frozenset({"test", "held", "heldout", "holdout", "hold"})


def refuse_test_path(path, role):
    """D011-90: inverse of the DEV guard. Require a TEST eval location; refuse DEV/P1 locations."""
    real = os.path.realpath(path)
    low = real.lower().replace("\\", "/")
    comps = set(low.split("/"))
    if comps & {"p1_eval", "dev_eval", "base_eval", "ft_eval"}:
        raise SystemExit(f"REFUSE: path is a DEV/P1 location, not TEST ({path})")
    if "test_eval" not in comps:
        raise SystemExit(f"REFUSE: {role} path is not under a test_eval directory ({path})")


def draw_list(draws, draw_index=None):
    """draw_index=None → 0..draws-1 (mean over draws). Else the single registered pairing draw."""
    if draw_index is None:
        return list(range(draws))
    if draw_index < 0 or draw_index >= draws:
        raise SystemExit(f"REFUSE: draw-index {draw_index} not in 0..{draws-1}")
    return [draw_index]


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _cell_of(case):
    source = case.get("source_type") or case.get("source")
    surface = case.get("surface")
    gb = case.get("gold_bin")
    if gb is None:
        if "gold_size" in case:
            gb = W.gold_bin(case["gold_size"])
        elif "gold" in case:
            try:
                g = json.loads(case["gold"]) if isinstance(case["gold"], str) else case["gold"]
                gb = W.gold_bin(len(g.get("itemsets", [])))
            except Exception:
                gb = None
    if source and surface and gb and gb != "over":
        return [source, surface, gb]
    return None


def extract(cases_path, raw_dir, draws, rungs=None, draw_index=None):
    refuse_test_path(cases_path, "cases")
    refuse_test_path(raw_dir, "raw")
    if draws < 1:
        raise SystemExit("REFUSE: --draws must be >= 1")
    rungs = list(rungs or RUNGS)
    with open(cases_path) as fh:
        cases = [json.loads(l) for l in fh if l.strip()]
    fields = ("split", "purpose", "ledger_purpose")
    labels = []
    n_unlabelled = 0
    bad = []
    for c in cases:
        vals = [c.get(k) for k in fields if c.get(k) not in (None, "")]
        if not vals:
            n_unlabelled += 1
        for s in vals:
            labels.append(s)
            toks = [tok for tok in re.split(r"[^a-z0-9]+", str(s).lower()) if tok]
            if any(tok in REFUSE_LABEL_TOKS for tok in toks):
                bad.append(s)
    if bad:
        raise SystemExit(f"REFUSE: case split/purpose looks like TEST ({sorted(set(map(str, bad)))})")
    scores = {r: [] for r in rungs}
    cells = []
    n_missing = 0
    n_infra = 0
    extra_draw_files = 0
    id_keys = []
    for c in cases:
        key = sha16(c.get("case_id") or c["sha256"])  # D011-90: TEST cases key on sampler sha256
        id_keys.append(key)
        gold = A.gold_set(c["gold"])
        recs = []
        dlist = draw_list(draws, draw_index)
        if os.path.isfile(os.path.join(raw_dir, f"{key}_{draws}.json")):
            extra_draw_files += 1
        for d in dlist:
            path = os.path.join(raw_dir, f"{key}_{d}.json")
            if not os.path.isfile(path):
                recs.append(None)
                n_missing += 1
                continue
            with open(path) as fh:
                recs.append(json.load(fh))
        cell = _cell_of(c)
        cells.append(cell)
        for r in rungs:
            succ = []
            for rec in recs:
                if rec is None:
                    succ.append(0)  # unrecoverable = failure
                    continue
                rung = rec.get("rungs", {}).get(str(r)) or rec.get("rungs", {}).get(r)
                if rung is None:
                    succ.append(0)
                    n_infra += 1
                    continue
                succ.append(1 if A.exact_all(rung.get("answer"), gold) else 0)
            scores[r].append(A.draw_successes_to_case_mean(succ))
    n_cells = sum(1 for x in cells if x)
    n_expected = len(cases) * len(draw_list(draws, draw_index))
    missing_rate = n_missing / n_expected if n_expected else 0.0
    return {
        "kind": "C27_SAPA_DEV_SCORES_D011-63",
        "n_cases": len(cases),
        "n_draws": draws if draw_index is None else 1,
        "draw_index": draw_index,
        "rungs": rungs,
        "n_missing_raw": n_missing,
        "n_infra_rung_gaps": n_infra,
        "missing_rate": missing_rate,
        "missing_gt_1pct": missing_rate > 0.01,
        "extra_draw_files_at_draws_index": extra_draw_files,
        "n_with_cell": n_cells,
        "n_without_split_label": n_unlabelled,
        "case_ids": id_keys,
        "case_id_digest": A.score_table_digest(id_keys),
        "scores": {str(r): scores[r] for r in rungs},
        "cells": cells,
    }


def analyze(table, weight_mode="both"):
    scores = {int(k): v for k, v in table["scores"].items()}
    n = table["n_cases"]
    cells_raw = table.get("cells") or [None] * n
    have_cells = all(c is not None for c in cells_raw)
    cells_t = [tuple(c) for c in cells_raw] if have_cells else None

    def _h1(weights, cells, label):
        if A.H1_HIGH not in scores or A.H1_LOW not in scores:
            return {"label": label, "status": "missing_rungs"}
        ids = table.get("case_ids")
        c = A.contrast(scores[A.H1_HIGH], scores[A.H1_LOW], weights=weights, cells=cells,
                       alternative="greater", ids_a=ids, ids_b=ids)
        return {
            "label": label,
            "n": c["n"],
            "estimate": c["estimate"],
            "p": c["p"],
            "mean_131072": c["mean_a"],
            "mean_8192": c["mean_b"],
            "ci95": c["ci95"],
            "ci90": c["ci90"],
            "equivalent_at_sesoi": c["equivalent_at_sesoi"],
            "note": "DEV descriptive H1 contrast (not the TEST confirmatory Holm family; H2 not run here)",
        }

    acc = {r: A.weighted_mean(scores[r]) for r in scores}
    acc_ci = {r: A.cluster_bootstrap_ci(scores[r]) for r in scores}
    branch = F.apply_branch(acc)
    branch["trigger_estimand"] = "equal-weight base exact-all"
    branch["base_ci95_by_rung"] = acc_ci
    out = {
        "kind": "C27_SAPA_DEV_DRYRUN_D011-63",
        "n_cases": n,
        "n_draws": table.get("n_draws"),
        "equal_weight_acc_by_rung": acc,
        "equal_weight_acc_ci95_by_rung": acc_ci,
        "branch": branch,
        "h2_status": "not_run (requires completed FT adapter outputs at B*)",
        "token_efficiency_status": "not_run: requires FT adapter outputs at lower budgets",
    }
    if weight_mode in ("equal", "both"):
        out["h1_equal_weight"] = _h1(None, None, "equal_weight")
    if weight_mode in ("planned", "both") and have_cells:
        try:
            wts, rep = W.case_weights(cells_t)
            collapsed = [tuple(c) for c in rep["collapsed_cells"]]
            out["cell_weight_report"] = {k: rep[k] for k in rep if k not in ("cell_counts", "collapsed_cells")}
            out["h1_planned_weight"] = _h1(wts, collapsed, "planned_weight")
            out["planned_weight_acc_by_rung"] = {r: A.weighted_mean(scores[r], wts) for r in scores}
            out["planned_weight_acc_ci95_by_rung"] = {r: A.cluster_bootstrap_ci(scores[r], wts, cells=collapsed) for r in scores}
            pacc = out["planned_weight_acc_by_rung"]
            out["branch_planned_weight"] = F.apply_branch(pacc)
            out["branch_planned_weight"]["trigger_estimand"] = "planned-weight base exact-all"
            out["branch_estimands_disagree"] = out["branch"]["branch"] != out["branch_planned_weight"]["branch"]
            wts0, rep0 = W.case_weights(cells_t, pool_zero=True)
            collapsed0 = [tuple(c) for c in rep0["collapsed_cells"]]
            out["h1_planned_weight_poolzero"] = _h1(wts0, collapsed0, "planned_weight_poolzero")
            out["cell_weight_report_poolzero"] = {k: rep0[k] for k in rep0 if k not in ("cell_counts", "collapsed_cells")}
        except W.UnplannedCellError as e:
            out["h1_planned_weight"] = {"status": "unplanned_cells", "detail": str(e)}
    elif weight_mode in ("planned", "both"):
        out["h1_planned_weight"] = {"status": "cells_incomplete", "n_with_cell": sum(1 for c in cells_raw if c)}
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description="SAP-A DEV dry-run (aggregates only)")
    p.add_argument("--extract", action="store_true")
    p.add_argument("--analyze", metavar="SCORE_TABLE")
    p.add_argument("--cases")
    p.add_argument("--raw")
    p.add_argument("--draws", type=int, default=2)
    p.add_argument("--draw-index", type=int, default=None)
    p.add_argument("--out")
    args = p.parse_args(argv)
    if args.extract:
        if not args.cases or not args.raw:
            sys.exit("extract needs --cases and --raw")
        refuse_test_path(args.cases, "cases")
        refuse_test_path(args.raw, "raw")
        table = extract(args.cases, args.raw, args.draws, draw_index=args.draw_index)
        text = json.dumps(table)
        if args.out:
            with open(args.out, "w") as fh:
                fh.write(text)
        # print only counts, not the long score vectors or id lists
        summary = {k: table[k] for k in table if k not in ("scores", "cells", "case_ids")}
        print("EXTRACT " + json.dumps(summary))
        return table
    if args.analyze:
        table = json.load(open(args.analyze))
        out = analyze(table)
        if args.out:
            with open(args.out, "w") as fh:
                json.dump(out, fh, indent=1)
        print(json.dumps(out, indent=1))
        return out
    sys.exit("specify --extract or --analyze")


if __name__ == "__main__":
    main()
