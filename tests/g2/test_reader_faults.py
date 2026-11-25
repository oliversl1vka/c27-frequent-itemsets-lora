"""Reader fault injection and independent rowcount (D011-22 item 3)."""
import hashlib
import os
import sys
import types
from pathlib import Path

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
FIX = Path(__file__).resolve().parent / "fixtures" / "reader_faults"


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


@pytest.fixture()
def det5():
    for name in list(sys.modules):
        if name.startswith("g2_det") or name.startswith("c27"):
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as m

    return m


@pytest.fixture()
def verify4():
    for name in list(sys.modules):
        if name.startswith("g2_verify") or name.startswith("c27"):
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_verify4 as m

    return m


def _patch_readers(monkeypatch, mod, which, exc):
    import build_bundle as BB

    hr = (["h"], [["a", "b"], ["c", "d"], ["e", "f"]])

    def _ok(path):
        return hr

    def _boom(path):
        raise exc

    for name in ("read_w2", "read_table", "read_fallback"):
        monkeypatch.setattr(BB, name, _ok if name != which else _boom)


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
@pytest.mark.parametrize("which", ["read_w2", "read_table", "read_fallback"])
def test_memory_error_fail_closed(request, mod_fixture, which, tmp_path, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    p = tmp_path / "t.csv"
    p.write_text("a,b\n1,2\n3,4\n5,6\n", encoding="utf-8")
    _patch_readers(monkeypatch, mod, which, MemoryError)
    if mod_fixture == "det5":
        mod._P = {"rid": [(p, "w2")]}
        mod._BP = {}
        rid, payload, status, _el, pbb, pall = mod.read_open("rid", need_prim=True)
        assert status == "oom"
        assert payload is None
        assert pbb is True and pall is True
        c = mod.collections.Counter()
        oc = mod._open_outcome_counts("H", status, payload)
        for k, v in oc.items():
            if k == "_trainside_drop_unread":
                continue
            c[k] += v
        assert c["STOP_hold_open_unread"] == 1
        assert c["open_oom_H"] == 1
    else:
        mod._PM = {"rid": [(str(p), "w2")]}
        out = mod.scan("rid", need_prim=True)
        assert out[4] == 0 and out[9] is True


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
@pytest.mark.parametrize("which", ["read_w2", "read_table", "read_fallback"])
def test_timeout_error_fail_closed(request, mod_fixture, which, tmp_path, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    p = tmp_path / "t.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    _patch_readers(monkeypatch, mod, which, TimeoutError)
    if mod_fixture == "det5":
        mod._P = {"rid": [(p, "w2")]}
        mod._BP = {}
        rid, payload, status, _el, pbb, pall = mod.read_open("rid", need_prim=True)
        assert status == "timeout"
        assert payload is None
        assert pbb is True and pall is True
        c = mod.collections.Counter()
        oc = mod._open_outcome_counts("H", status, payload)
        for k, v in oc.items():
            if k != "_trainside_drop_unread":
                c[k] += v
        assert c["STOP_hold_open_unread"] == 1
        assert c["open_timeout_H"] == 1
    else:
        mod._PM = {"rid": [(str(p), "w2")]}
        out = mod.scan("rid", need_prim=True)
        assert out[4] == 0 and out[9] is True


def test_det5_partial_reader_ok(det5, tmp_path, monkeypatch):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("x\n1\n2\n3\n", encoding="utf-8")
    hr = (["h"], [["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]])

    BB.read_w2 = lambda path: (_ for _ in ()).throw(RuntimeError("bad"))
    BB.read_table = lambda path: hr
    BB.read_fallback = lambda path: (_ for _ in ()).throw(RuntimeError("bad"))
    BB.prep_table = lambda *a, **k: None
    det5._P = {"rid": [(p, "w1b")]}
    det5._BP = {}
    rid, payload, status, _el, _pbb, _pall = det5.read_open("rid", need_prim=False)
    assert status == "ok"
    # D011-27 B5 class B: the tolerant reader now also reads this one-column file (tbl + tol).
    assert payload["nread"] == 2


def test_verify4_partial_reader_ok(verify4, tmp_path, monkeypatch):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("x\n1\n", encoding="utf-8")
    hr = (["h"], [["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]])
    BB.read_w2 = lambda path: (_ for _ in ()).throw(RuntimeError("bad"))
    BB.read_table = lambda path: hr
    BB.read_fallback = lambda path: (_ for _ in ()).throw(RuntimeError("bad"))
    BB.prep_table = lambda *a, **k: None
    verify4._PM = {"rid": [(str(p), "w1b")]}
    out = verify4.scan("rid", need_prim=False)
    assert out[4] >= 1


def test_det5_rowcount_short_hold(det5, tmp_path, monkeypatch):
    import build_bundle as BB
    import g2_readers_g2 as RG

    p = tmp_path / "wide.csv"
    lines = ["a,b"] + [f"{i},{i+1}" for i in range(0, 200, 2)]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    short_rows = [["a", "b"], ["1", "2"]]

    def tol_short(txt, name):
        return ([("pad", ["a", "b"], short_rows)], True, "delim")

    monkeypatch.setattr(RG, "read_tolerant_text", tol_short)
    BB.read_w2 = lambda path: (["h"], short_rows)
    BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.prep_table = lambda *a, **k: None
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, _el, _pbb, _pall = det5.read_open("rid", need_prim=False)
    assert status == "ok"
    assert payload["rc_checked"] == 1
    assert payload["rc_short"] == 1
    c = det5.collections.Counter({"STOP_hold_reader_rowcount_short": 0})
    if payload["rc_short"] > 0:
        c["STOP_hold_reader_rowcount_short"] += 1
    assert c["STOP_hold_reader_rowcount_short"] == 1


@pytest.mark.parametrize(
    "name,expect",
    [
        ("sample.csv", 3),
        ("sample.tsv", 3),
        ("sample.csv.gz", 3),
        ("blank_lines.csv", 2),
        ("quoted_multiline.csv", 2),
    ],
)
def test_independent_rowcount_fixtures(det5, name, expect):
    path = FIX / name
    if not path.exists():
        pytest.skip(f"missing fixture {path}")
    assert det5._independent_rowcount(path) == expect


def test_independent_rowcount_xlsx_none(det5, tmp_path):
    p = tmp_path / "book.xlsx"
    p.write_bytes(b"PK")
    assert det5._independent_rowcount(p) is None


def test_verify_indep_rows_matches_det(det5, verify4, tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("h1,h2\n v1 , v2 \n\nx,y\n", encoding="utf-8")
    assert det5._independent_rowcount(p) == verify4._v_indep_rows(p)
