"""Tests for g2g3_canon (stdlib; no row-level assertions in failures)."""
from __future__ import annotations

import hashlib
import importlib.util
import sys
import copy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
G2 = ROOT / "src" / "g2"


def _real_c27_pkg():
    # executor review: other suites stub sys.modules["c27"]; drop non-package stubs so src/c27 imports cleanly
    m = sys.modules.get("c27")
    if m is not None and not hasattr(m, "__path__"):
        for k in [k for k in sys.modules if k == "c27" or k.startswith("c27.")]:
            del sys.modules[k]
    src = str(ROOT / "src")
    if src in sys.path:
        sys.path.remove(src)
    sys.path.insert(0, src)


@pytest.fixture(scope="module")
def canon():
    sys.path.insert(0, str(G2))
    import g2g3_canon as m

    return m


@pytest.fixture(scope="module")
def sig_mod():
    spec = importlib.util.spec_from_file_location("c26_sig", ROOT / "src" / "c26" / "sig.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sample_attr_case():
    _real_c27_pkg()
    from c27.gen import make_case, render

    c = make_case(42, surface="attribute")
    text = render(c)
    c["sha256"] = hashlib.sha256(text.encode()).hexdigest()
    c["family_id"] = "fam-open-1"
    c["source_type"] = "open"
    return c


def test_constants(canon):
    assert canon.CANON_VERSION == "c27-g2g3-canon-3"
    assert canon.BANDS * canon.ROWS_PER_BAND == canon.MH_PERMS
    assert canon.NEAR_DUP_J == 0.8


def test_c26_matches_sig(canon, sig_mod):
    case = _sample_attr_case()
    cols = case["columns"]
    table = case["table"]
    rows = [["" if row.get(c) is None else str(row.get(c)) for c in cols] for row in table]
    expected = sig_mod.sig(cols, rows)["canon_sha"]
    assert canon.c26_canon(case) == expected


def test_minhash_pack_roundtrip(canon):
    case = _sample_attr_case()
    mh = canon.minhash(canon.tokens(case))
    assert len(mh) == canon.MH_PERMS
    packed = canon.pack_mh(mh)
    back = canon.unpack_mh(packed)
    assert back == mh


def test_case_record_keys(canon):
    case = _sample_attr_case()
    rec = canon.case_record(case)
    for k in ("fk", "src", "sf", "ch", "sh", "rs", "mh", "tk", "mv", "tv", "c26", "rk", "vk", "nv"):
        assert k in rec
    assert len(rec["rs"]) == 64


def test_tk_tv_roundtrip(canon):
    case = _sample_attr_case()
    rec = canon.case_record(case)
    assert canon.unpack_set(rec["tk"]) == canon.token_int_set(canon.tokens(case))
    assert canon.unpack_set(rec["tv"]) == canon.token_int_set(canon.value_tokens(case))


def test_exact_jaccard(canon):
    assert canon.exact_jaccard({1, 2, 3}, {2, 3, 4}) == 2 / 4
    assert canon.exact_jaccard(set(), set()) == 1.0


def test_near_dup_index(canon):
    _real_c27_pkg()
    from c27.gen import make_case, render

    case_a = make_case(40, surface="attribute")
    case_a["family_id"] = "fam-open-1"
    case_a["source_type"] = "open"
    case_a["sha256"] = hashlib.sha256(render(case_a).encode()).hexdigest()
    case_b = make_case(41, surface="attribute")
    case_b["family_id"] = case_a["family_id"]
    case_b["source_type"] = "open"
    case_b["sha256"] = hashlib.sha256(render(case_b).encode()).hexdigest()
    rec_a = canon.case_record(case_a)
    rec_b = canon.case_record(case_b)
    idx = canon.NearDupIndex()
    idx.add(rec_a)
    assert not idx.query(rec_b)


def test_renamed_columns_detected_via_tv(canon):
    _real_c27_pkg()
    from c27.gen import make_case, render

    c1 = make_case(101, surface="attribute")
    c1["family_id"] = "fam-tv"
    c1["source_type"] = "open"
    c1["sha256"] = hashlib.sha256(render(c1).encode()).hexdigest()
    c2 = copy.deepcopy(c1)
    old_cols = c1["columns"]
    new_cols = [f"renamed_{i}_{c}" for i, c in enumerate(old_cols)]
    c2["columns"] = new_cols
    for row, row2 in zip(c1["table"], c2["table"]):
        row2.clear()
        for oc, nc in zip(old_cols, new_cols):
            row2[nc] = row[oc]
    c2["sha256"] = hashlib.sha256(render(c2).encode()).hexdigest()
    rec1 = canon.case_record(c1)
    rec2 = canon.case_record(c2)
    assert rec1["ch"] != rec2["ch"]
    idx = canon.NearDupIndex()
    idx.add(rec1)
    assert idx.query(rec2)


def test_measure_lsh_recall(canon):
    stats = canon.measure_lsh_recall(n_pairs=2000)
    assert stats["n_pairs"] == 2000
    assert stats["recall"] == 1.0


def test_canon_full_tx_key_alias(canon):
    items = ["alpha", "beta", "gamma"]
    assert canon.canon_full_tx_key(items) == canon.tx_universe_key(items)


def test_jaccard_identical(canon):
    case = _sample_attr_case()
    mh = canon.minhash(canon.tokens(case))
    assert canon.jaccard_est(mh, mh) == 1.0


def test_dsld_h16(canon):
    h = canon.dsld_h16("dsld:12345")
    assert len(h) == 16


def test_norm_none_and_empty(canon):
    assert canon.norm(None) is None
    assert canon.norm("   ") is None


def test_bad_sha256_raises(canon):
    case = _sample_attr_case()
    case["sha256"] = "UPPER" + case["sha256"][5:]
    with pytest.raises(ValueError):
        canon.case_record(case)
