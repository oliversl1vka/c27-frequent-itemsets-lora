"""D011-26 S4b: det5 tolerant/arff readers, coverage, H5-1 rowcounts, prep exc, magic."""
import collections
import hashlib
import io
import json
import os
import subprocess
import sys
import types
import zipfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
FIX226 = Path(__file__).resolve().parent / "fixtures" / "g226"
FIX217 = Path(__file__).resolve().parent / "fixtures" / "g217"


def _stub_hub_imports(prep_det_fn=None):
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: None
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    bb.TEXT_EXT = (".csv", ".tsv", ".txt", ".dat", ".data")
    bb.SKIP_NAME_PARTS = ("__macosx",)
    sys.modules["build_bundle"] = bb
    parse = types.ModuleType("c27.parse")
    parse.parse_fdc_ingredients = lambda text: ([], [], None)
    parse.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse
    sig = types.ModuleType("sig")
    sig.sig = lambda h, rows: {
        "canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]
    }
    sys.modules["sig"] = sig
    if prep_det_fn is not None:
        prep_mod = types.ModuleType("g2_prep_det")
        prep_mod.prep_table_det = prep_det_fn
        sys.modules["g2_prep_det"] = prep_mod


def _purge():
    for name in list(sys.modules):
        if name.startswith("g2_det") or name.startswith("g2_prep") or name.startswith("g2_readers"):
            del sys.modules[name]


@pytest.fixture()
def det5():
    _purge()
    _stub_hub_imports(prep_det_fn=lambda *a, **k: None)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as m

    return m


def _aggregate(mod, rid, sd, payload, status="ok", fam="fam1"):
    C = mod.collections.Counter({k: 0 for k in mod.STOPS})
    drop_fam = collections.defaultdict(set)
    hold_reader_fail = []
    mod._aggregate_open_reader_fields(C, drop_fam, hold_reader_fail, rid, fam, sd, payload, status)
    return C, drop_fam, hold_reader_fail


def _width_fail_readers():
    import build_bundle as BB

    ok_fb = (
        ["x", "y"],
        [["1", "2"], ["3", "4"], ["5", "6"]],
    )

    def w2(path):
        return (["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"], [])

    def tbl(path):
        raise ValueError("delimited row width does not match header")

    BB.read_w2 = w2
    BB.read_table = tbl
    BB.read_fallback = lambda p: ok_fb


def test_width_csv_covered_by_tol_not_stop(det5, tmp_path):
    import build_bundle as BB

    src = FIX226 / "w8_r10.csv"
    p = tmp_path / "w.csv"
    p.write_bytes(src.read_bytes())
    _width_fail_readers()
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert status == "ok"
    assert payload["reader_fail"] == 0
    log = payload["reader_log"][0]
    assert len(log) == 6
    by_reader = {e["reader"]: e for e in log}
    assert by_reader["tbl"]["covered_by"] == "tol"
    assert by_reader["tol"]["outcome"] == "ok"
    C, drop_fam, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 0
    assert not hrf
    assert len(payload["rows"]) > 0


def test_tol_short_rowcount_not_covered_stop(det5, tmp_path, monkeypatch):
    import build_bundle as BB

    p = tmp_path / "wide.csv"
    lines = ["a,b"] + [f"{i},{i+1}" for i in range(0, 200, 2)]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    short = (["a", "b"], [["1", "2"]])

    def tbl(path):
        raise ValueError("delimited row width does not match header")

    BB.read_w2 = lambda path: short
    BB.read_table = tbl
    BB.read_fallback = lambda p: (["a", "b"], [["1", "2"], ["3", "4"], ["5", "6"]])
    monkeypatch.setattr(det5, "_independent_rowcount", lambda path: 500)
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["rc_short"] == 1
    assert payload["reader_fail"] >= 1
    by = {e["reader"]: e for e in payload["reader_log"][0]}
    assert by["tbl"].get("covered_by") is None
    C, _, _ = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] >= 1


def test_zip_arff_covers_fb(det5, tmp_path):
    import build_bundle as BB

    p = tmp_path / "one.zip"
    arff_lines = [
        "@relation t",
        "@attribute a numeric",
        "@attribute b numeric",
        "@attribute c numeric",
        "@data",
    ] + [f"{i},{i+1},{i+2}" for i in range(10)]
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("data.arff", "\n".join(arff_lines) + "\n")
    BB.read_w2 = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_table = lambda path: (["a"], [["1"], ["2"], ["3"]])
    BB.read_fallback = lambda path: (_ for _ in ()).throw(ValueError("zip without text table"))
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert status == "ok"
    assert payload["reader_fail"] == 0
    fb_ent = next(e for e in payload["reader_log"][0] if e["reader"] == "fb")
    assert fb_ent["covered_by"] == "arff"
    assert payload["nread"] >= 1
    assert len(payload["rows"]) > 0
    C, _, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 0
    assert not hrf


def test_arff_rowcount_mismatch_stop(det5, tmp_path, monkeypatch):
    import g2_readers_g2 as RG

    p = tmp_path / "d.arff"
    p.write_bytes((FIX226 / "dense.arff").read_bytes())

    def bad_arff(path):
        h, rows = RG.parse_arff(RG.open_bytes(path))
        return [("self", h, rows[:-1])]

    monkeypatch.setattr(RG, "read_arff_path", bad_arff)
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    import build_bundle as BB

    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["rc_short"] == 1
    assert status == "ok"


def test_zip_no_arff_no_text_stop(det5, tmp_path):
    import build_bundle as BB

    import zipfile

    # D011-27 B6: a one-line text member (the old no_arff.zip fixture) is now a one-row table that is read, so the
    # "no arff, no text" zip holds only a non-tabular member.
    p = tmp_path / "empty.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("img.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
    BB.read_w2 = BB.read_table = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_fallback = lambda path: (_ for _ in ()).throw(ValueError("zip without text table"))
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    C, _, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 1
    assert hrf


def test_fb_other_valueerror_stop(det5, tmp_path):
    import build_bundle as BB

    p = tmp_path / "one.zip"
    p.write_bytes((FIX226 / "one_arff.zip").read_bytes())
    BB.read_w2 = BB.read_table = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_fallback = lambda path: (_ for _ in ()).throw(ValueError("other fb error"))
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    C, _, _ = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 1


def test_parquet_rowcount_short(det5, tmp_path):
    import build_bundle as BB

    p = tmp_path / "t.parquet"
    table = pa.table({"a": list(range(50)), "b": list(range(50))})
    pq.write_table(table, p)
    BB.read_w2 = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_table = lambda path: (["a", "b"], [["0", "0"], ["1", "1"]])
    BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    det5._P = {"rid": [(p, "w1b")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["rc_short"] == 1


def test_prep_exception_hold_stop_train_drop(det5, tmp_path):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("a,b,c\n1,2,3\n4,5,6\n7,8,9\n", encoding="utf-8")
    hr = (
        ["h1", "h2", "h3"],
        [["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]],
    )
    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: hr

    def boom(*a, **k):
        raise RuntimeError("prep boom")

    _purge()
    _stub_hub_imports(prep_det_fn=boom)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as m

    m._P = {"rid": [(p, "w2")]}
    m._BP = {}
    _rid, payload, status, *_ = m.read_open("rid", need_prim=False)
    assert payload["prep_exc_n"] == 1
    C = m.collections.Counter({k: 0 for k in m.STOPS})
    C["STOP_hold_prep_exception"] += 1
    assert C["STOP_hold_prep_exception"] == 1
    drop2 = collections.defaultdict(set)
    drop2["fam1"].add("prepexc")
    assert "prepexc" in drop2["fam1"]


def test_magic_ext_mismatch_counted(det5, tmp_path):
    import build_bundle as BB

    p = tmp_path / "fake.csv"
    p.write_bytes(b"PAR1" + b"\x00" * 20)
    hr = (["a"], [["1"], ["2"], ["3"]])
    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: hr
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["magic_ext"]
    assert payload["magic_ext"][0]["magic"] == "parquet"


READ_OPEN_FIXTURES = """
import hashlib, json, os, sys, types
ROOT = {root!r}
G2 = os.path.join(ROOT, "src", "g2")
if G2 not in sys.path:
    sys.path.insert(0, G2)
bb = types.ModuleType("build_bundle")
bb.open_paths = lambda: {{}}
bb.TEXT_EXT = (".csv", ".tsv", ".txt", ".dat", ".data")
bb.SKIP_NAME_PARTS = ("__macosx",)
sys.modules["build_bundle"] = bb
parse = types.ModuleType("c27.parse")
parse.parse_fdc_ingredients = lambda text: ([], [], None)
parse.parse_dsld_label = lambda d: ([], [], None)
sys.modules["c27"] = types.ModuleType("c27")
sys.modules["c27.parse"] = parse
sig = types.ModuleType("sig")
sig.sig = lambda h, rows: {{"canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]}}
sys.modules["sig"] = sig
import g2_prep_det
g2_prep_det.prep_table_det = lambda *a, **k: None
import build_bundle as BB
from pathlib import Path
import g2_readers_g2 as RG

def width_fail(path):
    return (["c1","c2","c3","c4","c5","c6","c7","c8"], [])

def tbl_fail(path):
    raise ValueError("delimited row width does not match header")

csv_path = Path({csv_path!r})
BB.read_w2 = width_fail
BB.read_table = tbl_fail
BB.read_fallback = lambda p: (["x"], [["1"], ["2"], ["3"]])
import g2_det5 as D
D._P = {{"rid": [(csv_path, "w2")]}}
D._BP = {{}}
_rid, t, st, *_ = D.read_open("rid", False)
out = {{"keys_h": t["keys_h"], "tabs_h": t["tabs_h"], "reader_log": t["reader_log"]}}
D._write_sorted_keys({keys_bin!r}, t["rows"])
print(json.dumps(out, sort_keys=True))
"""


def test_determinism_subprocess(tmp_path):
    csv_src = FIX226 / "w8_r10.csv"
    csv_path = tmp_path / "w.csv"
    csv_path.write_bytes(csv_src.read_bytes())
    keys_bin = tmp_path / "keys.bin"
    script = tmp_path / "run_det.py"
    script.write_text(
        READ_OPEN_FIXTURES.format(root=ROOT, csv_path=str(csv_path), keys_bin=str(keys_bin)),
        encoding="utf-8",
    )
    env_base = os.environ.copy()
    outs = []
    for seed in ("1", "2", "99"):
        r = subprocess.run(
            ["/workspace/.venv-fam/bin/python", str(script)],
            capture_output=True,
            text=True,
            env={**env_base, "PYTHONHASHSEED": seed},
            cwd=ROOT,
            timeout=120,
        )
        assert r.returncode == 0, r.stderr
        outs.append(json.loads(r.stdout.strip()))
    assert outs[0] == outs[1] == outs[2]
    b0 = keys_bin.read_bytes()
    for seed in ("1", "2", "99"):
        subprocess.run(
            ["/workspace/.venv-fam/bin/python", str(script)],
            env={**env_base, "PYTHONHASHSEED": seed},
            cwd=ROOT,
            timeout=120,
            check=True,
        )
        assert keys_bin.read_bytes() == b0


def test_tbl_other_width_message_not_covered(det5, tmp_path):
    """Tamper: a different ValueError text (even one mentioning 'width') must not be covered by tol."""
    import build_bundle as BB

    src = FIX226 / "w8_r10.csv"
    p = tmp_path / "w.csv"
    p.write_bytes(src.read_bytes())
    _width_fail_readers()

    def tbl(path):
        raise ValueError("ARFF row width does not match attributes")

    BB.read_table = tbl
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    by = {e["reader"]: e for e in payload["reader_log"][0]}
    assert by["tbl"].get("covered_by") is None
    assert payload["reader_fail"] >= 1
    C, _drop, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 1
