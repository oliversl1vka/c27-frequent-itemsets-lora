"""SAP-A floor / ceiling branches (D011-63). PLAN_FINAL interpretation matrix (v4 L76, L348)."""
from __future__ import annotations

try:
    from .primary_analysis import BSTAR, RUNGS, SESOI, cluster_bootstrap_ci, require_aligned, weighted_mean
except ImportError:
    from primary_analysis import BSTAR, RUNGS, SESOI, cluster_bootstrap_ci, require_aligned, weighted_mean

FLOOR_THRESH = 0.05   # base below 5% at every DEV budget
CEILING_THRESH = 0.85  # base above 85% at B*


def classify_branch(base_acc_by_rung, bstar=BSTAR, rungs=None):
    """Outcome-blind given already-computed base accuracies (no peeking at T)."""
    rungs = list(rungs or RUNGS)
    missing = [r for r in rungs if r not in base_acc_by_rung]
    if missing:
        return {
            "branch": "incomplete",
            "reason": "missing base accuracy for one or more DEV budgets",
            "missing_rungs": missing,
        }
    if all(base_acc_by_rung[r] < FLOOR_THRESH for r in rungs):
        return {
            "branch": "floor",
            "reason": f"base exact-all < {FLOOR_THRESH} at every DEV budget {rungs}",
            "base_acc_by_rung": dict(base_acc_by_rung),
            "h2_reading": "does T lift off the floor (same one-sided H2 test)",
        }
    if bstar not in base_acc_by_rung:
        return {"branch": "incomplete", "reason": "missing base accuracy at B*", "missing_rungs": [bstar]}
    if base_acc_by_rung[bstar] > CEILING_THRESH:
        return {
            "branch": "ceiling",
            "reason": f"base exact-all at B*={bstar} > {CEILING_THRESH}",
            "base_at_bstar": base_acc_by_rung[bstar],
            "h2_reading": "re-register H2 as token efficiency before TEST",
        }
    return {
        "branch": "midrange",
        "reason": "neither floor nor ceiling trigger",
        "base_acc_by_rung": dict(base_acc_by_rung),
        "base_at_bstar": base_acc_by_rung[bstar],
        "h2_reading": "standard H1 and H2",
    }


def token_efficiency(t_by_rung, base_at_bstar_scores, weights=None, cells=None,
                     bstar=BSTAR, rungs=None, n_boot=10000, boot_seed=0,
                     ids_t=None, ids_base=None):
    """Ceiling branch: does T at budget b < B* reach base accuracy at B*?

    Primary: T reaches base at b if the 90% cluster-bootstrap CI lower bound of
    T(b) − base(B*) is ≥ 0. Sensitivity: lower bound ≥ −SESOI.
    Selected efficiency budget = smallest such b under the primary criterion.
    """
    rungs = sorted(r for r in (rungs or RUNGS) if r < bstar)
    n = len(base_at_bstar_scores)
    if ids_t is not None or ids_base is not None:
        require_aligned(ids_t, ids_base, "token_efficiency")
        if len(ids_base) != n:
            raise ValueError("token_efficiency: id length mismatch")
    if weights is not None and len(weights) != n:
        raise ValueError("token_efficiency: weight length mismatch")
    if cells is not None and len(cells) != n:
        raise ValueError("token_efficiency: cell length mismatch")
    for b, vec in t_by_rung.items():
        if len(vec) != n:
            raise ValueError(f"token_efficiency: T({b}) length {len(vec)} != {n}")
    rows = []
    missing = [b for b in rungs if b not in t_by_rung]
    for b in rungs:
        if b not in t_by_rung:
            rows.append({"budget": b, "status": "missing"})
            continue
        diffs = [x - y for x, y in zip(t_by_rung[b], base_at_bstar_scores)]
        ci90 = cluster_bootstrap_ci(diffs, weights, cells=cells, level=0.90, n_boot=n_boot, seed=boot_seed)
        ci95 = cluster_bootstrap_ci(diffs, weights, cells=cells, level=0.95, n_boot=n_boot, seed=boot_seed)
        lo90 = ci90["lo"]
        rows.append({
            "budget": b,
            "status": "ok",
            "estimate": ci90["point"],
            "mean_t": weighted_mean(t_by_rung[b], weights),
            "mean_base_bstar": weighted_mean(base_at_bstar_scores, weights),
            "ci90": ci90,
            "ci95": ci95,
            "reaches_primary": lo90 >= 0,
            "reaches_sesoi_sens": lo90 >= -SESOI,
        })
    if missing:
        return {
            "status": "incomplete",
            "missing_budgets": missing,
            "by_budget": rows,
            "bstar": bstar,
            "sentence": "incomplete: one or more registered budgets below B* are missing; not interpreted as a negative result",
            "selected_efficiency_budget": None,
            "selected_efficiency_budget_sesoi": None,
            "reaches_any_lower_budget": None,
        }
    ok = [r for r in rows if r.get("reaches_primary")]
    ok_s = [r for r in rows if r.get("reaches_sesoi_sens")]
    selected = ok[0]["budget"] if ok else None
    selected_s = ok_s[0]["budget"] if ok_s else None
    sentence = (f"T reaches base accuracy at budget {selected}" if selected
                else "T does not reach base accuracy at any lower registered budget")
    sentence_s = (f"T reaches base accuracy at budget {selected_s} under the SESOI sensitivity"
                  if selected_s else "T does not reach base accuracy at any lower registered budget under the SESOI sensitivity")
    return {
        "status": "ok",
        "criterion": "T reaches base at b iff 90% CI lower bound of T(b)-base(B*) >= 0",
        "sensitivity": "same with bound >= -SESOI",
        "bstar": bstar,
        "by_budget": rows,
        "selected_efficiency_budget": selected,
        "selected_efficiency_budget_sesoi": selected_s,
        "reaches_any_lower_budget": selected is not None,
        "sentence": sentence,
        "sentence_sesoi": sentence_s,
        "trigger_estimand": "equal-weight unless weights are supplied",
    }


def apply_branch(base_acc_by_rung, bstar=BSTAR):
    """Record which branch is taken. Does not look at T (classification uses base only)."""
    cls = classify_branch(base_acc_by_rung, bstar=bstar)
    cls["headroom_recalibration"] = "not invoked (TRAIN already exists; would change splits/TRAIN)"
    return cls
