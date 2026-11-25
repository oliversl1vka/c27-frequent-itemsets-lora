"""SAP-A cell weights (D011-63). PLAN L298 + D010 SM-5 + frozen sampler shares. No TEST data."""
from __future__ import annotations

import collections

# Match src/sampler/sampler.py exactly (frozen).
SOURCE_SHARE = {"dsld": 0.30, "fdc": 0.30, "open": 0.40}  # plan 300/300/400 of 1000
SURFACES = {"open": ["attribute"], "dsld": ["transaction", "attribute"], "fdc": ["transaction", "attribute"]}
SURFACE_SHARE = {
    "open": {"attribute": 1.0},
    "dsld": {"transaction": 0.6, "attribute": 0.4},
    "fdc": {"transaction": 0.6, "attribute": 0.4},
}
BIN_SHARE = {"zero": 0.05, "1-10": 0.35, "11-30": 0.35, "31-60": 0.25}
BIN_REALLOC = {"31-60": "11-30", "11-30": "1-10", "1-10": None, "zero": "1-10"}
BINS = ("zero", "1-10", "11-30", "31-60")
MIN_CELL = 20


def gold_bin(n):
    """Same rule as src/c27/gen.py gold_bin."""
    n = int(n)
    if n == 0:
        return "zero"
    if 1 <= n <= 10:
        return "1-10"
    if 11 <= n <= 30:
        return "11-30"
    if 31 <= n <= 60:
        return "31-60"
    return "over"


def planned_targets(quotas=None):
    """Integer cell targets matching sampler.targets() exactly, including int(n_sf*w) truncation (IEEE 180*0.35 → 62) and remainder to 1-10. Frozen quirk; do not “fix” independently of the sampler."""
    if quotas is None:
        quotas = {"dsld": 300, "fdc": 300, "open": 400}
    T = {}
    for s, q in quotas.items():
        for sf, sh in SURFACE_SHARE[s].items():
            n_sf = round(q * sh)
            bins = {b: int(n_sf * w) for b, w in BIN_SHARE.items()}
            bins["1-10"] += n_sf - sum(bins.values())
            for b, n in bins.items():
                T[(s, sf, b)] = n
        diff = q - sum(n for (a, _, _), n in T.items() if a == s)
        if diff:
            T[(s, SURFACES[s][0], "1-10")] += diff
    return T


def planned_weights(quotas=None):
    T = planned_targets(quotas)
    total = sum(T.values())
    if total <= 0:
        raise ValueError("planned_weights: empty targets")
    return {cell: n / total for cell, n in T.items()}


def case_cell(source, surface, gold_bin_name):
    return (source, surface, gold_bin_name)


# Predeclared merge order within each source × surface (never looks at scores).
# 31-60 first (into 11-30), then 11-30 (into 1-10), then zero (into 1-10).
_COLLAPSE_BIN_ORDER = ("31-60", "11-30", "zero")


def collapse_cells(counts, min_n=MIN_CELL):
    """Merge underfilled cells along BIN_REALLOC within source × surface. Outcome-blind.

    Counts may include zeros (planned cells with no observations): n < min_n includes 0,
    so empty planned cells carry their planned mass along the same chain (D011-63 revise).
    Pooled zero-gold ('__all__') cells are exempt from collapse.
    Each round, for every (source, surface) in sorted order, walk _COLLAPSE_BIN_ORDER.
    """
    mapping = {cell: cell for cell in counts}
    live = dict(counts)
    steps = []
    changed = True
    while changed:
        changed = False
        pairs = sorted({(s, sf) for (s, sf, _b) in live if s != "__all__"})
        for s, sf in pairs:
            for b in _COLLAPSE_BIN_ORDER:
                src = (s, sf, b)
                if src not in live:
                    continue
                n = live[src]
                if n >= min_n:
                    continue
                nb = BIN_REALLOC.get(b)
                if nb is None:
                    continue
                dst = (s, sf, nb)
                live[dst] = live.get(dst, 0) + live.pop(src, 0)
                for orig, cur in list(mapping.items()):
                    if cur == src:
                        mapping[orig] = dst
                steps.append({"from": src, "to": dst, "n_moved": n})
                changed = True
    return mapping, live, steps


class UnplannedCellError(ValueError):
    """Observed cell is not in the planned weight table."""


def case_weights(cells, planned=None, min_n=MIN_CELL, collapse=True, pool_zero=False):
    """Return per-case weights and a report.

    A planned cell with n < min_n observations (including 0) collapses along BIN_REALLOC,
    carrying its planned weight. After collapse, any remaining cell with 0 observations is
    dropped and remaining weights are renormalised. Observed cells absent from the plan raise. Under pool_zero, an empty pooled zero cell is dropped (there is no pooled 1-10 neighbour); the unpooled path instead carries per-surface zero mass into that surface's 1-10 cell.
    """
    if planned is None:
        planned = planned_weights()
    cells = [tuple(c) for c in cells]
    n = len(cells)
    if n == 0:
        raise ValueError("case_weights: empty")
    if pool_zero:
        pooled = collections.defaultdict(float)
        for (s, sf, b), w in planned.items():
            if b == "zero":
                pooled[("__all__", "__all__", "zero")] += w
            else:
                pooled[(s, sf, b)] += w
        planned = dict(pooled)
        cells = [("__all__", "__all__", "zero") if b == "zero" else (s, sf, b) for s, sf, b in cells]

    extra = sorted({c for c in cells if c not in planned})
    if extra:
        raise UnplannedCellError(f"unplanned observed cells: {[list(x) for x in extra]}")

    observed = collections.Counter(cells)
    counts_for_collapse = {c: observed.get(c, 0) for c in set(planned) | set(observed)}
    mapping = {c: c for c in counts_for_collapse}
    steps = []
    live = dict(counts_for_collapse)
    if collapse:
        mapping, live, steps = collapse_cells(counts_for_collapse, min_n=min_n)
        cells = [mapping[c] for c in cells]
        observed = collections.Counter(cells)

    planned_collapsed = collections.defaultdict(float)
    for cell, w in planned.items():
        planned_collapsed[mapping.get(cell, cell)] += w

    used = {c: planned_collapsed[c] for c in observed if planned_collapsed.get(c, 0) > 0}
    dropped = sorted(c for c, w in planned_collapsed.items() if w > 0 and observed.get(c, 0) == 0)
    sw = sum(used.values())
    if sw <= 0:
        raise ValueError("case_weights: no planned mass remains after collapse")
    wts = [(used[c] / sw) / observed[c] for c in cells]
    return wts, {
        "mode": "planned",
        "renormalised": bool(dropped),
        "dropped_empty_after_collapse": [list(x) for x in dropped],
        "collapse_steps": _ser_steps(steps),
        "collapsed_cells": [list(c) for c in cells],
        "cell_counts": {str(list(c)): n_c for c, n_c in sorted(observed.items())},
        "cell_weights_used": {str(list(c)): used[c] / sw for c in used},
        "n": n,
        "weight_sum": sum(wts),
        "pool_zero": pool_zero,
    }


def equal_weights(n):
    if n <= 0:
        raise ValueError("equal_weights: n must be positive")
    return [1.0 / n] * n


def _ser_steps(steps):
    return [{"from": list(s["from"]), "to": list(s["to"]), "n_moved": s["n_moved"]} for s in steps]
