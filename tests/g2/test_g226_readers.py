"""D011-26 S4a: g2_readers_g2 tolerant CSV / ARFF / zip census."""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
FIX = Path(__file__).resolve().parent / "fixtures" / "g226"

TEXT_EXT = (".csv", ".txt", ".tsv", ".data", ".dat")
SKIP_PARTS: tuple[str, ...] = ()


@pytest.fixture(scope="module")
def R():
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_readers_g2 as mod

    return mod


def test_decode_text_utf8_sig(R):
    assert R.decode_text(b"\xef\xbb\xbfhi") == "hi"


def test_decode_text_cp1252(R):
    assert "\xe9" in R.decode_text(b"\xc9t\xe9")


def test_open_bytes_gz(R):
    raw = R.open_bytes(FIX / "tiny.csv.gz")
    assert b"x,y,z" in raw


def test_choose_delim_tsv(R):
    assert R.choose_delim("a\tb\n", "f.tsv") == "\t"
    assert R.choose_delim("a\tb\n", "f.tsv.gz") == "\t"


def test_w8_r10_pad_and_jointail(R):
    variants = R.read_tolerant_csv(FIX / "w8_r10.csv")
    assert [v[0] for v in variants] == ["pad", "jointail"]
    pad = variants[0]
    assert len(pad[1]) == 10
    assert pad[1][-2:] == ["_g2x8", "_g2x9"]
    assert all(len(r) == 10 for r in pad[2])
    jt = variants[1]
    assert len(jt[1]) == 8
    assert jt[2][0][-1] == "h,i,j"
    assert R.tolerant_data_rows(FIX / "w8_r10.csv") == 3


def test_w20_r19_pad(R):
    pad = R.read_tolerant_csv(FIX / "w20_r19.csv")[0]
    assert len(pad[1]) == 20
    assert pad[2][0][-1] is None


def test_w129_mixed(R, tmp_path):
    p = tmp_path / "wide.csv"
    hdr = ",".join(f"c{i}" for i in range(129))
    r129 = ",".join(str(i) for i in range(129))
    r130 = r129 + ",extra"
    p.write_text(hdr + "\n" + r129 + "\n" + r130 + "\n", encoding="utf-8")
    variants = R.read_tolerant_csv(p)
    pad = variants[0]
    assert len(pad[1]) == 130
    assert "jointail" in [v[0] for v in variants]
    jt = next(v for v in variants if v[0] == "jointail")
    assert len(jt[2][1]) == 129
    assert "," in jt[2][1][-1]


def test_quoted_qnone(R):
    names = [v[0] for v in R.read_tolerant_csv(FIX / "quoted.csv")]
    assert names == ["pad", "qnone"]


def test_tsv_and_counts(R):
    assert R.choose_delim(R.decode_text((FIX / "sample.tsv").read_bytes()), "sample.tsv") == "\t"
    assert R.tolerant_data_rows(FIX / "sample.tsv") == 2


def test_parse_arff_dense_sparse_attrs(R):
    h, rows = R.parse_arff((FIX / "dense.arff").read_bytes())
    assert h == ["id", "val"]
    assert len(rows) == 2
    h2, rows2 = R.parse_arff((FIX / "sparse.arff").read_bytes())
    assert rows2[0] == ["1.5", "0", "3"]
    h3, rows3 = R.parse_arff((FIX / "attrs.arff").read_bytes())
    assert h3 == ["col one", "col two"]
    assert rows3[0][0] is None


def test_arff_errors(R):
    with pytest.raises(ValueError):
        R.parse_arff((FIX / "bad_width.arff").read_bytes())
    with pytest.raises(ValueError):
        R.parse_arff((FIX / "no_data.arff").read_bytes())


def test_arff_data_lines(R):
    raw = (FIX / "dense.arff").read_bytes()
    assert R.arff_data_lines(raw) == len(R.parse_arff(raw)[1])


def test_read_arff_zip_and_sniff(R):
    one = R.read_arff_path(FIX / "one_arff.zip")
    assert len(one) == 1
    sniff = R.read_arff_path(FIX / "sniff_arff.zip")
    assert len(sniff) == 1
    assert len(sniff[0][2]) == 2


def test_read_arff_zip_empty(R):
    with pytest.raises(ValueError):
        R.read_arff_path(FIX / "no_arff.zip")


def test_arff_self_plain(R):
    mem = R.arff_members(FIX / "dense.arff")
    assert mem[0][0] == "self"


def test_parquet_rows(R, tmp_path):
    p = tmp_path / "t.parquet"
    tbl = pa.table({"a": [1, 2, 3]})
    pq.write_table(tbl, p)
    assert R.parquet_rows(p) == 3


def test_zip_member_census(R):
    c = R.zip_member_census(FIX / "one_arff.zip")
    assert c["members"] == 1
    assert ".arff" in c["by_ext"]


def test_zip_text_member_rows(R):
    label, n = R.zip_text_member_rows(FIX / "text_members.zip", (TEXT_EXT, SKIP_PARTS))
    assert len(label) == 12
    assert n == 11


def test_cp1252_csv(R):
    variants = R.read_tolerant_csv(FIX / "cp1252.csv")
    assert variants[0][2][0][0].startswith("\xc9") or "É" in variants[0][2][0][0]


def _run_digest(script: str, seed: int) -> str:
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = str(seed)
    out = subprocess.check_output(
        ["/workspace/.venv-fam/bin/python", "-c", script],
        env=env,
        cwd=ROOT,
        text=True,
    )
    return out.strip()


def test_determinism_readers(R):
    csv_path = FIX / "w8_r10.csv"
    arff_path = FIX / "one_arff.zip"
    script_csv = f"""
import sys, hashlib
sys.path.insert(0, {G2!r})
import g2_readers_g2 as R
p = {str(csv_path)!r}
print(hashlib.sha256(repr(R.read_tolerant_csv(p)).encode()).hexdigest())
"""
    script_arff = f"""
import sys, hashlib
sys.path.insert(0, {G2!r})
import g2_readers_g2 as R
p = {str(arff_path)!r}
print(hashlib.sha256(repr(R.read_arff_path(p)).encode()).hexdigest())
"""
    csv_d = {_run_digest(script_csv, s) for s in (1, 2, 99)}
    arff_d = {_run_digest(script_arff, s) for s in (1, 2, 99)}
    assert len(csv_d) == 1
    assert len(arff_d) == 1
