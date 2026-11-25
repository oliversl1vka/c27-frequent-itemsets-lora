"""C27-G2-14: memoised det5 union key builders are materially faster on repetitive tables."""
import hashlib
import os
import random
import sys
import time
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")


def _stub_hub_imports():
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: ((), None)
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    sys.modules["build_bundle"] = bb
    parse = types.ModuleType("c27.parse")
    parse.parse_fdc_ingredients = lambda text: ([], [], None)
    parse.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse
    sig = types.ModuleType("sig")
    sig.sig = lambda h, rows: {"canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]}
    sys.modules["sig"] = sig


def _load_det5():
    for name in list(sys.modules):
        if name.startswith("g2_det") or name.startswith("c27") or name == "canon_memo":
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as D5

    return D5


def _repetitive_table(nrows=200_000, ncols=20, n_distinct=40, seed=99):
    rng = random.Random(seed)
    vocab = [f"cell_{i}_{rng.randint(0, 9999)}" for i in range(n_distinct)]
    return [[rng.choice(vocab) for _ in range(ncols)] for _ in range(nrows)]


def _union_keys(D5, rows):
    rk, _ = D5.union_rowkeys(rows)
    tk = D5.union_tablekeys(rows)
    return rk, tk


def test_det5_union_keys_memo_speed():
    rows = _repetitive_table()

    D5 = _load_det5()
    memo_rk, memo_tk = _union_keys(D5, rows)

    D5.D3.cnorm = D5.D3.cnorm.__wrapped__
    D5.D4.cnorm = D5.D4.cnorm.__wrapped__
    D5.cnorm5 = D5.cnorm5.__wrapped__

    t0 = time.perf_counter()
    raw_rk, raw_tk = _union_keys(D5, rows)
    t_raw = time.perf_counter() - t0

    D5 = _load_det5()
    t1 = time.perf_counter()
    memo_rk2, memo_tk2 = _union_keys(D5, rows)
    t_memo = time.perf_counter() - t1

    assert memo_rk == raw_rk and memo_tk == raw_tk
    assert memo_rk2 == raw_rk and memo_tk2 == raw_tk

    ratio = t_raw / t_memo if t_memo > 0 else float("inf")
    assert ratio >= 3.0, f"expected >=3x speedup, got {ratio:.2f}x (raw={t_raw:.2f}s memo={t_memo:.2f}s)"
