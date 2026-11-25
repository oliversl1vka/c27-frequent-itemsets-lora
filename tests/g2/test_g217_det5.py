"""C27-G2-17 slice S2: det5 reader fail-closed, keyhash determinism."""
import collections
import csv
import hashlib
import json
import os
import subprocess
import sys
import types
import zipfile
from pathlib import Path

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
FIX = Path(__file__).resolve().parent / "fixtures" / "g217"

OK_HR = (
    ["h1", "h2", "h3"],
    [
        ["a", "b", "c"],
        ["d", "e", "f"],
        ["g", "h", "i"],
        ["j", "k", "l"],
    ],
)


def _stub_hub_imports(prep_det_fn=None):
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: OK_HR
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
        if name.startswith("g2_det") or name.startswith("g2_prep") or name.startswith("c27"):
            del sys.modules[name]


@pytest.fixture()
def det5():
    _purge()
    _stub_hub_imports(prep_det_fn=lambda *a, **k: None)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as m

    return m


def _setup_csv_record(mod, tmp_path, side_hold=True):
    p = tmp_path / "t.dat"
    p.write_text("a,b,c\n1,2,3\n4,5,6\n7,8,9\n", encoding="utf-8")
    mod._P = {"rid": [(p, "w2")]}
    mod._BP = {}
    return p


class _CallCounter:
    def __init__(self, fn):
        self.fn = fn
        self.count = 0

    def __call__(self, *a, **k):
        self.count += 1
        return self.fn(*a, **k)


def _aggregate(mod, rid, sd, payload, status="ok", fam="fam1"):
    C = mod.collections.Counter({k: 0 for k in mod.STOPS})
    drop_fam = collections.defaultdict(set)
    hold_reader_fail = []
    mod._aggregate_open_reader_fields(C, drop_fam, hold_reader_fail, rid, fam, sd, payload, status)
    return C, drop_fam, hold_reader_fail


def _fail_reader(mode, exc=None):
    if mode == "none":
        return lambda path: None
    if mode == "zero":
        return lambda path: (["h"], [])
    return lambda path: (_ for _ in ()).throw(exc)


@pytest.mark.parametrize(
    "exc",
    [
        ValueError("x"),
        OSError("x"),
        UnicodeDecodeError("utf-8", b"", 0, 1, "x"),
        csv.Error("x"),
        KeyError("x"),
        RuntimeError("x"),
        zipfile.BadZipFile("x"),
    ],
)
def test_hold_applicable_reader_fail_stop(det5, tmp_path, monkeypatch, exc):
    import build_bundle as BB

    _setup_csv_record(det5, tmp_path)
    ctr = _CallCounter(_fail_reader("exc", exc))
    monkeypatch.setattr(BB, "read_w2", ctr)
    monkeypatch.setattr(BB, "read_table", lambda p: OK_HR)
    monkeypatch.setattr(BB, "read_fallback", lambda p: OK_HR)
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert status == "ok"
    assert payload["reader_fail"] == 1
    assert ctr.count == 2
    w2_ent = payload["reader_log"][0][0]
    assert w2_ent["reader"] == "w2" and w2_ent["retried"] is True
    assert w2_ent["outcome"].startswith("exc:")
    C, drop_fam, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 1
    assert len(hrf) == 1
    assert drop_fam["fam1"] == set()


@pytest.mark.parametrize("mode", ["none", "zero"])
def test_hold_applicable_empty_stop(det5, tmp_path, monkeypatch, mode):
    import build_bundle as BB

    _setup_csv_record(det5, tmp_path)
    ctr = _CallCounter(_fail_reader(mode))
    monkeypatch.setattr(BB, "read_w2", ctr)
    monkeypatch.setattr(BB, "read_table", lambda p: OK_HR)
    monkeypatch.setattr(BB, "read_fallback", lambda p: OK_HR)
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["reader_fail"] == 1
    assert ctr.count == 2
    C, _, _ = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 1


@pytest.mark.parametrize(
    "exc",
    [ValueError("x"), RuntimeError("x"), csv.Error("x")],
)
def test_train_applicable_reader_fail_drop(det5, tmp_path, monkeypatch, exc):
    import build_bundle as BB

    _setup_csv_record(det5, tmp_path)
    monkeypatch.setattr(BB, "read_w2", _fail_reader("exc", exc))
    monkeypatch.setattr(BB, "read_table", lambda p: OK_HR)
    monkeypatch.setattr(BB, "read_fallback", lambda p: OK_HR)
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    C, drop_fam, hrf = _aggregate(det5, "rid", "T", payload)
    assert C["STOP_hold_reader_fail"] == 0
    assert not hrf
    assert "readerfail" in drop_fam["fam1"]


def test_transient_fail_ok_on_retry(det5, tmp_path, monkeypatch):
    import build_bundle as BB

    _setup_csv_record(det5, tmp_path)
    state = {"n": 0}

    def w2(path):
        state["n"] += 1
        if state["n"] == 1:
            raise ValueError("transient")
        return OK_HR

    monkeypatch.setattr(BB, "read_w2", w2)
    monkeypatch.setattr(BB, "read_table", lambda p: OK_HR)
    monkeypatch.setattr(BB, "read_fallback", lambda p: OK_HR)
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["reader_fail"] == 0
    w2_ent = payload["reader_log"][0][0]
    assert w2_ent["outcome"] == "ok" and w2_ent["retried"] is True
    assert state["n"] == 2
    C, drop_fam, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 0
    assert not hrf
    assert not drop_fam


def test_memory_timeout_propagate(det5, tmp_path, monkeypatch):
    import build_bundle as BB

    _setup_csv_record(det5, tmp_path)
    for exc, st in ((MemoryError(), "oom"), (TimeoutError(), "timeout")):
        monkeypatch.setattr(BB, "read_w2", lambda p: (_ for _ in ()).throw(exc))
        monkeypatch.setattr(BB, "read_table", lambda p: OK_HR)
        monkeypatch.setattr(BB, "read_fallback", lambda p: OK_HR)
        _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
        assert status == st
        assert payload is None


def test_non_applicable_w2_pq_no_stop(det5, tmp_path, monkeypatch):
    import build_bundle as BB

    p = tmp_path / "t.pq"
    p.write_bytes(b"PAR1")
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    monkeypatch.setattr(BB, "read_w2", lambda path: (_ for _ in ()).throw(csv.Error("bad")))
    monkeypatch.setattr(BB, "read_table", lambda path: OK_HR)
    monkeypatch.setattr(BB, "read_fallback", lambda path: OK_HR)
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["reader_fail"] == 0
    w2_ent = payload["reader_log"][0][0]
    assert w2_ent["applicable"] is False
    C, _, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 0
    assert any(k.startswith("info_reader_na_H_w2_") for k in C)



def _nan_numeric_table():
    headers = ["val", "cat", "region"]
    rows = []
    for i in range(30):
        v = float(i) if i % 5 else float("nan")
        rows.append([str(v) if v == v else "NaN", f"c{i % 4}", f"r{i % 3}"])
    return headers, [tuple(r) for r in rows]


READ_OPEN_SNIPPET = """
import hashlib, json, os, sys, types
ROOT = {root!r}
G2 = os.path.join(ROOT, "src", "g2")
SRC = os.path.join(ROOT, "src")
SAMPLER = os.path.join(ROOT, "src", "sampler")
for p in (G2, SRC, SAMPLER):
    if p not in sys.path:
        sys.path.insert(0, p)
fam = types.ModuleType("families")
fam.__path__ = []
sys.modules["families"] = fam
for pkg, modname, attrs in (
    ("open_l", "tables", {{"read_table": lambda *a, **k: None}}),
    ("open_b", "tables", {{"read_text_table": lambda *a, **k: (None, None), "TEXT_EXT": set(), "SKIP_NAME_PARTS": ()}}),
):
    sys.modules[f"families.{{pkg}}"] = types.ModuleType(pkg)
    m = types.ModuleType("tables")
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules[f"families.{{pkg}}.tables"] = m
parse_path = os.path.join(SRC, "c27", "parse.py")
try:
    import build_bundle as BB
except AssertionError:
    parse_mod = types.ModuleType("c27.parse")
    parse_mod.__file__ = parse_path
    parse_mod.parse_fdc_ingredients = lambda text: ([], [], None)
    parse_mod.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse_mod
    import build_bundle as BB
sig = types.ModuleType("sig")
sig.sig = lambda h, rows: {{"canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]}}
sys.modules["sig"] = sig
headers, rows = json.loads(open({data_path!r}).read())
BB.read_w2 = BB.read_table = BB.read_fallback = lambda p: (headers, [list(r) for r in rows])
BB.open_paths = lambda: {{}}
import g2_det5 as D
from pathlib import Path
p = Path({csv_path!r})
D._P = {{"rid": [(p, "w2")]}}
D._BP = {{}}
_rid, t, st, *_ = D.read_open("rid", False)
out = {{"keys_h": t["keys_h"], "tabs_h": t["tabs_h"], "reader_log": t["reader_log"]}}
# Same writer det5.main uses for hold_keys.bin / hold_tabs.bin (review add-on: both files, via _write_sorted_keys).
D._write_sorted_keys({keys_bin!r}, t["rows"])
D._write_sorted_keys({keys_bin!r} + ".tabs", t["tabs"])
print(json.dumps(out, sort_keys=True))
"""


def test_determinism_nan_prep_subprocess(tmp_path):
    FIX.mkdir(parents=True, exist_ok=True)
    headers, rows = _nan_numeric_table()
    data_path = tmp_path / "nan_table.json"
    data_path.write_text(json.dumps([headers, rows]), encoding="utf-8")
    csv_path = tmp_path / "synth.csv"
    csv_path.write_text("x\n1\n", encoding="utf-8")
    keys_bin = tmp_path / "keys.bin"
    stub_path = tmp_path / "run_read_open.py"
    stub_path.write_text(
        READ_OPEN_SNIPPET.format(
            root=ROOT,
            data_path=str(data_path),
            csv_path=str(csv_path),
            keys_bin=str(keys_bin),
        ),
        encoding="utf-8",
    )
    env_base = os.environ.copy()
    outs = []
    for seed in ("1", "2"):
        env = {**env_base, "PYTHONHASHSEED": seed}
        r = subprocess.run(
            ["/workspace/.venv-fam/bin/python", str(stub_path)],
            capture_output=True,
            text=True,
            env=env,
            cwd=ROOT,
            timeout=120,
        )
        assert r.returncode == 0, r.stderr
        outs.append(json.loads(r.stdout.strip()))
    assert outs[0] == outs[1]
    b1 = keys_bin.read_bytes()
    t1 = (tmp_path / "keys.bin.tabs").read_bytes()
    assert b1 and t1
    r2 = subprocess.run(
        ["/workspace/.venv-fam/bin/python", str(stub_path)],
        capture_output=True,
        text=True,
        env={**env_base, "PYTHONHASHSEED": "99"},
        cwd=ROOT,
        timeout=120,
    )
    assert r2.returncode == 0
    assert b1 == keys_bin.read_bytes()
    assert t1 == (tmp_path / "keys.bin.tabs").read_bytes()


def test_keyhash_jsonl_sorted_deterministic(det5, tmp_path):
    rows = [
        {"id12": "bbbb", "side": "H", "status": "ok", "keys_h": "a", "tabs_h": "b", "reader_log": []},
        {"id12": "aaaa", "side": "T", "status": "ok", "keys_h": "c", "tabs_h": "d", "reader_log": []},
    ]
    path = tmp_path / "keyhash_det.jsonl"
    det5._write_keyhash_jsonl(str(path), sorted(rows, key=lambda r: r["id12"]))
    text = path.read_text(encoding="utf-8")
    assert text.index('"id12":"aaaa"') < text.index('"id12":"bbbb"')
    assert "dsld:" not in text and "fdc:" not in text
    h1 = hashlib.sha256(path.read_bytes()).hexdigest()
    det5._write_keyhash_jsonl(str(path) + ".2", sorted(rows, key=lambda r: r["id12"]))
    h2 = hashlib.sha256(open(str(path) + ".2", "rb").read()).hexdigest()
    assert h1 == h2


def test_reader_applicable_table(det5, tmp_path):
    assert det5.reader_applicable("w2", tmp_path / "a.csv")
    assert not det5.reader_applicable("w2", tmp_path / "a.pq")
    assert det5.reader_applicable("tbl", tmp_path / "a.pq")
    assert not det5.reader_applicable("tbl", tmp_path / "a.zip")
    assert det5.reader_applicable("fb", tmp_path / "a.zip")


def test_reader_applicable_parity_with_verify4(det5, tmp_path):
    """Review add-on: det5 and verify4 keep independent copies of the applicability table; they must agree
    (incl. unknown extensions -> w2 applicable, .gz inner extension, upper case)."""
    import g2_verify4 as V4
    names = ["a.csv", "a.TSV", "a.txt", "a.arff", "a.data", "a.dat", "a", "a.bin", "a.xml", "a.pq", "a.parquet",
             "a.zip", "a.ZIP", "a.xlsx", "a.xls", "a.json", "a.feather", "a.sav", "a.dta", "a.csv.gz", "a.pq.gz",
             "a.gz", "a.json.gz", "a.tar.gz"]
    for n in names:
        for rd in ("w2", "tbl", "fb"):
            assert det5.reader_applicable(rd, tmp_path / n) == V4.reader_applicable(rd, tmp_path / n), (rd, n)
    assert det5.reader_applicable("w2", tmp_path / "a.bin")
    assert det5.reader_applicable("w2", tmp_path / "a")
    assert not det5.reader_applicable("w2", tmp_path / "a.pq.gz")
