"""D011-27 B3: verify4 zipm reader, strict rowcounts, whitespace tolerant text."""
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


def _member_label(chain_name):
    return hashlib.sha256(chain_name.encode("utf-8")).hexdigest()[:12]


def _stub_bb(prep_det_fn=None):
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: None
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    bb.TEXT_EXT = (".csv", ".tsv", ".txt", ".dat", ".data", "")
    bb.SKIP_NAME_PARTS = ("__macosx", "readme", "licence", "license")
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
            "VERIFY_hold_reader_rowcount_short": 0,
        }
    )


def _build_canonical_zip(tmp_path, sheet_hook=None):
    p = tmp_path / "canonical.zip"
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z2:
        z2.writestr("inner.csv", "i1,i2\n10,11\n20,21\n")
    csvgz = io.BytesIO()
    with gzip.GzipFile(fileobj=csvgz, mode="wb") as g:
        g.write(b"p,q\n7,8\n9,10\n")
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("semi.csv", "a;b\n1;2\n3;4\n")
        z.writestr("tab.tsv", "x\ty\tz\n1\t2\t3\n4\t5\t6\n")
        z.writestr("plain.txt", "h1 h2 h3\n1 2 3\n4 5 6\n")
        z.writestr("nested.zip", inner.getvalue())
        z.writestr("data.csv.gz", csvgz.getvalue())
        z.writestr("sheet.xlsx", b"dummy")
        z.writestr("cols.meta", b"\xff\xfe invalid\n")
        z.writestr("readme.txt", "licence note\n")
    return p


# Cross-check: labels / classes / pad row counts for the canonical synthetic zip (spec example shape).
_HEADER_WIDTH = {
    "semi.csv": 2,
    "tab.tsv": 3,
    "plain.txt": 3,
    "nested.zip!inner.csv": 2,
    "data.csv.gz": 2,
    "sheet.xlsx": 2,
}
_CANONICAL_EXPECT = {
    "semi.csv": ("text", 2, "072d58c97a4c"),
    "tab.tsv": ("text", 2, "0f22a25a87fc"),
    "plain.txt": ("text", 2, "a8404455861b"),
    "nested.zip!inner.csv": ("text", 2, "285e26536eae"),
    "data.csv.gz": ("text", 2, "cedc238ef42d"),
    "sheet.xlsx": ("sheet", 2, "3e308b99640c"),
    "cols.meta": ("nontab", None, _member_label("cols.meta")),
    "readme.txt": ("doc", None, "9e6e47720509"),
}


def test_zipm_canonical_crosscheck(verify4, tmp_path, monkeypatch):
    p = _build_canonical_zip(tmp_path)

    def fake_sheet(data, ext):
        return [(["s1", "s2"], [["1", "2"], ["3", "4"]])]

    monkeypatch.setattr(verify4, "_v_read_sheet_member", fake_sheet)
    _tables, outcome, counters, tables, _fail = verify4._v_zipm_read_path(p)
    assert outcome == "ok"
    assert counters["zipm_members_text"] == 5
    assert counters["zipm_members_sheet"] == 1
    assert counters["zipm_members_doc"] == 1
    assert counters["zipm_members_nontab"] == 1
    assert counters["zipm_text_ok"] == 5
    assert counters["zipm_sheet_ok"] == 1
    assert counters["zipm_members_nested_zip"] == 1
    by_label = {}
    for label, h, rows in tables:
        by_label[label] = (len(h), len(rows))
    for chain, (cls, pad_rows, label) in _CANONICAL_EXPECT.items():
        assert _member_label(chain) == label
        if cls in ("text", "sheet") and pad_rows is not None:
            assert by_label[label] == (_HEADER_WIDTH[chain], pad_rows)


def test_ws_headerless_10800_ok(verify4, tmp_path):
    lines = [" ".join(str(i * 20 + j) for j in range(20)) for i in range(53)]
    body = "\n".join(lines) + "\n"
    p = tmp_path / "ws.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("wide.dat", body)
    _t, outcome, counters, tables, _f = verify4._v_zipm_read_path(p)
    assert outcome == "ok"
    assert counters["zipm_text_ok"] == 1
    label = _member_label("wide.dat")
    pad = next(len(r) for _l, _h, r in tables if _l == label)
    indep = verify4._v_indep_for_text_bytes(body.encode(), "wide.dat")
    assert pad == 53 == indep


def test_ws_headerless_fb_short_info_not_stop(verify4, tmp_path, monkeypatch):
    import build_bundle as BB

    lines = [" ".join(str(j) for j in range(5)) for _ in range(10)]
    body = "\n".join(lines) + "\n"
    p = tmp_path / "wsfb.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("nums.txt", body)
    short_fb = (["a", "b", "c", "d", "e"], [lines[0].split()] * 8)

    BB.read_w2 = BB.read_table = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_fallback = lambda path: short_fb
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] == 0
    assert meta.get("info_zip_fb_short", 0) >= 1
    C = _hold_counter()
    verify4._verify_open_reader_flags("famH", {"famH"}, set(), meta["reader_fail"], 1, C)
    assert C["VERIFY_hold_reader_fail"] == 0


def test_zipm_text_short_reader_fail(verify4, tmp_path, monkeypatch):
    import build_bundle as BB

    p = tmp_path / "short.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("t.csv", "a,b\n1,2\n3,4\n5,6\n")
    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    real_indep = verify4._v_indep_for_text_bytes

    def big_indep(data, name):
        if name == "t.csv":
            return 99
        return real_indep(data, name)

    monkeypatch.setattr(verify4, "_v_indep_for_text_bytes", big_indep)
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] >= 1
    assert meta["zipm_text_short"] >= 1


def test_zip_depth4_too_deep(verify4, tmp_path):
    cur = io.BytesIO()
    with zipfile.ZipFile(cur, "w") as z:
        z.writestr("deep.csv", "a,b\n1,2\n")
    data = cur.getvalue()
    for _ in range(5):
        nxt = io.BytesIO()
        with zipfile.ZipFile(nxt, "w") as z:
            z.writestr("n.zip", data)
        data = nxt.getvalue()
    p = tmp_path / "deep.zip"
    p.write_bytes(data)
    _t, outcome, counters, _tb, _f = verify4._v_zipm_read_path(p)
    assert counters["zipm_too_deep"] >= 1
    import build_bundle as BB

    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] >= 1


def test_ruling4_tol_ok_covers_short_bb(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "r4.csv"
    lines = ["a,b"] + [f"{i},{i+1}" for i in range(20)]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    short = (["a", "b"], [["1", "2"]])

    def tbl(path):
        raise ValueError("delimited row width does not match header")

    BB.read_w2 = lambda path: short
    BB.read_table = tbl
    BB.read_fallback = lambda path: (["a", "b"], [["1", "2"], ["3", "4"]])
    verify4._PM = {"rid": [(str(p), "w2")]}
    out = verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] == 0
    assert out[11] == 0


def test_ruling4_all_sources_short_stop(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "tight.csv"
    lines = ["a,b"] + [f"{i},{i+1}" for i in range(15)]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    indep = verify4._v_indep_rows2(str(p))
    almost = (["a", "b"], [[str(i), str(i + 1)] for i in range(indep - 2)])

    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: almost
    verify4._PM = {"rid": [(str(p), "w2")]}
    out = verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert out[11] >= 1
    assert meta["reader_fail"] == 0


def test_parquet_strict_short(verify4, tmp_path):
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


def test_zipm_deterministic(verify4, tmp_path, monkeypatch):
    p = _build_canonical_zip(tmp_path)
    monkeypatch.setattr(
        verify4,
        "_v_read_sheet_member",
        lambda data, ext: [(["h1", "h2"], [["1", "2"]])],
    )
    a = verify4._v_zipm_read_path(p)
    b = verify4._v_zipm_read_path(p)
    assert a[1:] == b[1:]


def test_sheet_unsupported_stop(verify4, tmp_path, monkeypatch):
    import build_bundle as BB

    p = tmp_path / "x.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("t.xlsx", b"not-xlsx")
    monkeypatch.setattr(verify4, "_v_read_sheet_member", lambda *a, **k: (_ for _ in ()).throw(ValueError("sheet_unsupported")))
    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] >= 1


def test_rar_member_stop(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "r.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("x.rar", b"Rar!\x1a\x07\x00")
    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] >= 1
    assert meta.get("zipm_archive_exc", 0) + meta["zipm_archive_unsupported"] >= 1


def test_readme_doc_no_stop(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "d.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("readme.txt", "hello\n")
    BB.read_w2 = BB.read_table = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_fallback = lambda path: (["a", "b"], [["1", "2"]])
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] == 0
    assert meta["zipm_members_doc"] >= 1


def test_noext_binary_nontab_no_stop(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "b.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("data", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    BB.read_w2 = BB.read_table = lambda path: (_ for _ in ()).throw(OSError("no"))
    BB.read_fallback = lambda path: (["a", "b"], [["1", "2"]])
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] == 0


def test_dat_binary_stop(verify4, tmp_path):
    import build_bundle as BB

    p = tmp_path / "bin.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("x.dat", b"\x89PNG\r\n\x1a\n")
    BB.read_w2 = BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    verify4._PM = {"rid": [(str(p), "w2")]}
    verify4.scan("rid", need_prim=False)
    meta = verify4._load_scan_meta(str(tmp_path), "rid")
    assert meta["reader_fail"] >= 1
    assert meta["zipm_text_binary"] >= 1
