"""D011-27 slice B1: ARFF backslash escapes in dense rows."""
import csv
import io
import os
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
FIX227 = Path(__file__).resolve().parent / "fixtures" / "g227"
FIX226 = Path(__file__).resolve().parent / "fixtures" / "g226"


def _ref_split_arff_values(line: str) -> list[str]:
    values: list[str] = []
    current: list[str] = []
    quote: str | None = None
    escaped = False
    for ch in line:
        if escaped:
            current.append(ch)
            escaped = False
        elif ch == "\\" and quote:
            escaped = True
        elif quote:
            if ch == quote:
                quote = None
            else:
                current.append(ch)
        elif ch in ("'", '"'):
            quote = ch
        elif ch == ",":
            values.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if quote:
        raise ValueError("unterminated quoted ARFF value")
    values.append("".join(current).strip())
    return values


@pytest.fixture(scope="module")
def R():
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_readers_g2 as mod

    return mod


@pytest.fixture()
def verify4(tmp_path):
    import ast
    import collections
    import hashlib
    import types

    for name in list(sys.modules):
        if name.startswith("g2_") or name in ("canon_memo", "build_bundle", "sig", "c27", "c27.parse"):
            del sys.modules[name]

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
    prep_mod = types.ModuleType("g2_prep_det")
    prep_mod.prep_table_det = lambda *a, **k: None
    sys.modules["g2_prep_det"] = prep_mod

    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_verify4 as m

    m._VERIFY_RD = str(tmp_path)
    return m


def _g227_fixture_paths():
    out = []
    for p in sorted(FIX227.iterdir()):
        name = p.name.casefold()
        if name.endswith(".arff") or name.endswith(".zip"):
            out.append(p)
    return out


def _arff_data_line_strings(raw: bytes) -> list[str]:
    lines: list[str] = []
    in_data = False
    for line in raw.decode("utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        if s.casefold().startswith("@data"):
            in_data = True
            continue
        if not in_data:
            continue
        if s.startswith("{"):
            continue
        lines.append(line.rstrip("\n"))
    return lines


@pytest.mark.parametrize("fixture_path", _g227_fixture_paths(), ids=lambda p: p.name)
def test_g227_readers_and_verify4_match_reference(fixture_path, R, verify4):
    raw_members: list[tuple[str, bytes]]
    if fixture_path.suffix.casefold() == ".zip":
        with zipfile.ZipFile(fixture_path) as zf:
            raw_members = [
                (info.filename, zf.read(info.filename))
                for info in zf.infolist()
                if info.filename.casefold().endswith(".arff")
            ]
    else:
        raw_members = [("self", fixture_path.read_bytes())]

    rg_tables = R.read_arff_path(fixture_path)
    v4_tables = verify4._v_arff_read(fixture_path)
    assert len(rg_tables) == len(v4_tables) == len(raw_members)

    for (lbl, raw), (_l1, h1, rows1), (_l2, h2, rows2) in zip(
        raw_members, rg_tables, v4_tables
    ):
        n_attr = len(h1)
        assert h1 == h2
        assert len(rows1) == len(rows2) == R.arff_data_lines(raw)
        assert len(rows1) == verify4._v_arff_lines(raw)
        assert all(len(r) == n_attr for r in rows1)
        assert rows1 == rows2

        for line, row in zip(_arff_data_line_strings(raw), rows1):
            ref_raw = _ref_split_arff_values(line)
            assert len(ref_raw) == n_attr
            ref_cells = [None if c == "?" else c for c in ref_raw]
            norm = [None if c is None else c for c in row]
            assert norm == ref_cells


def test_unterminated_quote_raises(R, verify4):
    bad = "1,'open,2,3,4"
    with pytest.raises(ValueError, match="arff row width mismatch"):
        R._parse_dense_line(bad, 4)
    with pytest.raises(ValueError, match="arff row width mismatch"):
        verify4._v_arff_dense(bad, 4)


def test_determinism_escapes(R, verify4):
    p = FIX227 / "escapes_4.arff"
    assert R.read_arff_path(p) == R.read_arff_path(p)
    assert verify4._v_arff_read(p) == verify4._v_arff_read(p)


@pytest.mark.parametrize(
    "fixture_path",
    sorted(FIX226.glob("*.arff")),
    ids=lambda p: p.name,
)
def test_g226_arff_regression_rg_vs_verify4(fixture_path, R, verify4):
    try:
        expected = R.read_arff_path(fixture_path)
    except ValueError as exc:
        with pytest.raises(ValueError) as ri:
            verify4._v_arff_read(fixture_path)
        assert type(ri.value) is type(exc)
        return
    assert verify4._v_arff_read(fixture_path) == expected


@pytest.mark.parametrize(
    "fixture_path",
    sorted(FIX226.glob("*.arff")),
    ids=lambda p: p.name,
)
def test_g226_plain_lines_csv_quotechar_single(R, fixture_path):
    raw = fixture_path.read_bytes()
    try:
        headers, rows = R.parse_arff(raw)
    except ValueError:
        return
    n = len(headers)
    for line, row in zip(_arff_data_line_strings(raw), rows):
        if "\\" in line:
            continue
        try:
            csv_row = next(
                csv.reader(
                    io.StringIO(line),
                    delimiter=",",
                    quotechar="'",
                    skipinitialspace=True,
                )
            )
        except csv.Error:
            continue
        if len(csv_row) != n:
            continue
        expected = []
        for c in csv_row:
            c = c.strip()
            expected.append(None if c == "?" else c)
        norm = [None if c is None else c for c in row]
        assert norm == expected


def test_fuzz_escaped_split_matches_reference(R, verify4):
    """Review fix: verify4's independent splitter must equal the reference on arbitrary lines."""
    import random

    rnd = random.Random(20261029)
    alphabet = ["a", "b", " ", ",", "'", '"', "\\", "x,y"]
    for _ in range(20000):
        line = "".join(rnd.choice(alphabet) for _ in range(rnd.randint(0, 14)))
        try:
            ref = _ref_split_arff_values(line)
        except ValueError:
            ref = None
        for fn in (R._split_escaped, verify4._v_arff_split_escaped):
            try:
                got = fn(line)
            except ValueError:
                got = None
            assert got == ref, (fn.__name__, line, got, ref)
