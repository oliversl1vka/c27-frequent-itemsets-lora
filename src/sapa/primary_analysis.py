"""SAP-A primary analysis (D011-63). Exact-all + sign-flip + Holm + cluster bootstrap.

Implements PLAN_FINAL_v4 L296-320 and the PLAN_FINAL (13 Oct) SESOI/TOST wording.
Operates on numeric per-case scores (0/1 per draw, then averaged). Never prints gold or answers.
parse_answer is copied verbatim from src/pstack/base_eval.py (kept in lockstep by tests).
"""
from __future__ import annotations

import json
import math
import random
import re

H1_HIGH = 131072
H1_LOW = 8192
BSTAR = 32768
RUNGS = [8192, 16384, 32768, 65536, 131072]
SIGNFLIP_B = 100000
SIGNFLIP_SEED = 0
BOOT_N = 10000
BOOT_SEED = 0
HOLM_ALPHA = 0.05
SESOI = 0.05
TIE_EPS = 1e-12  # treat near-ties as ties (conservative for p)


def parse_answer(ans: str):
    """Copied verbatim from src/pstack/base_eval.py — do not drift."""
    m = re.search(r"\{.*\}", ans, re.S)
    if not m:
        return None
    s = m.group(0)
    for end in range(len(s), 0, -1):
        if s[end - 1] != "}":
            continue
        try:
            d = json.loads(s[:end])
            break
        except Exception:
            continue
    else:
        return None
    try:
        return {(tuple(sorted(x["items"])), int(x["support"])) for x in d["itemsets"]}
    except Exception:
        return None


def gold_set(gold):
    """Registered exact-all gold: set of (tuple(sorted(items)), int(support))."""
    d = json.loads(gold) if isinstance(gold, str) else gold
    return {(tuple(sorted(x["items"])), int(x["support"])) for x in d["itemsets"]}


def exact_all(answer, gold) -> bool:
    """True iff the answer parses and equals gold. Missing/blank/unparseable = False (failure)."""
    if answer is None:
        return False
    if not isinstance(answer, str) or answer == "":
        return False
    parsed = parse_answer(answer)
    if parsed is None:
        return False
    g = gold if isinstance(gold, set) else gold_set(gold)
    return parsed == g


def draw_successes_to_case_mean(successes):
    """Mean of 0/1 draw outcomes. An empty list is treated as a missing case → 0 (failure)."""
    if not successes:
        return 0.0
    return sum(float(x) for x in successes) / len(successes)


def require_aligned(ids_a, ids_b, what="cases"):
    """Refuse silently mismatched case order (H1 rungs, H2 T-vs-base, token-efficiency)."""
    if ids_a is None or ids_b is None:
        raise ValueError(f"{what}: case ids are required for pairing")
    a, b = list(ids_a), list(ids_b)
    if a != b:
        raise ValueError(f"{what}: case id lists differ (n={len(a)} vs {len(b)})")
    return a


def score_table_digest(ids):
    import hashlib
    return hashlib.sha256("\n".join(ids).encode()).hexdigest()


def weighted_mean(values, weights=None):
    values = list(values)
    if not values:
        raise ValueError("weighted_mean: empty")
    if weights is None:
        return sum(values) / len(values)
    weights = list(weights)
    if len(weights) != len(values):
        raise ValueError("weighted_mean: length mismatch")
    sw = sum(weights)
    if sw <= 0:
        raise ValueError("weighted_mean: non-positive weight sum")
    return sum(v * w for v, w in zip(values, weights)) / sw


def _signs(rng, n):
    bits = rng.getrandbits(n) if n else 0
    return [1.0 if ((bits >> i) & 1) else -1.0 for i in range(n)]


def sign_flip_pvalue(diffs, weights=None, alternative="greater", B=SIGNFLIP_B, seed=SIGNFLIP_SEED):
    """One-sided Monte-Carlo sign-flip on per-case differences. p = (b+1)/(B+1)."""
    diffs = list(diffs)
    n = len(diffs)
    if n == 0:
        raise ValueError("sign_flip_pvalue: empty")
    if weights is None:
        weights = [1.0] * n
    else:
        weights = list(weights)
        if len(weights) != n:
            raise ValueError("sign_flip_pvalue: length mismatch")
    obs = weighted_mean(diffs, weights)
    rng = random.Random(seed)
    b = 0
    if alternative not in ("greater", "less", "two-sided"):
        raise ValueError("alternative")
    for _ in range(B):
        s = _signs(rng, n)
        tb = weighted_mean([si * di for si, di in zip(s, diffs)], weights)
        if alternative == "greater":
            if tb + TIE_EPS >= obs:
                b += 1
        elif alternative == "less":
            if tb - TIE_EPS <= obs:
                b += 1
        else:
            if abs(tb) + TIE_EPS >= abs(obs):
                b += 1
    return (b + 1) / (B + 1), obs


def _group_indices(cells):
    groups = {}
    for i, c in enumerate(cells):
        key = tuple(c) if isinstance(c, list) else c
        groups.setdefault(key, []).append(i)
    return groups


def cluster_bootstrap_ci(values, weights=None, cells=None, level=0.95, n_boot=BOOT_N, seed=BOOT_SEED):
    """Case-cluster bootstrap CI of a (possibly stratum-weighted) mean. Stratified by cell when cells are given."""
    values = list(values)
    n = len(values)
    if n == 0:
        raise ValueError("cluster_bootstrap_ci: empty")
    if weights is None:
        weights = [1.0] * n
    else:
        weights = list(weights)
        if len(weights) != n:
            raise ValueError("cluster_bootstrap_ci: length mismatch")
    point = weighted_mean(values, weights)
    rng = random.Random(seed)
    if cells is None:
        groups = {"_all": list(range(n))}
    else:
        if len(cells) != n:
            raise ValueError("cluster_bootstrap_ci: cell length mismatch")
        groups = _group_indices(cells)
    stats = []
    for _ in range(n_boot):
        idx = []
        for key in sorted(groups, key=lambda x: str(x)):
            members = groups[key]
            k = len(members)
            idx.extend(members[rng.randrange(k)] for _ in range(k))
        stats.append(weighted_mean([values[i] for i in idx], [weights[i] for i in idx]))
    stats.sort()
    # Inclusive (n-1) positions: slightly conservative vs p*n (wider interval).
    alpha = 1.0 - level
    lo_i = int(math.floor((alpha / 2) * (n_boot - 1)))
    hi_i = int(math.ceil((1 - alpha / 2) * (n_boot - 1)))
    lo_i = max(0, min(n_boot - 1, lo_i))
    hi_i = max(0, min(n_boot - 1, hi_i))
    return {"point": point, "lo": stats[lo_i], "hi": stats[hi_i], "level": level, "n_boot": n_boot}


def holm(pvalues, alpha=HOLM_ALPHA):
    """Holm step-down. pvalues: dict name -> p. Returns reject flags and thresholds used."""
    items = sorted(pvalues.items(), key=lambda kv: (kv[1], kv[0]))
    m = len(items)
    reject = {}
    thresholds = {}
    stopped = False
    for i, (name, p) in enumerate(items):
        thresh = alpha / (m - i)
        thresholds[name] = thresh
        if (not stopped) and p <= thresh:
            reject[name] = True
        else:
            reject[name] = False
            stopped = True
    return {"reject": reject, "thresholds": thresholds, "alpha": alpha, "m": m}


def tost_equivalence(ci90, sesoi=SESOI):
    """Practically equivalent only if the 90% CI lies inside ±SESOI; else inconclusive (if not rejected)."""
    return bool(ci90["lo"] >= -sesoi and ci90["hi"] <= sesoi)


def contrast(scores_a, scores_b, weights=None, cells=None, alternative="greater",
             B=SIGNFLIP_B, sign_seed=SIGNFLIP_SEED, n_boot=BOOT_N, boot_seed=BOOT_SEED,
             with_ci=True, ids_a=None, ids_b=None):
    """scores_a - scores_b per case. alternative='greater' tests mean(a-b) > 0."""
    a = list(scores_a)
    b = list(scores_b)
    if len(a) != len(b):
        raise ValueError("contrast: length mismatch")
    if ids_a is not None or ids_b is not None:
        require_aligned(ids_a, ids_b, "contrast")
    diffs = [x - y for x, y in zip(a, b)]
    p, obs = sign_flip_pvalue(diffs, weights, alternative=alternative, B=B, seed=sign_seed)
    out = {
        "n": len(diffs),
        "estimate": obs,
        "p": p,
        "alternative": alternative,
        "B": B,
        "mean_a": weighted_mean(a, weights),
        "mean_b": weighted_mean(b, weights),
    }
    if with_ci:
        out["ci95"] = cluster_bootstrap_ci(diffs, weights, cells=cells, level=0.95, n_boot=n_boot, seed=boot_seed)
        out["ci90"] = cluster_bootstrap_ci(diffs, weights, cells=cells, level=0.90, n_boot=n_boot, seed=boot_seed)
        out["equivalent_at_sesoi"] = tost_equivalence(out["ci90"])
    return out


def confirmatory_h1_h2(h1_high, h1_low, h2_t, h2_base, weights=None, cells=None,
                       B=SIGNFLIP_B, n_boot=BOOT_N, with_ci=True,
                       h1_high_ids=None, h1_low_ids=None, h2_t_ids=None, h2_base_ids=None,
                       weights_ids=None):
    """H1: base(131072) > base(8192); H2: T > base at B*. Holm at α=0.05.
    All four id lists are required. H1 high/low, H2 T/base, and H1 vs H2 (N_H2=N_H1)
    must be the same ordered case ids. If weights_ids is given it must match too.
    Adapter k ↔ draw k-1 is applied by the loader that builds h2_t / h2_base.
    """
    ids = require_aligned(h1_high_ids, h1_low_ids, "H1 high/low")
    require_aligned(h2_t_ids, h2_base_ids, "H2 T/base")
    require_aligned(ids, h2_t_ids, "H1 vs H2 (N_H2 = N_H1)")
    if weights_ids is not None:
        require_aligned(ids, weights_ids, "weights vs cases")
    n = len(ids)
    if not (len(h1_high) == len(h1_low) == len(h2_t) == len(h2_base) == n):
        raise ValueError("confirmatory_h1_h2: score lengths do not match case ids")
    if weights is not None and len(weights) != n:
        raise ValueError("confirmatory_h1_h2: weight length does not match case ids")
    if cells is not None and len(cells) != n:
        raise ValueError("confirmatory_h1_h2: cell length does not match case ids")
    h1 = contrast(h1_high, h1_low, weights=weights, cells=cells, alternative="greater",
                  B=B, n_boot=n_boot, with_ci=with_ci, ids_a=h1_high_ids, ids_b=h1_low_ids)
    h2 = contrast(h2_t, h2_base, weights=weights, cells=cells, alternative="greater",
                  B=B, n_boot=n_boot, with_ci=with_ci, ids_a=h2_t_ids, ids_b=h2_base_ids)
    holm_out = holm({"H1": h1["p"], "H2": h2["p"]})
    return {"H1": h1, "H2": h2, "holm": holm_out}


def wording(name, result, rejected):
    """Plain reading. A non-significant result is never 'no effect'."""
    if rejected:
        return f"{name} rejected the null at Holm-controlled α (estimate {result['estimate']:.4f})."
    if result.get("equivalent_at_sesoi"):
        return f"{name} not significant; 90% CI inside ±{SESOI:.0%} (practically equivalent at SESOI)."
    return (f"{name} not significant; 90% CI not inside ±{SESOI:.0%} (inconclusive). "
            "A gain of ≈5 pp could not be shown at this n." if name == "H2"
            else f"{name} not significant; 90% CI not inside ±{SESOI:.0%} (inconclusive).")
