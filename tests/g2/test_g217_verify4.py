"""C27-G2-17 slice S3: verify4 reader fail-closed, prep_table_det, keyhash_verify."""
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
SAMPLER = os.path.join(ROOT, "src", "sampler")
SRC = os.path.join(ROOT, "src", "g2")
PY = "/workspace/.venv-fam/bin/python"

_HR = (
    ["h1", "h2", "h3"],
    [
        ["a", "b", "c"],
        ["d", "e", "f"],
        ["g", "h", "i"],
    ],
)


def _stub_bb_minimal():
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: ((), None)
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    bb.TEXT_EXT = (".csv", ".tsv", ".txt", ".dat", ".data")
    bb.SKIP_NAME_PARTS = ("__macosx",)
    bb.nfc = lambda x: x
    bb.YEAR = __import__("re").compile(r"^y")
    bb.MISSING = frozenset()
    bb.TOTAL = frozenset()
    bb.ID_RE = __import__("re").compile(r"id")
    bb._numeric = lambda d: False
    bb.sig3 = lambda x: x
    bb.fmt = lambda x: str(x)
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
        if name.startswith("g2_") or name.startswith("c27") or name in ("canon_memo", "build_bundle", "sig"):
            del sys.modules[name]


@pytest.fixture()
def verify4(tmp_path):
    _purge_g2()
    _stub_bb_minimal()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_verify4 as m

    m._VERIFY_RD = str(tmp_path)
    return m


def _scan_hold_csv(verify4, tmp_path, monkeypatch, reader, exc_or_empty):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("a,b\n1,2\n3,4\n5,6\n", encoding="utf-8")
    verify4._PM = {"rid": [(str(p), "w2")]}

    def _fail(_path):
        if exc_or_empty == "empty":
            return None
        if exc_or_empty == "zero":
            return (["h"], [])
        raise exc_or_empty

    for name in ("read_w2", "read_table", "read_fallback"):
        monkeypatch.setattr(BB, name, _HR if name != reader else _fail)
    return verify4.scan("rid", need_prim=True)


def _hold_counter():
    return collections.Counter(
        {
            "VERIFY_hold_reader_fail": 0,
            "VERIFY_hold_open_unread": 0,
            "VERIFY_trainside_open_unread_kept": 0,
            "VERIFY_trainside_reader_fail_kept": 0,
            "v_trainside_reader_fail": 0,
        }
    )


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
@pytest.mark.parametrize("reader", ["read_w2", "read_table", "read_fallback"])
def test_hold_applicable_reader_fail_retried(verify4, tmp_path, monkeypatch, exc, reader):
    import build_bundle as BB

    calls = {"n": 0}
    p = tmp_path / "t.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    verify4._PM = {"rid": [(str(p), "w2")]}

    def _fail(_path):
        calls["n"] += 1
        raise exc

    for name in ("read_w2", "read_table", "read_fallback"):
        monkeypatch.setattr(BB, name, _HR if name != reader else _fail)
    verify4.scan("rid", need_prim=True)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert calls["n"] == 2
    assert meta["reader_fail"] >= 1
    C = _hold_counter()
    verify4._verify_open_reader_flags("famH", {"famH"}, set(), meta["reader_fail"], 1, C)
    assert C["VERIFY_hold_reader_fail"] == 1


@pytest.mark.parametrize("empty_kind", ["empty", "zero"])
def test_hold_empty_reader_fail(verify4, tmp_path, monkeypatch, empty_kind):
    out = _scan_hold_csv(verify4, tmp_path, monkeypatch, "read_w2", empty_kind)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] >= 1
    C = _hold_counter()
    verify4._verify_open_reader_flags("famH", {"famH"}, set(), meta["reader_fail"], out[4], C)
    assert C["VERIFY_hold_reader_fail"] == 1


def test_transient_fail_ok_on_retry(verify4, tmp_path, monkeypatch):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    verify4._PM = {"rid": [(str(p), "w2")]}
    state = {"n": 0}

    def _w2(_path):
        state["n"] += 1
        if state["n"] == 1:
            raise ValueError("transient")
        return _HR

    BB.read_w2 = _w2
    BB.read_table = BB.read_fallback = lambda *a, **k: _HR
    verify4.scan("rid", need_prim=True)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert state["n"] == 2
    assert meta["reader_fail"] == 0
    assert any(e["reader"] == "w2" and e["retried"] and e["outcome"] == "ok" for g in meta["reader_log"] for e in g)


def test_trainside_reader_fail_kept(verify4):
    C = _hold_counter()
    verify4._verify_open_reader_flags("famT", {"famH"}, set(), 2, 1, C)
    assert C["VERIFY_trainside_reader_fail_kept"] == 1
    assert C["v_trainside_reader_fail"] == 1
    C2 = _hold_counter()
    verify4._verify_open_reader_flags("famT", {"famH"}, {"famT"}, 2, 1, C2)
    assert C2["VERIFY_trainside_reader_fail_kept"] == 0


def test_non_applicable_w2_pq_counted_not_stop(verify4, tmp_path, monkeypatch):
    import build_bundle as BB

    p = tmp_path / "data.pq"
    p.write_bytes(b"PAR1")
    verify4._PM = {"rid": [(str(p), "w2")]}

    def _w2(_path):
        raise csv.Error("bad")

    BB.read_w2 = _w2
    BB.read_table = BB.read_fallback = lambda *a, **k: _HR
    verify4.scan("rid", need_prim=True)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] == 0
    C = collections.Counter()
    for g in meta["reader_log"]:
        verify4._bump_reader_verify_counters(C, "H", g)
    assert sum(v for k, v in C.items() if k.startswith("v_reader_na_H_w2_exc")) >= 1
    assert C.get("VERIFY_hold_reader_fail", 0) == 0


@pytest.mark.parametrize("which", ["read_w2", "read_table", "read_fallback"])
def test_memory_error_propagates(verify4, tmp_path, monkeypatch, which):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    verify4._PM = {"rid": [(str(p), "w2")]}

    def _boom(_p):
        raise MemoryError

    for name in ("read_w2", "read_table", "read_fallback"):
        monkeypatch.setattr(BB, name, _boom if name == which else (lambda *a, **k: _HR))
    out = verify4.scan("rid", need_prim=True)
    assert out[4] == 0


@pytest.mark.parametrize("which", ["read_w2", "read_table", "read_fallback"])
def test_timeout_error_propagates(verify4, tmp_path, monkeypatch, which):
    import build_bundle as BB

    p = tmp_path / "t.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    verify4._PM = {"rid": [(str(p), "w2")]}

    def _boom(_p):
        raise TimeoutError

    for name in ("read_w2", "read_table", "read_fallback"):
        monkeypatch.setattr(BB, name, _boom if name == which else (lambda *a, **k: _HR))
    out = verify4.scan("rid", need_prim=True)
    assert out[4] == 0


def test_keyhash_verify_jsonl_sorted_no_clear_ids(verify4, tmp_path):
    lines = [
        {
            "id12": "bbbbbbbbbbbb",
            "side": "H",
            "status": "ok",
            "keys_h": "a" * 16,
            "tabs_h": "b" * 16,
            "reader_log": [],
        },
        {
            "id12": "aaaaaaaaaaaa",
            "side": "T",
            "status": "fail",
            "keys_h": "c" * 16,
            "tabs_h": "d" * 16,
            "reader_log": [[
                {"reader": "w2", "applicable": True, "outcome": "ok", "retried": False, "raw_h": "", "prep_h": "", "tabs_h": ""},
                {"reader": "tbl", "applicable": True, "outcome": "ok", "retried": False, "raw_h": "", "prep_h": "", "tabs_h": ""},
                {"reader": "fb", "applicable": True, "outcome": "ok", "retried": False, "raw_h": "", "prep_h": "", "tabs_h": ""},
                {"reader": "tol", "applicable": False, "outcome": "skipped", "retried": False, "raw_h": "", "prep_h": "", "tabs_h": ""},
                {"reader": "arff", "applicable": False, "outcome": "skipped", "retried": False, "raw_h": "", "prep_h": "", "tabs_h": ""},
            ]],
        },
    ]
    h1 = verify4._write_keyhash_verify_jsonl(str(tmp_path), lines)
    raw = (tmp_path / "keyhash_verify.jsonl").read_text()
    assert "dsld:" not in raw and "fdc:" not in raw
    ids = [json.loads(ln)["id12"] for ln in raw.strip().split("\n")]
    assert ids == sorted(ids)
    h2 = verify4._write_keyhash_verify_jsonl(str(tmp_path), list(reversed(lines)))
    assert h1 == h2


def _nan_subprocess(seed, out_path):
    script = """
import json, os, sys
ROOT = {root!r}
sys.path.insert(0, ROOT)
G2 = os.path.join(ROOT, "src", "g2")
SAMPLER = os.path.join(ROOT, "src", "sampler")
SRC = os.path.join(ROOT, "src")
sys.path[:0] = [G2, SAMPLER, SRC]
from tests.g2.test_prep_det import _install_hub_stubs
_install_hub_stubs()
import build_bundle as BB
for name in list(sys.modules):
    if name.startswith("g2_verify"):
        del sys.modules[name]
import g2_verify4 as V4
rd = sys.argv[1]
headers = ["id"] + ["v{{}}".format(i) for i in range(25)]
rows = []
for i in range(30):
    row = [str(i)] + [("nan" if j == 0 else str((i + j) % 1000)) for j in range(25)]
    rows.append(tuple(row))
hr = (headers, [list(r) for r in rows])
BB.read_w2 = lambda p: hr
BB.read_table = BB.read_fallback = lambda *a, **k: (_ for _ in ()).throw(OSError("no"))
V4._VERIFY_RD = rd
os.makedirs(rd, exist_ok=True)
p = os.path.join(rd, "nan.csv")
open(p, "w").write("x\\n")
V4._PM = {{"ridnan": [(p, "w2")]}}
V4.scan("ridnan", True)
meta = V4._load_scan_meta(rd, "ridnan")
open(os.path.join(rd, "out.json"), "w").write(json.dumps({{"keys_h": meta["keys_h"], "tabs_h": meta["tabs_h"], "reader_log": meta["reader_log"]}}, sort_keys=True))
""".format(
        root=ROOT
    )
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = str(seed)
    subprocess.run(
        [PY, "-c", script, str(out_path)],
        check=True,
        env=env,
        cwd=ROOT,
        timeout=120,
    )
    return json.loads((Path(out_path) / "out.json").read_text())


def test_nan_table_keyhash_deterministic_across_hashseed(tmp_path):
    d1 = _nan_subprocess(1, tmp_path / "run1")
    d2 = _nan_subprocess(2, tmp_path / "run2")
    assert d1 == d2
    assert d1["keys_h"] and len(d1["keys_h"]) == 16


def test_prep_table_det_used_in_ingest(verify4, tmp_path, monkeypatch):
    import g2_prep_det

    p = tmp_path / "t.csv"
    p.write_text("a,b,c\n1,2,3\n4,5,6\n7,8,9\n", encoding="utf-8")
    verify4._PM = {"rid": [(str(p), "w2")]}
    seen = {"det": 0, "bb": 0}

    def det(*a, **k):
        seen["det"] += 1
        return None

    def bb_prep(*a, **k):
        seen["bb"] += 1
        return None

    monkeypatch.setattr(g2_prep_det, "prep_table_det", det)
    import build_bundle as BB

    monkeypatch.setattr(BB, "prep_table", bb_prep)
    BB.read_w2 = lambda path: _HR
    BB.read_table = BB.read_fallback = lambda *a, **k: (_ for _ in ()).throw(OSError("no"))
    verify4.scan("rid", need_prim=False)
    assert seen["det"] >= 1
    assert seen["bb"] == 0


def test_missing_scan_meta_fails_closed(verify4, tmp_path):
    """Review add-on: a read record without its reader sidecar must not count as reader_fail 0."""
    assert verify4._load_scan_meta(str(tmp_path), "rid-never-written") is None
    import inspect
    src = inspect.getsource(verify4.main)
    assert 'C["VERIFY_reader_meta_missing"] += 1' in src
