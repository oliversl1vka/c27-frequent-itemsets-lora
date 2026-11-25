"""C27-G2-14: memoised canon helpers are byte-identical to originals on all key builders."""
import hashlib
import os
import random
import sys
import types
import unicodedata
from decimal import Decimal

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


def _purge_g2():
    for name in list(sys.modules):
        if (
            name.startswith("g2_det")
            or name.startswith("g2_verify")
            or name == "canon_memo"
            or name.startswith("c27")
        ):
            del sys.modules[name]


def _load_g2():
    _purge_g2()
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det3 as D3
    import g2_det4 as D4
    import g2_det5 as D5
    import g2_verify2 as V2
    import g2_verify3 as V3
    import g2_verify4 as V4

    return D3, D4, D5, V2, V3, V4


@pytest.fixture()
def g2mods():
    return _load_g2()


def _sha_keys_blob(parts):
    h = hashlib.sha256()
    for label, payload in sorted(parts, key=lambda x: x[0]):
        h.update(label.encode())
        if isinstance(payload, set):
            for item in sorted(payload, key=lambda b: (len(b), b)):
                h.update(item)
        elif isinstance(payload, tuple):
            for item in payload:
                if isinstance(item, set):
                    for b in sorted(item, key=lambda x: (len(x), x)):
                        h.update(b)
                else:
                    h.update(repr(item).encode())
        else:
            h.update(repr(payload).encode())
    return h.hexdigest()


def _det_snapshot(D3, D4, D5, rows, cap=None, full=None):
    cap = cap if cap is not None else ["ing_a", "ing_b", "ing_c"]
    full = full if full is not None else []
    keys_chunk, cols_chunk, vocab_chunk = set(), set(), 0
    vocab_chunk = D5._key_rows_chunked(rows, keys_chunk, cols_chunk, vocab_chunk)
    return {
        "d3_row": D3.rowkeys(rows),
        "d3_tab": D3.tablekeys(rows),
        "d3_tx": D3.txkeys(cap, full),
        "d4_row": D4.rowkeys(rows),
        "d4_tab": D4.tablekeys(rows),
        "d4_tx": D4.txkeys(cap, full),
        "d5_ur": D5.union_rowkeys(rows),
        "d5_ut": D5.union_tablekeys(rows),
        "d5_ux": D5.union_txkeys(cap, full),
        "d5_col": D5.colkeys_from_rows(rows),
        "d5_chunk": (keys_chunk, cols_chunk, vocab_chunk),
    }


def _verify_snapshot(V2, V3, V4, rows, cap=None):
    cap = cap if cap is not None else ["ing_a", "ing_b", "ing_c"]
    v2_rows = {V2.vrow(r) for r in rows if V2.vrow(r)}
    return {
        "v2_tab": V2.vtables(rows),
        "v2_tx": V2.vtx(cap),
        "v2_rows": v2_rows,
        "v3_rows": V3.vrowset(rows),
        "v3_tab": V3.vtables(rows),
        "v3_tx": V3.vtx(cap),
        "v4_rows": V4.union_vrowset(rows),
        "v4_tab": V4.union_vtables(rows),
        "v4_tx": V4.union_vtx(cap),
        "v4_col": V4.vcolkeys(rows),
    }


def _snapshot_all(mods, rows, cap=None, full=None):
    D3, D4, D5, V2, V3, V4 = mods
    out = {}
    out.update(_det_snapshot(D3, D4, D5, rows, cap, full))
    out.update(_verify_snapshot(V2, V3, V4, rows, cap))
    return out


def _use_unwrapped(mods):
    D3, D4, D5, V2, V3, V4 = mods
    D3.cnorm = D3.cnorm.__wrapped__
    D4.cnorm = D4.cnorm.__wrapped__
    D5.cnorm5 = D5.cnorm5.__wrapped__
    V2.canon_cell = V2.canon_cell.__wrapped__
    V3.canon_cell = V3.canon_cell.__wrapped__
    V4.canon_cell5 = V4.canon_cell5.__wrapped__
    for fn in (D3.cnorm, D4.cnorm, D5.cnorm5, V2.canon_cell, V3.canon_cell, V4.canon_cell5):
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()


def _compare_snap(a, b):
    for k in a:
        assert a[k] == b[k], k
        if isinstance(a[k], set):
            blob = sorted(a[k], key=lambda x: (len(x), x))
            assert hashlib.sha256(b"".join(blob)).hexdigest() == hashlib.sha256(
                b"".join(sorted(b[k], key=lambda x: (len(x), x)))
            ).hexdigest()


def _selftest_tables():
    w = ["Café Noir", "Zubrovka", "1.0", "  Tor  ", "Qua'rin"]
    alt = [unicodedata.normalize("NFD", "CAFÉ NOIR"), "zubrovka", "1", '"tor"', "QUA'RIN"]
    perm = [alt[3], alt[0], alt[4], alt[2], alt[1]]
    t1 = [["x", "1.0", "a"], ["y", "2", "b"], ["z", "3", "c"]]
    t2 = [[r[2], r[0], r[1].replace(".0", "")] for r in t1]
    vt = [["a", "", ""], ["b", "", ""], ["c", "", ""]]
    raw_unprep = [["A", "1", "x"], ["B", "2", "y"], ["C", "3", "z"], ["D", "4", "w"]]
    shared_col_rows = [["p", "q", "r", "s"], ["p", "q", "t", "u"], ["p", "q", "v", "w"]]
    r_v1 = [["a", "b", "1  000"], ["a", "b", "1 000"], ["a", "b", "1\t000"]]
    return [
        w,
        alt,
        perm,
        t1,
        t2,
        vt,
        raw_unprep,
        shared_col_rows,
        r_v1 * 3,
        [["a", "b", "1,5"], ["a", "b", "x"], ["a", "b", "y"]],
        [["a", "b", "\u2212"], ["c", "d", "e"], ["f", "g", "h"]],
    ]


def _fuzz_cell(rng):
    SPACES = [" ", "\t", "\u00a0", "\u202f", "\u2009"]
    DASHES = ["\u2212", "\u2013", "\u2014", "-"]
    base = rng.choice(["café", "1.5", "1,000", "1'000", "1.500,25", "na", ""])
    op = rng.randint(0, 12)
    if op == 0:
        return "".join(SPACES[rng.randint(0, len(SPACES) - 1)] if rng.random() < 0.3 else c for c in base)
    if op == 1:
        return rng.choice(DASHES) + (rng.choice(["1", "000", "5"]) if rng.random() < 0.7 else "")
    if op == 2:
        return "1" + rng.choice(SPACES) + "000"
    if op == 3:
        return "1" + rng.choice(["'", ""]) + "000"
    if op == 4:
        return unicodedata.normalize("NFD" if rng.random() < 0.5 else "NFC", base)
    if op == 5:
        return base.upper() if rng.random() < 0.5 else base.lower()
    if op == 6:
        return '"' + base + '"'
    if op == 7:
        return ""
    if op == 8:
        return rng.choice(DASHES)
    return base


def _fuzz_tables(seed=2027, n=400):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        nrows = rng.randint(1, 5)
        out.append([[_fuzz_cell(rng) for _ in range(rng.randint(2, 5))] for __ in range(nrows)])
    return out


def _edge_pool():
    pool = [
        "",
        "?",
        "n/a",
        "null",
        "nan",
        "-",
        "\u22121",
        "-0",
        "+0",
        "1.0",
        "1,000",
        "1\u00a0000",
        "1\u202f000",
        "1'000",
        "1.500,25",
        "1,5",
        "1.5e2",
        "  tor  ",
        '"quoted"',
        "'apos'",
        unicodedata.normalize("NFKC", "１２３"),
        "ﬁle",
        "Café",
        unicodedata.normalize("NFD", "CAFÉ"),
    ]
    return pool


def _non_str_samples():
    return [None, 0, -1, 3.14, float("nan"), float("inf"), True, False, Decimal("1.500")]


def _big_table(seed=314159, target_bytes=50_000_000, nrows=25_000, ncols=20):
    """~50MB total str payload; heavy repetition + long-tail unique strings."""
    rng = random.Random(seed)
    pool = _edge_pool()
    for i in range(8000):
        pool.append(f"uniq_{i}_{rng.getrandbits(32):08x}_{'x' * rng.randint(0, 40)}")
    heavy = pool[:30]
    tables = []
    total = 0
    rows = []
    non_str = _non_str_samples()
    while len(rows) < nrows:
        row = []
        for _ in range(ncols):
            if rng.random() < 0.02:
                row.append(rng.choice(non_str))
            elif rng.random() < 0.85:
                v = rng.choice(heavy)
            else:
                v = rng.choice(pool)
            if isinstance(v, str):
                total += len(v)
            row.append(v)
        rows.append(row)
        if total >= target_bytes and len(rows) >= 1000:
            break
    return rows


def test_canon_memo_helper():
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    from canon_memo import memo_canon

    def f1(s):
        return str(s).upper()

    g = memo_canon(f1)
    assert g("a") == "A"
    assert g(42) == "42"
    assert g.__wrapped__ is f1
    g.cache_clear()

    def f2(s, eu=False):
        return (s, eu)

    g2 = memo_canon(f2)
    assert g2("x", True) == ("x", True)
    assert g2("x", eu=1) == ("x", True)


@pytest.mark.parametrize("rows", _selftest_tables())
def test_equiv_selftest_tables(g2mods, rows):
    memo = _snapshot_all(g2mods, rows)
    _use_unwrapped(g2mods)
    raw = _snapshot_all(g2mods, rows)
    _compare_snap(memo, raw)


def test_equiv_fuzz_tables():
    for chunk in _fuzz_tables():
        mods = _load_g2()
        memo = _snapshot_all(mods, chunk)
        _use_unwrapped(mods)
        raw = _snapshot_all(mods, chunk)
        _compare_snap(memo, raw)


def test_equiv_big_table(g2mods):
    rows = _big_table()
    memo = _snapshot_all(g2mods, rows)
    blob_m = _sha_keys_blob([(k, v) for k, v in memo.items()])
    _use_unwrapped(g2mods)
    raw = _snapshot_all(g2mods, rows)
    blob_r = _sha_keys_blob([(k, v) for k, v in raw.items()])
    assert blob_m == blob_r
    _compare_snap(memo, raw)
