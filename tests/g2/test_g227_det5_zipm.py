"""D011-27 B2: det5 zipm reader, strict rowcounts, whitespace tol."""
import collections
import gzip
import hashlib
import io
import os
import sys
import types
import zipfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")


def _stub_hub(prep_det_fn=None):
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: None
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    bb.TEXT_EXT = (".csv", ".tsv", ".txt", ".dat", ".data", "")
    bb.SKIP_NAME_PARTS = ("__macosx", "readme", "licence")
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
    prep_mod = types.ModuleType("g2_prep_det")
    prep_mod.prep_table_det = prep_det_fn or (lambda *a, **k: None)
    sys.modules["g2_prep_det"] = prep_mod


def _purge():
    for name in list(sys.modules):
        if name.startswith("g2_det") or name.startswith("g2_prep") or name.startswith("g2_readers"):
            del sys.modules[name]


@pytest.fixture()
def det5():
    _purge()
    _stub_hub()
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


def _member_label(chain: str) -> str:
    return hashlib.sha256(chain.encode("utf-8")).hexdigest()[:12]


def _open_zip(det5, path, bb_w2=None, bb_tbl=None, bb_fb=None):
    import build_bundle as BB

    BB.read_w2 = bb_w2 or (lambda p: (_ for _ in ()).throw(OSError("no")))
    BB.read_table = bb_tbl or (lambda p: (_ for _ in ()).throw(OSError("no")))
    BB.read_fallback = bb_fb or (lambda p: (_ for _ in ()).throw(ValueError("zip without text table")))
    det5._P = {"rid": [(path, "w2")]}
    det5._BP = {}
    return det5.read_open("rid", need_prim=False)


def test_zipm_mixed_archive_keyed_and_counters(det5, tmp_path, monkeypatch):
    import build_bundle as BB
    import g2_readers_g2 as RG

    inner_csv = "a;b\n1;2\n3;4\n"
    nested_buf = io.BytesIO()
    with zipfile.ZipFile(nested_buf, "w") as zin:
        zin.writestr("inner.csv", inner_csv)
    nested_bytes = nested_buf.getvalue()

    gz_bytes = gzip.compress(b"x,y\n9,10\n11,12\n")

    p = tmp_path / "mix.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("comma.csv", "h1,h2\n1,2\n3,4\n")
        z.writestr("pipe.txt", "p|q\n5|6\n")
        z.writestr("tab.tsv", "u\tv\n7\t8\n")
        z.writestr("nested.zip", nested_bytes)
        z.writestr("data.csv.gz", gz_bytes)
        z.writestr("book.xlsx", b"fake-xlsx-bytes")
        z.writestr("cols.names", "ignored nontab\n")

    def fake_sheet(data, ext):
        assert ext == ".xlsx"
        return [(["s1", "s2"], [["a", "b"], ["c", "d"]])]

    monkeypatch.setattr(RG, "read_sheet_tables", fake_sheet)

    _rid, payload, status, *_ = _open_zip(det5, p)
    assert status == "ok"
    assert payload["reader_fail"] == 0
    zm = payload["zipm"]
    assert zm["zipm_members_text"] >= 4
    assert zm["zipm_members_sheet"] == 1
    assert zm["zipm_sheet_ok"] == 1
    assert zm["zipm_members_nontab"] == 1
    assert zm["zipm_members_nested_zip"] == 1
    assert payload["nread"] >= 5
    by = {e["reader"]: e for e in payload["reader_log"][0]}
    assert by["zipm"]["outcome"] == "ok"


def test_ws_headerless_zip_ok_fb_short_info(det5, tmp_path, monkeypatch):
    import build_bundle as BB

    lines = []
    for i in range(50):
        lines.append("\t".join(str(i * 20 + j) for j in range(20)))
    for _ in range(3):
        lines.append("\t".join(str(j) for j in range(22)))
    body = "\n".join(lines) + "\n"
    p = tmp_path / "ws.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("wide.dat", body)

    real_fb = None

    def fb(path):
        nonlocal real_fb
        import g2_readers_g2 as RG

        zm = RG.read_zipm(path, BB.TEXT_EXT, BB.SKIP_NAME_PARTS)
        label, h, r = zm["tables"][0]
        real_fb = (h, r[:-1])
        return real_fb

    _rid, payload, status, *_ = _open_zip(det5, p, bb_fb=fb)
    assert status == "ok"
    assert payload["reader_fail"] == 0
    assert payload["zip_fb_short"] == 1
    assert payload["zipm"]["zipm_text_ok"] == 1
    C, _, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 0
    assert C["STOP_hold_reader_rowcount_short"] == 0
    assert not hrf


def test_zipm_text_short_stop(det5, tmp_path, monkeypatch):
    import g2_readers_g2 as RG

    p = tmp_path / "short.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("t.csv", "a,b\n1,2\n3,4\n5,6\n")

    orig = RG.read_tolerant_text

    def short_one(txt, name):
        variants, hc, mode = orig(txt, name)
        out = []
        for var, h, r in variants:
            if var == "pad" and r:
                out.append((var, h, r[:-1]))
            else:
                out.append((var, h, r))
        return out, hc, mode

    monkeypatch.setattr(RG, "read_tolerant_text", short_one)
    _rid, payload, status, *_ = _open_zip(det5, p)
    assert payload["zipm"]["zipm_text_short"] == 1
    assert payload["reader_fail"] >= 1
    C, drop, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] >= 1
    C2, drop2, _ = _aggregate(det5, "rid", "T", payload)
    assert "readerfail" in drop2["fam1"]


def test_zip_depth4_too_deep(det5, tmp_path):
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("t.csv", "a,b\n1,2\n")
    cur = inner.getvalue()
    for i in range(5):
        nxt = io.BytesIO()
        with zipfile.ZipFile(nxt, "w") as z:
            z.writestr(f"level{i}.zip", cur)
        cur = nxt.getvalue()
    root = tmp_path / "deep.zip"
    with zipfile.ZipFile(root, "w") as z:
        z.writestr("top.zip", cur)

    _rid, payload, status, *_ = _open_zip(det5, root)
    assert payload["zipm"].get("zipm_too_deep", 0) >= 1
    assert payload["reader_fail"] >= 1
    C, _, _ = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] >= 1


def test_ruling4_csv_bb_short_tol_fails_stop(det5, tmp_path, monkeypatch):
    import build_bundle as BB
    import g2_readers_g2 as RG

    lines = ["a,b"] + [f"{i},{i+1}" for i in range(100)]
    p = tmp_path / "r4.csv"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    indep = 101

    def w2(path):
        return (["a", "b"], [[str(i), str(i + 1)] for i in range(indep - 1 - 3)])

    def tbl(path):
        raise ValueError("delimited row width does not match header")

    def tol_fail(txt, name):
        return ([("pad", ["a", "b"], [["0", "1"]])], True, "delim")

    monkeypatch.setattr(RG, "read_tolerant_text", tol_fail)
    BB.read_w2 = w2
    BB.read_table = tbl
    BB.read_fallback = lambda p: (["a", "b"], [["0", "1"], ["2", "3"]])
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    C, _, hrf = _aggregate(det5, "rid", "H", payload)
    assert payload["rc_short"] == 1
    assert C["STOP_hold_reader_rowcount_short"] >= 1 or C["STOP_hold_reader_fail"] >= 1


def test_ruling4_old_slack_margin_now_rowcount_short(det5, tmp_path):
    import build_bundle as BB

    lines = ["a,b"] + [f"{i},{i+1}" for i in range(100)]
    p = tmp_path / "r4.csv"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    indep = 101

    def all_short(path):
        rows = [[str(i), str(i + 1)] for i in range(indep - 2)]
        return (["a", "b"], rows)

    BB.read_w2 = all_short
    BB.read_table = all_short
    BB.read_fallback = all_short
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["rc_short"] == 1


def test_ruling4_tol_full_no_stop(det5, tmp_path):
    import build_bundle as BB

    src = Path(__file__).resolve().parent / "fixtures" / "g226" / "w8_r10.csv"
    p = tmp_path / "w.csv"
    p.write_bytes(src.read_bytes())

    def w2(path):
        return (["c1"] * 8, [])

    def tbl(path):
        raise ValueError("delimited row width does not match header")

    BB.read_w2 = w2
    BB.read_table = tbl
    BB.read_fallback = lambda p: (["x"], [["1"], ["2"], ["3"]])
    det5._P = {"rid": [(p, "w2")]}
    det5._BP = {}
    _rid, payload, status, *_ = det5.read_open("rid", need_prim=False)
    assert payload["reader_fail"] == 0
    assert payload["rc_short"] == 0
    assert len(payload["rows"]) > 0
    C, _, hrf = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] == 0
    assert C["STOP_hold_reader_rowcount_short"] == 0


def test_parquet_strict_short(det5, tmp_path):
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


def test_zipm_determinism(det5, tmp_path, monkeypatch):
    import g2_readers_g2 as RG

    p = tmp_path / "d.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("b.csv", "h1,h2\n1,2\n")
        z.writestr("a.csv", "x,y\n3,4\n")

    monkeypatch.setattr(RG, "read_sheet_tables", lambda d, e: [])

    outs = []
    for _ in range(2):
        _purge()
        _stub_hub()
        if G2 not in sys.path:
            sys.path.insert(0, G2)
        import g2_det5 as D

        _rid, payload, status, *_ = _open_zip(D, p)
        outs.append((payload["keys_h"], payload["zipm"], payload["reader_log"]))
    assert outs[0] == outs[1]


def test_sheet_unsupported_stop(det5, tmp_path, monkeypatch):
    import g2_readers_g2 as RG

    p = tmp_path / "x.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("t.xlsx", b"0000")

    def boom(data, ext):
        raise ImportError("no openpyxl")

    monkeypatch.setattr(RG, "read_sheet_tables", boom)
    _rid, payload, status, *_ = _open_zip(det5, p)
    assert payload["zipm"]["zipm_sheet_unsupported"] == 1
    C, _, _ = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] >= 1


def test_rar_and_doc_and_binary_members(det5, tmp_path, monkeypatch):
    import g2_readers_g2 as RG

    p = tmp_path / "edge.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("readme.txt", "hello doc\n")
        z.writestr("secret", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
        z.writestr("bad.dat", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
        z.writestr("x.rar", b"Rar!\x1a\x07\x00")

    monkeypatch.setattr(RG, "read_sheet_tables", lambda d, e: [])
    _rid, payload, status, *_ = _open_zip(det5, p)
    zm = payload["zipm"]
    assert zm["zipm_members_doc"] == 1
    assert zm["zipm_members_nontab"] >= 1
    assert zm["zipm_text_binary"] == 1
    # D011-27 B5: a rar member is walked via bsdtar; a truncated one fails extraction (still a member failure).
    assert zm.get("zipm_archive_exc", 0) + zm["zipm_archive_unsupported"] == 1
    assert payload["reader_fail"] >= 1
    C, _, _ = _aggregate(det5, "rid", "H", payload)
    assert C["STOP_hold_reader_fail"] >= 1
