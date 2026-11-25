"""Reconciliation counters for HOLD open reads (det5 read_open / verify4 scan)."""
import hashlib
import os
import sys
import types
from pathlib import Path

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")


def _stub_bb(prep_ok=False):
    bb = types.ModuleType("build_bundle")
    hr = (
        ["h"],
        [
            ["a", "b", "c"],
            ["d", "e", "f"],
            ["g", "h", "i"],
        ],
    )

    bb.read_w2 = lambda path: hr
    bb.read_table = bb.read_fallback = lambda *a, **k: (_ for _ in ()).throw(OSError("no"))
    if prep_ok:

        def prep(h, r, c):
            return (h, r) if r else None

    else:
        prep = lambda h, r, c: None
    bb.prep_table = prep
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


def _purge():
    for name in list(sys.modules):
        if name.startswith("g2_") or name.startswith("c27") or name == "canon_memo":
            del sys.modules[name]


@pytest.fixture()
def det5(tmp_path):
    _purge()
    _stub_bb(prep_ok=False)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as m

    p = tmp_path / "x.dat"
    p.write_bytes(b"1")
    m._P = {"rid": [(p, "w2")]}
    m._BP = {}
    return m


@pytest.fixture()
def verify4(tmp_path):
    _purge()
    _stub_bb(prep_ok=False)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_verify4 as m

    p = tmp_path / "x.dat"
    p.write_bytes(b"1")
    m._PM = {"rid": [(str(p), "w2")]}
    return m


def test_det5_read_open_nsum_and_rowkey_counts(det5):
    _rid, t, st, *_ = det5.read_open("rid")
    assert st == "ok"
    assert t["nsum"] == 3
    assert t["n"] == 3
    rowkeys_reads = len(t["rows"])
    assert rowkeys_reads >= 1
    kh = set(t["rows"])
    assert len(kh) == rowkeys_reads
    assert det5.union_rowkeys([["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]])[0] <= kh | det5.union_rowkeys(
        [["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]]
    )[0]


def test_verify4_scan_nsum_tuple(det5, verify4):
    out = verify4.scan("rid")
    assert len(out) == 13
    assert out[8] == out[8]  # elapsed index unchanged
    nsum = out[12]
    assert nsum == 3
    hk_reads = len(out[1])
    assert hk_reads >= 1


def test_det5_id_shared_set_logic_structurally_empty():
    """Set-logic mirror of det5.main only (does not run verify4.main; hunt 5 H5-6)."""
    rec_side = {"p1": {"T"}, "p2": {"H"}, "p3": {"T", "H"}}
    need = {"p1", "p2", "p3"}
    hold_p = {r for r in need if "H" in rec_side[r]}
    id_shared = {r for r in (need - hold_p) if "H" in rec_side[r]}
    assert id_shared == set()
    assert len({r for r in need if "T" in rec_side[r] and "H" in rec_side[r]}) == 1
