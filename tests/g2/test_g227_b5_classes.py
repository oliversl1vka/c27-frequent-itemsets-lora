"""D011-27 B5: one test per s27a issue class, in BOTH engines (det5 via g2_readers_g2, verify4 via its own zipm)."""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import types
import zipfile

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
TEXT_EXT = (".csv", ".tsv", ".txt", ".dat", ".data", "")
SKIP = ("__macosx", "readme", "licence", "license")


def _stub():
    for name in list(sys.modules):
        if name.startswith("g2_") or name in ("canon_memo", "build_bundle", "sig", "c27", "c27.parse"):
            del sys.modules[name]
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: None
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    bb.TEXT_EXT = TEXT_EXT
    bb.SKIP_NAME_PARTS = SKIP
    bb.nfc = lambda x: x
    sys.modules["build_bundle"] = bb
    parse = types.ModuleType("c27.parse")
    parse.parse_fdc_ingredients = lambda text: ([], [], None)
    parse.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse
    sig = types.ModuleType("sig")
    sig.sig = lambda h, rows: {"canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]}
    sys.modules["sig"] = sig
    prep = types.ModuleType("g2_prep_det")
    prep.prep_table_det = lambda *a, **k: None
    sys.modules["g2_prep_det"] = prep
    if G2 not in sys.path:
        sys.path.insert(0, G2)


@pytest.fixture()
def eng(tmp_path, monkeypatch):
    _stub()
    monkeypatch.setenv("G2_ZIPM_TMP", str(tmp_path / "ztmp"))
    import g2_readers_g2 as RG
    import g2_verify4 as V4

    return RG, V4


def _zip(tmp_path, members, name="t.zip"):
    p = tmp_path / name
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in members:
            z.writestr(n, d)
    return p


def _both(RG, V4, p):
    """-> (det5 result dict, det5 tables, v4 outcome, v4 counters, v4 tables); det5 is streamed via on_table."""
    rg_t = []
    rg = RG.read_zipm(p, TEXT_EXT, SKIP, on_table=lambda l, h, r: rg_t.append((l, h, r)))
    assert rg["tables"] == []  # streamed, never accumulated
    v_t = []
    _t, vo, vc, _tt, _f = V4._v_zipm_read_path(p, lambda l, h, r: v_t.append((l, h, r)))
    assert _t == []
    return rg, rg_t, vo, vc, v_t


def _rows(tables):
    return sorted(tuple(x) for _l, _h, r in tables for x in r)


# ---- A: legacy 8-bit text is text (no NUL, no binary magic) ----
def test_class_A_latin1_text_member_read(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("d.txt", "name;val\ncaf\xe9;1\nna\xefve;2\n".encode("latin-1"))])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and rg["counters"]["zipm_text_ok"] == 1 and rg["tabular_unread"] == 0
    assert vo == "ok" and vc["zipm_text_ok"] == 1 and vc["zip_tabular_unread"] == 0
    assert len(_rows(rt)) == 2 and len(_rows(vt)) == 2


def test_class_A_nul_bytes_still_binary(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("d.csv", b"a,b\x00\x00\x01\n")])
    rg, _rt, vo, vc, _vt = _both(RG, V4, p)
    assert rg["outcome"] == "exc:member" and rg["counters"]["zipm_text_binary"] == 1 and rg["tabular_unread"] == 1
    assert vo == "exc:member" and vc["zipm_text_binary"] == 1 and vc["zip_tabular_unread"] == 1


# ---- B: single-column tables; numeric first cell is data ----
def test_class_B_single_column_numeric_all_rows_keyed(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("s.data", "5\n7\n9\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok"
    assert _rows(rt) == [("5",), ("7",), ("9",)] == _rows(vt)


def test_class_B_single_column_named_header(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("s.csv", "val\n5\n7\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok"
    assert _rows(rt) == [("5",), ("7",)] == _rows(vt)
    assert rt[0][1] == ["val"] and vt[0][1] == ["val"]


# ---- C: empty member: 0 records, read, nothing to key ----
def test_class_C_empty_member_ok(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("e.txt", b""), ("blank.csv", b"\n \n"), ("x.csv", b"a,b\n1,2\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and rg["counters"]["zipm_text_empty"] == 2 and rg["tabular_unread"] == 0
    assert vo == "ok" and vc["zipm_text_empty"] == 2 and vc["zip_tabular_unread"] == 0
    assert _rows(rt) == _rows(vt) == [("1", "2")]


# ---- D: Unix compress (.Z): det5 in-process LZW, verify4 gzip -dc ----
def _lzw_compress(data, maxbits=16):
    """Reference ncompress-format compressor (block mode, no CLEAR); validated against gzip -dc below."""
    out = bytearray(b"\x1f\x9d" + bytes([0x80 | maxbits]))
    acc = nacc = 0
    group_bits = 0
    nbits = 9
    maxcode = (1 << nbits) - 1
    free = 257
    cap = 1 << maxbits
    table = {bytes([i]): i for i in range(256)}

    def put(code):
        nonlocal acc, nacc, group_bits, nbits, maxcode
        acc |= code << nacc
        nacc += nbits
        group_bits += nbits
        while nacc >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            nacc -= 8
        if free > maxcode and nbits < maxbits:
            span = nbits * 8
            pad = (-group_bits) % span
            acc_bits = pad
            while acc_bits > 0:
                take = min(acc_bits, 8 - nacc if nacc else 8)
                nacc += take
                acc_bits -= take
                if nacc >= 8:
                    out.append(acc & 0xFF)
                    acc >>= 8
                    nacc -= 8
            group_bits = 0
            nbits += 1
            maxcode = (1 << nbits) - 1

    w = b""
    for b in data:
        wc = w + bytes([b])
        if wc in table:
            w = wc
            continue
        put(table[w])
        if free < cap:
            table[wc] = free
            free += 1
        w = bytes([b])
    if w:
        put(table[w])
    if nacc:
        out.append(acc & 0xFF)
    return bytes(out)


@pytest.mark.skipif(shutil.which("gzip") is None, reason="gzip oracle")
def test_class_D_unlzw_matches_gzip_oracle(eng):
    RG, _V4 = eng
    import random

    rnd = random.Random(7)
    words = [("w%d" % i).encode() for i in range(5000)]
    plain = b"\n".join(b",".join(rnd.choice(words) for _ in range(6)) for _ in range(40000))
    z = _lzw_compress(plain)
    oracle = subprocess.run(["gzip", "-dc"], input=z, capture_output=True, check=True).stdout
    assert oracle == plain  # the reference compressor is right
    assert RG._unlzw(z) == plain


@pytest.mark.skipif(shutil.which("gzip") is None, reason="verify4 uses gzip -dc")
def test_class_D_z_member_both_engines(eng, tmp_path):
    RG, V4 = eng
    plain = b"a,b\n" + b"".join(b"%d,%d\n" % (i, i * i) for i in range(3000))
    p = _zip(tmp_path, [("data.csv.Z", _lzw_compress(plain))])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok"
    assert len(_rows(rt)) == 3000 and _rows(rt) == _rows(vt)


def test_class_D_z_without_magic_still_fails(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("x.z", b"hello")])
    rg, _rt, vo, vc, _vt = _both(RG, V4, p)
    assert rg["outcome"] == "exc:member" and rg["counters"]["zipm_archive_unsupported"] == 1
    assert vo == "exc:member" and vc["zipm_archive_unsupported"] == 1


# ---- E: AppleDouble stub named *.zip is metadata, a real bad nested zip still fails ----
def test_class_E_appledouble_is_doc_bad_nested_zip_fails(eng, tmp_path):
    RG, V4 = eng
    ad = b"\x00\x05\x16\x07\x00\x02\x00\x00" + b"Mac OS X        " + b"\x00" * 200
    p = _zip(tmp_path, [("data/._inner.zip", ad), ("ok.csv", "a,b\n1,2\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and rg["counters"]["zipm_members_doc"] == 1
    assert vo == "ok" and vc["zipm_members_doc"] == 1
    p2 = _zip(tmp_path, [("inner.zip", b"PK\x03\x04garbage")], "bad.zip")
    rg, _rt, vo, vc, _vt = _both(RG, V4, p2)
    assert rg["outcome"] == "exc:member" and rg["counters"]["zipm_nested_bad"] == 1 and rg["tabular_unread"] == 1
    assert vo == "exc:member" and vc["zipm_nested_bad"] == 1 and vc["zip_tabular_unread"] == 1


# ---- F: a '.gz' member without gzip magic is its raw bytes; a broken real gzip still fails ----
def test_class_F_gz_without_magic_read_raw(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("t.csv.gz", b"a,b\n1,2\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok" and _rows(rt) == _rows(vt) == [("1", "2")]
    p2 = _zip(tmp_path, [("t.csv.gz", b"\x1f\x8bbroken")], "b.zip")
    rg, _rt, vo, vc, _vt = _both(RG, V4, p2)
    assert rg["outcome"] == "exc:member" and rg["counters"]["zipm_bad_gz"] == 1 and rg["tabular_unread"] == 1
    assert vo == "exc:member" and vc["zipm_bad_gz"] == 1 and vc["zip_tabular_unread"] == 1


# ---- I: delimiter-only lines are empty records in both independent counts ----
def test_class_I_delimiter_only_lines_exact(eng, tmp_path):
    RG, V4 = eng
    body = "a,b,c\r\n1,2,3\r\n,,\r\n4,5,6\r\n"
    p = _zip(tmp_path, [("m.csv", body)])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok"
    assert RG.independent_logical_records_text(body, "m.csv") == 3
    assert V4._v_indep_for_text_bytes(body.encode(), "m.csv") == 3


def test_class_I_v4_quoted_only_record_counted(eng):
    _RG, V4 = eng
    data = b'"a","b"\n"1","2"\n'
    assert V4._v_byte_logical_records(data, b",") == 2
    assert V4._v_byte_logical_records(b'x\n",",\n', b",") == 2  # a quoted delimiter is content
    assert V4._v_byte_logical_records(b"a,b\n,,\n1,2\n", b",") == 2  # quote-free fast path


# ---- tar walked in both (Python tarfile in verify4; bsdtar in det5 when present) ----
def _tar_bytes(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for n, d in members:
            ti = tarfile.TarInfo(n)
            ti.size = len(d)
            tf.addfile(ti, io.BytesIO(d))
    return buf.getvalue()


def test_tar_member_verify4(eng, tmp_path):
    _RG, V4 = eng
    p = _zip(tmp_path, [("pack.tar", _tar_bytes([("d/x.csv", b"a,b\n1,2\n3,4\n")]))])
    _t, vo, vc, _tt, _f = V4._v_zipm_read_path(p)
    assert vo == "ok" and vc["zipm_members_archive"] == 1 and vc["zipm_text_ok"] == 1


@pytest.mark.skipif(not any(os.access(c, os.X_OK) for c in ("/opt/tljh/user/bin/bsdtar", "/usr/bin/bsdtar")) and shutil.which("bsdtar") is None, reason="bsdtar")
def test_tar_member_det5(eng, tmp_path):
    RG, _V4 = eng
    p = _zip(tmp_path, [("pack.tar", _tar_bytes([("d/x.csv", b"a,b\n1,2\n3,4\n")]))])
    rg = RG.read_zipm(p, TEXT_EXT, SKIP)
    assert rg["outcome"] == "ok" and rg["counters"]["zipm_members_archive"] == 1


def test_archive_extract_failure_is_member_failure(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("x.rar", b"Rar!\x1a\x07\x00junk")])
    rg, _rt, vo, vc, _vt = _both(RG, V4, p)
    assert rg["outcome"] == "exc:member" and rg["counters"]["zipm_archive_exc"] == 1 and rg["tabular_unread"] == 1
    assert vo == "exc:member" and vc["zipm_archive_exc"] == 1 and vc["zip_tabular_unread"] == 1
    assert not os.listdir(str(tmp_path / "ztmp"))  # temp dirs cleaned


# ---- J: exc:member is not retried; heavy zips route to phase 2 ----
def test_class_J_member_failure_not_retried_both(eng, tmp_path, monkeypatch):
    _stub()
    import g2_det5 as D5
    import g2_verify4 as V4

    p = _zip(tmp_path, [("bad.csv", b"\x00\x01")])
    calls = {"d": 0, "v": 0}
    orig_d, orig_v = D5.RG.read_zipm, V4._v_zipm_read_path

    def cd(*a, **k):
        calls["d"] += 1
        return orig_d(*a, **k)

    def cv(*a, **k):
        calls["v"] += 1
        return orig_v(*a, **k)

    monkeypatch.setattr(D5.RG, "read_zipm", cd)
    monkeypatch.setattr(V4, "_v_zipm_read_path", cv)
    _zm, o, _a, retried, _e = D5._read_zipm_retry(p)
    assert o == "exc:member" and retried is False and calls["d"] == 1
    _t, o, _a, retried, _e, _c = V4._read_zipm_retry(p)
    assert o == "exc:member" and retried is False and calls["v"] == 1


def test_class_J_heavy_routing_both(eng, tmp_path, monkeypatch):
    _stub()
    import g2_det5 as D5
    import g2_verify4 as V4
    from pathlib import Path

    p = _zip(tmp_path, [("a.csv", b"x" * 5000), ("b.csv", b"y" * 5000)])
    assert not D5._record_oversize("r", {"r": [(Path(p), "w2")]})
    assert not V4._record_oversize("r", {"r": {(str(p), "w2")}})
    monkeypatch.setattr(D5, "HEAVY_TOTAL_BYTES", 8000)
    monkeypatch.setattr(V4, "_V_BIG_SUM", 8000)
    assert D5._record_oversize("r", {"r": [(Path(p), "w2")]})
    assert V4._record_oversize("r", {"r": {(str(p), "w2")}})
    q = _zip(tmp_path, [("n.zip", b"PK\x03\x04" + b"z" * 3000), ("c.csv", b"a,b\n")], "q.zip")
    monkeypatch.setattr(D5, "HEAVY_PACKED_MEMBER_BYTES", 1000)
    monkeypatch.setattr(V4, "_V_BIG_PACKED", 1000)
    monkeypatch.setattr(D5, "HEAVY_TOTAL_BYTES", 10 ** 9)
    monkeypatch.setattr(V4, "_V_BIG_SUM", 10 ** 9)
    assert D5._record_oversize("r", {"r": [(Path(q), "w2")]})
    assert V4._record_oversize("r", {"r": {(str(q), "w2")}})


# ---- rule 2 still exact after the fixes: one lost row is a failure in both ----
def test_exact_rowcount_still_enforced(eng, tmp_path, monkeypatch):
    RG, V4 = eng
    p = _zip(tmp_path, [("m.csv", "a,b\n1,2\n3,4\n")])
    monkeypatch.setattr(RG, "independent_logical_records_text", lambda t, n: 4)
    monkeypatch.setattr(V4, "_v_indep_for_text_bytes", lambda d, n: 4)
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "exc:member" and rg["counters"]["zipm_text_short"] == 1 and rt == []
    assert vo == "exc:member" and vc["zipm_text_short"] == 1 and vt == []
