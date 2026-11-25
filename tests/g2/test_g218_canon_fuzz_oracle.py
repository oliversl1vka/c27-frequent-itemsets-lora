"""D011-22 canon fuzz oracle vs det5.cnorm5 / verify4.canon_cell5 memo and flagged-set monotonicity."""
import decimal
import hashlib
import os
import random
import re
import sys
import types
import unicodedata
from decimal import Decimal, InvalidOperation

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")

NUM = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")
THOU = re.compile(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?")
SPTHOU = re.compile(r"[-+]?\d{1,3}([ \u00a0\u202f\u2009]\d{3})+([.,]\d+)?")
EUTHOU = re.compile(r"[-+]?\d{1,3}(\.\d{3})+(,\d+)?")
EUDEC = re.compile(r"[-+]?\d*,\d+")
_APOST_THOU = re.compile(r"^[-+]?\d{1,3}('\d{3})+([.,]\d+)?$")
_APOST_TO_ASCII = str.maketrans({0x2019: "'", 0x02BC: "'", 0x2032: "'", 0x2018: "'", 0xFF07: "'"})
MINUS5 = dict.fromkeys(map(ord, "\u2212\u2010\u2011\u2012\u2013\u2014\ufe63\uff0d"), "-")
MISSING = {"", "?", "n/a", "na", "null", "none", "-", "nan"}


def _ref_num(s):
    if NUM.fullmatch(s):
        try:
            ctx = decimal.Context(
                prec=15,
                rounding=decimal.ROUND_HALF_EVEN,
                Emax=decimal.MAX_EMAX,
                Emin=decimal.MIN_EMIN,
            )
            d = Decimal(s).normalize(ctx)
            if d.is_finite() and abs(d.adjusted()) > 1000:
                return str(d).lower()
            s = format(d, "f")
            if "." in s:
                s = s.rstrip("0").rstrip(".")
            if s in ("-0", "+0"):
                s = "0"
        except (InvalidOperation, ValueError):
            pass
    return s


def ref_cnorm5(v, eu=False):
    s = unicodedata.normalize("NFKC", str(v)).strip().strip("'\"").strip()
    s = re.sub(r"\s+", " ", s).casefold()
    s_ap = s.translate(_APOST_TO_ASCII)
    if _APOST_THOU.fullmatch(s_ap):
        s = s_ap.replace("'", "")
    s2 = s.translate(MINUS5)
    if s2 != s:
        if any(ch.isdigit() for ch in s2):
            s = s2
    if SPTHOU.fullmatch(s):
        s = re.sub(r"[ \u00a0\u202f\u2009]", "", s)
    if not eu:
        if THOU.fullmatch(s):
            s = s.replace(",", "")
    else:
        if EUTHOU.fullmatch(s):
            s = s.replace(".", "").replace(",", ".")
        elif EUDEC.fullmatch(s):
            s = s.replace(",", ".")
        elif THOU.fullmatch(s):
            s = s.replace(",", "")
    return _ref_num(s)


def _stub_hub():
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


def _load_g2():
    for name in list(sys.modules):
        if name.startswith("g2_") or name.startswith("c27") or name == "canon_memo":
            del sys.modules[name]
    _stub_hub()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det3 as D3
    import g2_det4 as D4
    import g2_det5 as D5
    import g2_verify4 as V4

    return D3, D4, D5, V4


@pytest.fixture(scope="module")
def g2mods():
    return _load_g2()


def _fuzz_strings(n, seed):
    rng = random.Random(seed)
    digits = "0123456789０１２３４５６７８９٠١٢٣٤٥٦٧٨٩"
    seps = ["", ",", ".", "'", "\u2019", "\u02bc", "\u2032", " ", "\u00a0", "\u202f", "\u2009"]
    minus = ["-", "\u2212", "\u2013", "\uff0d"]
    letters = "abcXYZé"
    out = []
    for i in range(n):
        kind = rng.randint(0, 11)
        if kind == 0:
            s = rng.choice(minus) + "".join(rng.choice(digits) for _ in range(rng.randint(1, 45)))
        elif kind == 1:
            s = "1" + rng.choice(seps) + "234" + rng.choice(seps) + "567"
        elif kind == 2:
            s = rng.choice(["1.500,25", "1,500.25", "12'345.5", "12\u2019345.5"])
        elif kind == 3:
            s = rng.choice(letters) * rng.randint(1, 8)
        elif kind == 4:
            s = '"' + rng.choice(letters) + '"'
        elif kind == 5:
            s = "1e" + str(rng.randint(-30, 30))
        elif kind == 6:
            s = "0." + "0" * rng.randint(0, 5) + "123"
        elif kind == 7:
            s = unicodedata.normalize("NFD", rng.choice(["Café", "NAÏVE", "1.0"]))
        elif kind == 8:
            s = "rock\u2019n\u2019roll"
        elif kind == 9:
            s = ""
        elif kind == 10:
            s = rng.choice(minus)
        else:
            s = str(rng.random())
        out.append(s)
    return out


@pytest.mark.parametrize("eu", [False, True])
def test_cnorm5_matches_reference_oracle(g2mods, eu):
    _, _, D5, _ = g2mods
    corpus = _fuzz_strings(20_000, 218022)
    for s in corpus:
        assert D5.cnorm5(s, eu) == ref_cnorm5(s, eu), (s, eu)


def test_memo_wrapped_equals_unwrapped(g2mods):
    _, _, D5, V4 = g2mods
    corpus = _fuzz_strings(20_000, 218023)
    for s in corpus:
        for eu in (False, True):
            assert D5.cnorm5(s, eu) == D5.cnorm5.__wrapped__(s, eu)
            assert V4.canon_cell5(s, eu) == V4.canon_cell5.__wrapped__(s, eu)


def test_memo_cache_boundary_and_non_str(g2mods):
    import canon_memo

    _, _, D5, V4 = g2mods
    corpus = _fuzz_strings(500, 218024)
    old_max = canon_memo._MAX_CACHE
    try:
        canon_memo._MAX_CACHE = 7
        for _ in range(40):
            D5.cnorm5.cache_clear()
            V4.canon_cell5.cache_clear()
            for s in corpus:
                for eu in (False, True):
                    assert D5.cnorm5(s, eu) == D5.cnorm5.__wrapped__(s, eu)
                    assert V4.canon_cell5(s, eu) == V4.canon_cell5.__wrapped__(s, eu)
        for v in (1, 3.14, Decimal("1.5"), None):
            for eu in (False, True):
                assert D5.cnorm5(v, eu) == D5.cnorm5.__wrapped__(v, eu)
                assert V4.canon_cell5(v, eu) == V4.canon_cell5.__wrapped__(v, eu)
    finally:
        canon_memo._MAX_CACHE = old_max


def test_cnorm5_unchanged_under_low_decimal_prec(g2mods):
    _, _, D5, _ = g2mods
    corpus = _fuzz_strings(2000, 218025)
    D5.cnorm5.cache_clear()
    baseline = { (s, eu): D5.cnorm5(s, eu) for s in corpus for eu in (False, True) }
    saved = decimal.getcontext()
    try:
        decimal.setcontext(decimal.Context(prec=5, rounding=decimal.ROUND_DOWN))
        D5.cnorm5.cache_clear()
        for s in corpus:
            for eu in (False, True):
                assert D5.cnorm5(s, eu) == baseline[(s, eu)]
    finally:
        decimal.setcontext(saved)


def test_unicode_apostrophe_thousands(g2mods):
    _, _, D5, V4 = g2mods
    cases = ["1'234", "12'345.5", "-1'234'567"]
    for ap in ("'", "\u2019", "\u02bc", "\u2032"):
        for base in cases:
            u = base.replace("'", ap)
            assert D5.cnorm5(u) == D5.cnorm5(base)
            assert V4.canon_cell5(u) == V4.canon_cell5(base)
    rock = "rock\u2019n\u2019roll"
    assert D5.cnorm5(rock) == D5.cnorm5.__wrapped__(rock, False)


def _flagged_rows_train(train_rows, hold_keys, rowkeys_fn):
    flagged = set()
    for i, row in enumerate(train_rows):
        if rowkeys_fn(row) & hold_keys:
            flagged.add(i)
    return flagged


def _flagged_table_train(train_tables, hold_tabs, tablekeys_fn):
    flagged = set()
    for i, rows in enumerate(train_tables):
        if tablekeys_fn(rows) & hold_tabs:
            flagged.add(i)
    return flagged


def _flagged_tx_train(train_caps, hold_tx, txkeys_fn):
    flagged = set()
    for i, cap in enumerate(train_caps):
        if txkeys_fn(cap, []) & hold_tx:
            flagged.add(i)
    return flagged


def test_final_flagged_set_monotonicity(g2mods):
    D3, D4, D5, _ = g2mods
    rng = random.Random(218026)
    hold_tables = []
    train_tables = []
    for _ in range(1500):
        nrows = rng.randint(3, 6)
        hold_tables.append(
            [[rng.choice("abcdef0123456789") for _ in range(rng.randint(3, 5))] for __ in range(nrows)]
        )
    for _ in range(1800):
        base = rng.choice(hold_tables)
        op = rng.randint(0, 7)
        if op == 0:
            train_tables.append([list(r) for r in base])
        elif op == 1:
            train_tables.append([[c.upper() if isinstance(c, str) else c for c in r] for r in base])
        elif op == 2:
            train_tables.append([list(reversed(r)) for r in base])
        elif op == 3:
            dup = [list(r) for r in base]
            dup[-1] = dup[-1][:-1] + ["NEARMISS"]
            train_tables.append(dup)
        elif op == 4:
            train_tables.append([["a", "b"], ["c", "d"]])
        elif op == 5:
            t = [list(r) for r in base]
            if t and t[0]:
                t[0][0] = str(t[0][0]) + " "
            train_tables.append(t)
        elif op == 6:
            train_tables.append([[r[1], r[0], r[2]] if len(r) > 2 else list(r) for r in base])
        else:
            train_tables.append([list(r) for r in base])

    assert len(hold_tables) + len(train_tables) >= 3000

    kh5 = set()
    kt5 = set()
    kx5 = set()
    for ht in hold_tables:
        kh5 |= D5.union_rowkeys(ht)[0]
        kt5 |= D5.union_tablekeys(ht)
        kx5 |= D5.txkeys([c for r in ht for c in r[:3]], [])

    kh3 = set()
    kt3 = set()
    kx3 = set()
    for ht in hold_tables:
        kh3 |= D3.rowkeys(ht)[0]
        kt3 |= D3.tablekeys(ht)
        kx3 |= D3.txkeys([c for r in ht for c in r[:3]], [])

    kh4 = set()
    kt4 = set()
    kx4 = set()
    for ht in hold_tables:
        kh4 |= D4.rowkeys(ht)[0]
        kt4 |= D4.tablekeys(ht)
        kx4 |= D4.txkeys([c for r in ht for c in r[:3]], [])

    f5 = _flagged_table_train(train_tables, kt5, lambda rows: D5.union_tablekeys(rows))
    f3 = _flagged_table_train(train_tables, kt3, D3.tablekeys)
    f4 = _flagged_table_train(train_tables, kt4, D4.tablekeys)
    assert f5 >= f3 | f4

    f5r = set()
    f3r = set()
    f4r = set()
    for i, tt in enumerate(train_tables):
        for row in tt:
            if D5.union_rowkeys([row])[0] & kh5:
                f5r.add(i)
                break
        for row in tt:
            if D3.rowkeys([row])[0] & kh3:
                f3r.add(i)
                break
        for row in tt:
            if D4.rowkeys([row])[0] & kh4:
                f4r.add(i)
                break
    assert f5r >= f3r | f4r

    caps = [[c for r in ht for c in r[:3]] for ht in hold_tables]
    f5x = _flagged_tx_train(caps, kx5, D5.union_txkeys)
    f3x = _flagged_tx_train(caps, kx3, D3.txkeys)
    f4x = _flagged_tx_train(caps, kx4, D4.txkeys)
    assert f5x >= f3x | f4x


def test_num_huge_exponent_bounded():
    import time
    _D3, _D4, D5, _V4 = _load_g2()
    t = time.time()
    a = D5.cnorm5("1e99999999999")
    b = D5.cnorm5("10e99999999998")
    assert a == b and len(a) < 40 and time.time() - t < 1.0
    assert D5.cnorm5("1e5") == "100000"


def test_verify4_final_flagged_set_monotonicity(g2mods):
    """verify4 union (V2/V3/v5) flags a superset of TRAIN tables flagged by V2-only or V3-only keys (hunt 5 H5-5)."""
    _D3, _D4, _D5, V4 = g2mods
    V2, V3 = V4.V2, V4.V3
    rng = random.Random(218027)
    hold = [[[rng.choice("abcdef0123456789") for _ in range(rng.randint(3, 5))] for __ in range(rng.randint(3, 6))]
            for _ in range(800)]
    train = []
    for _ in range(1000):
        base = rng.choice(hold)
        op = rng.randint(0, 4)
        if op == 0:
            train.append([list(r) for r in base])
        elif op == 1:
            train.append([[c.upper() for c in r] for r in base])
        elif op == 2:
            train.append([list(reversed(r)) for r in base])
        elif op == 3:
            train.append([[c + " " for c in r] for r in base])
        else:
            train.append([["zz", "yy"], ["xx", "ww"]])

    def v2rows(rows):
        return {V2.vrow(r) for r in rows if V2.vrow(r)}

    def v3rows(rows):
        out = set()
        for r in rows:
            out |= V3.vrows(r)
        return out

    hu, h2, h3 = set(), set(), set()
    tu, t2, t3 = set(), set(), set()
    for t in hold:
        hu |= V4.union_vrowset(t); h2 |= v2rows(t); h3 |= v3rows(t)
        tu |= V4.union_vtables(t); t2 |= V2.vtables(t); t3 |= V3.vtables(t)
    fu = {i for i, t in enumerate(train) if V4.union_vrowset(t) & hu}
    f2 = {i for i, t in enumerate(train) if v2rows(t) & h2}
    f3 = {i for i, t in enumerate(train) if v3rows(t) & h3}
    assert fu >= f2 | f3 and len(fu) > 0
    gu = {i for i, t in enumerate(train) if V4.union_vtables(t) & tu}
    g2 = {i for i, t in enumerate(train) if V2.vtables(t) & t2}
    g3 = {i for i, t in enumerate(train) if V3.vtables(t) & t3}
    assert gu >= g2 | g3


def test_float_export_artifacts_merge_both_passes(g2mods):
    _D3, _D4, D5, V4 = g2mods
    for a, b in [("0.30000000000000004", "0.3"), ("1.0000000000000001", "1"), ("2.675000000000000", "2.675")]:
        assert D5.cnorm5(a) == D5.cnorm5(b)
        assert V4.canon_cell5(a) == V4.canon_cell5(b)
    assert D5.cnorm5("0.31") != D5.cnorm5("0.3")
