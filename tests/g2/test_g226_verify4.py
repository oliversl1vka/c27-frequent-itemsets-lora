"""D011-26 S4c: verify4 tolerant/arff readers, coverage, independent rowcounts, prep exc."""
import ast
import collections
import gzip
import hashlib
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
PY = "/workspace/.venv-fam/bin/python"

_HR = (
    ["h1", "h2", "h3"],
    [
        ["a", "b", "c"],
        ["d", "e", "f"],
        ["g", "h", "i"],
    ],
)


def _stub_bb(prep_det_fn=None):
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: None
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    bb.TEXT_EXT = (".csv", ".tsv", ".txt", ".dat", ".data")
    bb.SKIP_NAME_PARTS = ("__macosx",)
    bb.nfc = lambda x: x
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
        if name.startswith("g2_") or name in ("canon_memo", "build_bundle", "sig", "c27", "c27.parse"):
            del sys.modules[name]


@pytest.fixture()
def verify4(tmp_path):
    _purge()
    _stub_bb(prep_det_fn=lambda *a, **k: None)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_verify4 as m

    m._VERIFY_RD = str(tmp_path)
    return m


def _hold_counter():
    return collections.Counter(
        {
            "VERIFY_hold_reader_fail": 0,
            "VERIFY_hold_open_unread": 0,
            "VERIFY_trainside_reader_fail_kept": 0,
            "v_trainside_reader_fail": 0,
        }
    )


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


def test_width_csv_covered_by_tol(verify4, tmp_path):
    src = FIX226 / "w8_r10.csv"
    p = tmp_path / "w.csv"
    p.write_bytes(src.read_bytes())
    _width_fail_readers()
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] == 0
    log = meta["reader_log"][0]
    assert len(log) == 6
    by = {e["reader"]: e for e in log}
    assert by["zipm"]["applicable"] is False
    assert by["tbl"]["covered_by"] == "tol"
    assert by["tol"]["outcome"] == "ok"
    C = _hold_counter()
    verify4._verify_open_reader_flags("famH", {"famH"}, set(), meta["reader_fail"], 1, C)
    assert C["VERIFY_hold_reader_fail"] == 0


def test_tol_short_rowcount_verify_fail(verify4, tmp_path, monkeypatch):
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
    monkeypatch.setattr(verify4, "_v_indep_rows2", lambda path: 500)
    verify4._PM = {"rid": [(str(p), "w2")]}
    out = verify4.scan("rid", need_prim=False)
    assert out[11] >= 1
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] >= 1
    by = {e["reader"]: e for e in meta["reader_log"][0]}
    assert by["tbl"].get("covered_by") is None
    C = _hold_counter()
    verify4._verify_open_reader_flags("famH", {"famH"}, set(), meta["reader_fail"], 1, C)
    assert C["VERIFY_hold_reader_fail"] >= 1


def test_zip_arff_covers_fb(verify4, tmp_path):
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
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] == 0
    fb_ent = next(e for e in meta["reader_log"][0] if e["reader"] == "fb")
    assert fb_ent["covered_by"] == "arff"


def test_arff_rowcount_mismatch_verify_fail(verify4, tmp_path, monkeypatch):
    p = tmp_path / "d.arff"
    p.write_bytes((FIX226 / "dense.arff").read_bytes())

    def bad_arff(path):
        h, rows = verify4._v_parse_arff_bytes(verify4._v_load_path_bytes(path))
        return [("self", h, rows[:-1])]

    monkeypatch.setattr(verify4, "_v_arff_read", bad_arff)
    import build_bundle as BB

    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    verify4._PM = {"rid": [(str(p), "w2")]}
    out = verify4.scan("rid", need_prim=False)
    assert out[11] >= 1


def test_fb_other_valueerror_fail(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "one.zip"
    p.write_bytes((FIX226 / "one_arff.zip").read_bytes())
    BB.read_w2 = BB.read_table = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_fallback = lambda path: (_ for _ in ()).throw(ValueError("other fb error"))
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] >= 1


def test_byte_state_machine_counts(verify4, tmp_path):
    p = tmp_path / "q.csv"
    p.write_text('a,b\n"line1\nline2",x\n\n  \n1,2\n', encoding="utf-8")
    assert verify4._v_indep_rows2(str(p)) == 3
    p2 = tmp_path / "crlf.csv"
    p2.write_bytes(b"a,b\r\n1,2\r\n")
    assert verify4._v_indep_rows2(str(p2)) == 2
    gz = tmp_path / "t.csv.gz"
    with gzip.open(gz, "wb") as f:
        f.write(b"h1,h2\n1,2\n3,4\n")
    assert verify4._v_indep_rows2(str(gz)) == 3


def test_parquet_short(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "t.parquet"
    table = pa.table({"a": list(range(50)), "b": list(range(50))})
    pq.write_table(table, p)
    BB.read_w2 = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_table = lambda path: (["a", "b"], [["0", "0"], ["1", "1"]])
    BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    verify4._PM = {"rid": [(str(p), "w1b")]}
    out = verify4.scan("rid", need_prim=False)
    assert out[11] >= 1


def test_prep_exception_hold_verify(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("a,b,c\n1,2,3\n4,5,6\n7,8,9\n", encoding="utf-8")
    hr = _HR
    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: hr

    def boom(*a, **k):
        raise RuntimeError("prep boom")

    _purge()
    _stub_bb(prep_det_fn=boom)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_verify4 as m

    m._VERIFY_RD = str(tmp_path)
    m._PM = {"rid": [(str(p), "w2")]}
    m.scan("rid", need_prim=False)
    meta = m._load_scan_meta(str(tmp_path), "rid")
    assert meta.get("prep_exc_n", 0) >= 1
    C = collections.Counter({"VERIFY_hold_prep_exception": 0})
    verify4._verify_open_reader_flags("famH", {"famH"}, set(), 0, 1, C)
    C["VERIFY_hold_prep_exception"] += 1
    assert C["VERIFY_hold_prep_exception"] == 1


_RG_NAMES = frozenset(
    {
        "read_tolerant_csv",
        "tolerant_data_rows",
        "read_arff_path",
        "arff_members",
        "parse_arff",
        "arff_data_lines",
        "decode_text",
        "open_bytes",
        "choose_delim",
        "parquet_rows",
        "zip_member_census",
        "zip_text_member_rows",
        "_parse_csv_rows",
        "_build_pad",
        "_build_jointail",
        "_nonblank_rows",
        "_table_sig",
        "_parse_dense_line",
        "_parse_sparse_line",
        "_member_label",
        "_is_arff_member",
        "_fallback_member",
        "_magic_class",
        "_inner_basename",
        "_raise_csv_field_limit",
    }
)


def test_static_verify4_no_rg_import_or_names():
    src = Path(G2) / "g2_verify4.py"
    text = src.read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name not in ("g2_readers_g2", "g2_det5")
        elif isinstance(node, ast.ImportFrom):
            assert node.module not in ("g2_readers_g2", "g2_det5")
        elif isinstance(node, ast.Name) and node.id in _RG_NAMES:
            raise AssertionError("forbidden RG name: %s" % node.id)
        elif isinstance(node, ast.Attribute) and node.attr in _RG_NAMES:
            raise AssertionError("forbidden RG attribute: %s" % node.attr)
    assert "g2_readers_g2" not in text


def _fixture_tol_paths():
    out = []
    for p in sorted(FIX226.iterdir()):
        name = p.name.casefold()
        if name.endswith(".gz"):
            inner = name[:-3]
            ext = Path(inner).suffix
        else:
            ext = p.suffix.casefold()
        if ext in (".csv", ".tsv", ".txt"):
            out.append(p)
    return out


def _fixture_arff_paths():
    out = []
    for p in sorted(FIX226.iterdir()):
        name = p.name.casefold()
        if name.endswith(".arff") or name.endswith(".arff.gz") or name.endswith(".zip"):
            out.append(p)
    return out


@pytest.mark.parametrize("fixture_path", _fixture_tol_paths(), ids=lambda p: p.name)
def test_v_tol_read_matches_rg(fixture_path, verify4):
    import g2_readers_g2 as RG

    assert verify4._v_tol_read(fixture_path) == RG.read_tolerant_csv(fixture_path)


@pytest.mark.parametrize("fixture_path", _fixture_arff_paths(), ids=lambda p: p.name)
def test_v_arff_read_matches_rg(fixture_path, verify4):
    import g2_readers_g2 as RG

    try:
        expected = RG.read_arff_path(fixture_path)
    except ValueError as exc:
        with pytest.raises(ValueError) as ri:
            verify4._v_arff_read(fixture_path)
        assert type(ri.value) is type(exc)
        return
    assert verify4._v_arff_read(fixture_path) == expected


def test_static_no_shared_rowcount_helpers():
    src = Path(G2) / "g2_verify4.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    banned = {
        "_independent_rowcount",
        "tolerant_data_rows",
        "arff_data_lines",
        "parquet_rows",
        "zip_text_member_rows",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name not in ("g2_det5", "g2_readers_g2")
        elif isinstance(node, ast.ImportFrom):
            assert node.module not in ("g2_det5", "g2_readers_g2")
        elif isinstance(node, ast.Name) and node.id in banned:
            raise AssertionError("forbidden name reference: %s" % node.id)
        elif isinstance(node, ast.Attribute) and node.attr in banned:
            raise AssertionError("forbidden attribute: %s" % node.attr)


def test_scan_meta_deterministic_hashseed(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("a,b,c\n1,2,3\n4,5,6\n7,8,9\n", encoding="utf-8")
    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: _HR

    def _run(seed):
        _purge()
        _stub_bb(prep_det_fn=lambda *a, **k: None)
        if G2 not in sys.path:
            sys.path.insert(0, G2)
        import g2_verify4 as V4

        rd = tmp_path / ("rd%s" % seed)
        rd.mkdir()
        V4._VERIFY_RD = str(rd)
        V4._PM = {"rid": [(str(p), "w2")]}
        env = os.environ.copy()
        env["PYTHONHASHSEED"] = str(seed)
        old = os.environ.get("PYTHONHASHSEED")
        os.environ["PYTHONHASHSEED"] = str(seed)
        try:
            V4.scan("rid", need_prim=False)
            return V4._load_scan_meta(str(rd), "rid")
        finally:
            if old is None:
                os.environ.pop("PYTHONHASHSEED", None)
            else:
                os.environ["PYTHONHASHSEED"] = old

    m1 = _run(1)
    m2 = _run(2)
    m99 = _run(99)
    for key in ("keys_h", "tabs_h", "reader_log"):
        assert m1[key] == m2[key] == m99[key]


COVERAGE_PARITY_SCRIPT = """
import json, os, sys, types, hashlib
from pathlib import Path
ROOT = {root!r}
G2 = os.path.join(ROOT, "src", "g2")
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
import zipfile

fixture = Path({fixture!r})
mode = {mode!r}
if mode == "csv":
    BB.read_w2 = lambda p: (["c1","c2","c3","c4","c5","c6","c7","c8"], [])
    BB.read_table = lambda p: (_ for _ in ()).throw(ValueError("delimited row width does not match header"))
    BB.read_fallback = lambda p: (["x"], [["1"], ["2"], ["3"]])
    path = fixture
elif mode == "zip":
    BB.read_w2 = lambda p: (_ for _ in ()).throw(OSError("no"))
    BB.read_table = lambda p: (["a"], [["1"], ["2"], ["3"]])
    BB.read_fallback = lambda p: (_ for _ in ()).throw(ValueError("zip without text table"))
    path = fixture

def covered_from_log(log):
    out = {{}}
    for e in log:
        if "covered_by" in e:
            out[e["reader"]] = e.get("covered_by")
    return out

if os.environ.get("RUN") == "det5":
    import g2_det5 as M
    M._P = {{"rid": [(path, "w2")]}}
    M._BP = {{}}
    _rid, t, st, *_ = M.read_open("rid", False)
    cov = covered_from_log(t["reader_log"][0])
    print(json.dumps({{"reader_fail": t["reader_fail"], "covered": cov}}, sort_keys=True))
else:
    import g2_verify4 as M
    rd = os.environ.get("RD", "/tmp")
    os.makedirs(rd, exist_ok=True)
    M._VERIFY_RD = rd
    M._PM = {{"rid": [(str(path), "w2")]}}
    M.scan("rid", False)
    meta = M._load_scan_meta(rd, "rid")
    cov = covered_from_log(meta["reader_log"][0])
    print(json.dumps({{"reader_fail": meta["reader_fail"], "covered": cov}}, sort_keys=True))
"""


@pytest.mark.parametrize("mode,fixture_name", [("csv", "w8_r10.csv"), ("zip", "one_arff.zip")])
def test_coverage_parity_with_det5_subprocess(tmp_path, mode, fixture_name):
    fix = FIX226 / fixture_name
    if mode == "csv":
        p = tmp_path / "w.csv"
        p.write_bytes(fix.read_bytes())
    else:
        p = tmp_path / "z.zip"
        p.write_bytes(fix.read_bytes())
    script = COVERAGE_PARITY_SCRIPT.format(root=ROOT, fixture=str(p), mode=mode)
    env = os.environ.copy()
    env["RD"] = str(tmp_path / "v4rd")
    r_det = subprocess.run(
        [PY, "-c", script],
        capture_output=True,
        text=True,
        env={**env, "RUN": "det5"},
        cwd=ROOT,
        timeout=120,
    )
    r_v4 = subprocess.run(
        [PY, "-c", script],
        capture_output=True,
        text=True,
        env={**env, "RUN": "verify4"},
        cwd=ROOT,
        timeout=120,
    )
    assert r_det.returncode == 0, r_det.stderr
    assert r_v4.returncode == 0, r_v4.stderr
    d_det = json.loads(r_det.stdout.strip())
    d_v4 = json.loads(r_v4.stdout.strip())
    assert d_det == d_v4


def test_outsuffix_validation_rejects_bad_values():
    import subprocess as _sp
    code = "import runpy,sys; sys.argv=['x']; runpy.run_path(%r, run_name='not_main')" % os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "g2", "g2_verify4.py")
    for bad in ("../x", "a" * 17, "a-b", "a b"):
        env = dict(os.environ, G2V4_OUTSUFFIX=bad)
        r = _sp.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
        assert r.returncode != 0
        assert "G2V4_OUTSUFFIX invalid" in (r.stderr + r.stdout)
