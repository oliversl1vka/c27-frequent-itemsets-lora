"""D011-27 B6: classes G (text record semantics), H (SpreadsheetML .xls) in BOTH engines; exact rule still enforced."""
import csv
import io
import random

import pytest

from test_g227_b5_classes import SKIP, TEXT_EXT, _both, _rows, _zip, eng  # noqa: F401  (fixture re-export)


def _csv_ref(txt, d):
    return sum(1 for r in csv.reader(io.StringIO(txt, newline=""), delimiter=d) if any(c.strip() for c in r))


def test_G_counters_match_csv_semantics_fuzz(eng):
    """Both independent counters (det5 find-scanner, verify4 regex) equal the csv module's logical records."""
    RG, V4 = eng
    rnd = random.Random(20261029)
    alpha = ["a", "b", " ", '"', '""', ",", ";", "\t", "\r", "\n", "\r\n", "x y", "\u00a0", "\u2028", "\x0c", "1"]
    for _ in range(6000):
        txt = "".join(rnd.choice(alpha) for _ in range(rnd.randint(0, 25)))
        for d in (",", ";", "\t"):
            r = _csv_ref(txt, d)
            assert RG._csv_record_count(txt, d) == r, (txt, d)
            assert V4._v_csv_logical_records(txt, d) == r, (txt, d)


def test_G_counters_not_the_reader():
    """The counters are not the csv module: a quoted field spanning lines is one record, a mid-field quote is literal."""
    import test_g227_b5_classes as B

    B._stub()
    import g2_readers_g2 as RG
    import g2_verify4 as V4

    txt = 'a,b\n1,"x\ny"\n2,he said "hi\n3,z\n'
    assert RG._csv_record_count(txt, ",") == 4 == V4._v_csv_logical_records(txt, ",") == _csv_ref(txt, ",")


def test_G1_prose_quotes_read_exact_both(eng, tmp_path):
    RG, V4 = eng
    txt = 'Title, subtitle\nHe said "yes, and\nthen" left, ok\n"Quoted, start" here\nplain, line\n'
    p = _zip(tmp_path, [("doc.txt", txt)])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and rg["tabular_unread"] == 0 and rg["counters"]["zipm_text_ok"] == 1
    assert vo == "ok" and vc["zip_tabular_unread"] == 0 and vc["zipm_text_ok"] == 1


def test_G2_narrow_header_padded_both(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("n.txt", "Header\n1,2,3\n4,5,6\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok"
    assert ("1", "2", "3") in _rows(rt) and ("4", "5", "6") in _rows(vt)


def test_G3_single_record_is_one_keyed_row_both(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("one.txt", "just one line, with a comma\n"), ("ws.txt", "alpha beta gamma\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and rg["counters"]["zipm_text_ok"] == 2 and rg["tabular_unread"] == 0
    assert vo == "ok" and vc["zipm_text_ok"] == 2 and vc["zip_tabular_unread"] == 0
    assert ("just one line", " with a comma") in _rows(rt) and ("alpha", "beta", "gamma") in _rows(rt)
    assert ("just one line", " with a comma") in _rows(vt) and ("alpha", "beta", "gamma") in _rows(vt)


def test_G4_bare_cr_lines_both(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("mac.csv", b"a,b\r1,2\r3,4\r")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok"
    assert _rows(rt) == [("1", "2"), ("3", "4")] == _rows(vt)


def test_G5_ws_mode_unicode_separator_is_not_a_line_both(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("w.txt", "x y\n1 2\u20283\n\u00a0\n4 5\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok", (rg["counters"], vc)


def test_G6_delimiters_only_member_is_empty_both(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("e.csv", ",,,\n  \n,\n"), ("d.csv", "a,b\n1,2\n")])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and rg["counters"]["zipm_text_empty"] == 1 and rg["tabular_unread"] == 0
    assert vo == "ok" and vc["zipm_text_empty"] == 1 and vc["zip_tabular_unread"] == 0


def test_G_exact_rule_still_fails_on_row_loss(eng, tmp_path, monkeypatch):
    """Rule 2 / 4: one dropped record => short, unread, exc:member, in both engines."""
    RG, V4 = eng
    p = _zip(tmp_path, [("d.csv", 'a,b\n1,"x\ny"\n2,3\n')])
    orig_rg, orig_v = RG.read_tolerant_text, V4._v_read_tolerant_text

    def drop_rg(txt, name):
        v, hc, m = orig_rg(txt, name)
        return [(n, h, r[:-1] if n == "pad" else r) for n, h, r in v], hc, m

    def drop_v(txt, name):
        v, hc, m = orig_v(txt, name)
        return [(n, h, r[:-1] if n == "pad" else r) for n, h, r in v], hc, m

    monkeypatch.setattr(RG, "read_tolerant_text", drop_rg)
    monkeypatch.setattr(V4, "_v_read_tolerant_text", drop_v)
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "exc:member" and rg["counters"]["zipm_text_short"] == 1 and rg["tabular_unread"] == 1
    assert vo == "exc:member" and vc["zipm_text_short"] == 1 and vc["zip_tabular_unread"] == 1
    assert rt == [] and vt == []


SSML = b"""<?xml version="1.0"?>
<?mso-application progid="Excel.Sheet"?>
<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">
 <Worksheet ss:Name="S1"><Table>
  <Row><Cell><Data ss:Type="String">k</Data></Cell><Cell><Data ss:Type="String">v</Data></Cell><Cell><Data ss:Type="String">w</Data></Cell></Row>
  <Row><Cell><Data ss:Type="String">a</Data></Cell><Cell ss:Index="3"><Data ss:Type="Number">2</Data></Cell></Row>
  <Row><Cell ss:MergeAcross="1"><Data ss:Type="String">m</Data></Cell><Cell><Data ss:Type="Number">3</Data></Cell></Row>
 </Table></Worksheet>
</Workbook>
"""


def test_H_spreadsheetml_xls_both(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("book.xls", SSML)])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and rg["counters"]["zipm_sheet_ok"] == 1 and rg["tabular_unread"] == 0
    assert vo == "ok" and vc["zipm_sheet_ok"] == 1 and vc["zip_tabular_unread"] == 0
    assert _rows(rt) == _rows(vt)
    assert sorted(tuple(r) for _l, _h, rows in rt for r in rows) == [("a", None, "2"), ("m", None, "3")]


def test_H_real_xls_garbage_still_fails(eng, tmp_path):
    RG, V4 = eng
    p = _zip(tmp_path, [("bad.xls", b"<html><body>not a workbook</body></html>")])
    rg, _rt, vo, vc, _vt = _both(RG, V4, p)
    assert rg["outcome"] == "exc:member" and rg["tabular_unread"] == 1
    assert vo == "exc:member" and vc["zip_tabular_unread"] == 1


def test_G7_sparse_nul_csv_is_text_both(eng, tmp_path):
    RG, V4 = eng
    body = "a,b\n" + "".join("%d,x%s\n" % (i, "\x00" if i % 50 == 0 else "") for i in range(400))
    p = _zip(tmp_path, [("n.txt", body.encode())])
    rg, rt, vo, vc, vt = _both(RG, V4, p)
    assert rg["outcome"] == "ok" and vo == "ok" and len(_rows(rt)) == 400 == len(_rows(vt))


def test_G7_dense_control_bytes_still_binary_both(eng, tmp_path):
    RG, V4 = eng
    blob = bytes(range(256)) * 64
    p = _zip(tmp_path, [("b.dat", blob)])
    rg, _rt, vo, vc, _vt = _both(RG, V4, p)
    assert rg["counters"]["zipm_text_binary"] == 1 and rg["tabular_unread"] == 1
    assert vc["zipm_text_binary"] == 1 and vc["zip_tabular_unread"] == 1


def test_G_counters_with_control_chars(eng):
    RG, V4 = eng
    rnd = random.Random(7)
    alpha = ["a", '"', ",", "\n", "\r", "\x00", "\x1f", " ", '""']
    for _ in range(3000):
        txt = "".join(rnd.choice(alpha) for _ in range(rnd.randint(0, 20)))
        r = _csv_ref(txt, ",")
        assert RG._csv_record_count(txt, ",") == r == V4._v_csv_logical_records(txt, ",")
