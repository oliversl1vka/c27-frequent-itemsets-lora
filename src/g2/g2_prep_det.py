"""C27-G2-17: deterministic prep_table for the G2 leakage gate.

build_bundle.prep_table is nondeterministic when numeric columns with >20 distinct
values contain NaN strings: float('nan') is unordered and hashed by object identity
(Python >= 3.10), so quantile edges and bin labels vary per call. This module matches
BB.prep_table on NaN-free input and treats NaN numeric tokens as missing before bin edges
are computed.
"""
import math

import build_bundle as BB


def prep_table_det(headers, rows, stats):
    """TASK_SPEC §3 + §3.5 steps 1-3 on the full table -> (cols, rows) or None."""
    if not rows or len(headers) < 2:
        stats["tab_too_small"] += 1
        return None
    hdr = [BB.nfc(str(h)) for h in headers]
    if sum(bool(BB.YEAR.match(h)) for h in hdr) >= 0.5 * len(hdr):
        stats["tab_crosstab"] += 1
        return None
    cols = list(zip(*rows)) if rows else []
    clean = []
    for c in cols:
        v = [
            None
            if (x is None or str(x).strip().casefold() in BB.MISSING)
            else BB.nfc(str(x))
            for x in c
        ]
        clean.append(v)
    for v in clean:
        if any(x is not None and x.casefold() in BB.TOTAL for x in v):
            stats["tab_totals_row"] += 1
            return None
    keep_c, keep_v = [], []
    for h, v in zip(hdr, clean):
        nm = [x for x in v if x is not None]
        d = set(nm)
        if len(d) < 2:
            stats["col_constant"] += 1
            continue
        if BB.ID_RE.search(h) or (
            len(nm) >= 20 and len(d) / len(nm) >= 0.9 and not BB._numeric(d)
        ):
            stats["col_idlike"] += 1
            continue
        if len(d) > 20:
            if not BB._numeric(d):
                stats["col_card_gt20"] += 1
                continue
            v = [
                None
                if x is None
                else (None if math.isnan(float(x)) else x)
                for x in v
            ]
            nm = [x for x in v if x is not None]
            if not nm:
                stats["col_constant"] += 1
                continue
            f = sorted(float(x) for x in nm)
            n = len(f)
            edges = sorted(
                set(
                    BB.sig3(f[min(n - 1, int(q * n))])
                    for q in (0.25, 0.5, 0.75)
                )
                | {BB.sig3(f[0]), BB.sig3(f[-1])}
            )
            if len(edges) < 2:
                stats["col_constant"] += 1
                continue

            def lab(x, e=edges):
                x = float(x)
                for a, b in zip(e[:-2], e[1:-1]):
                    if x < b:
                        return f"[{BB.fmt(a)},{BB.fmt(b)})"
                return f"[{BB.fmt(e[-2])},{BB.fmt(e[-1])}]"

            v = [None if x is None else lab(x) for x in v]
            stats["col_binned"] += 1
            if BB.ID_RE.search(h):
                continue
        v = [None if (x is not None and len(f"{h}={x}") > 64) else x for x in v]
        if len({x for x in v if x is not None}) < 2:
            stats["col_constant"] += 1
            continue
        keep_c.append(h)
        keep_v.append(v)
    if len(keep_c) < 3:
        stats["tab_lt3_cols"] += 1
        return None
    return keep_c, [list(r) for r in zip(*keep_v)]
