"""Unpreppable HOLD tables: raw row keys and trainside row drop (g2_det5)."""
import hashlib
import os
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")


def _stub_hub_imports(prep_fn):
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: ((), None)
    bb.prep_table = prep_fn
    bb.open_paths = lambda: {}
    sys.modules["build_bundle"] = bb
    parse = types.ModuleType("c27.parse")
    parse.parse_fdc_ingredients = lambda text: ([], [], None)
    parse.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse
    sig = types.ModuleType("sig")
    sig.sig = lambda h, rows: {"canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]}
    sys.modules["sig"] = sig


@pytest.fixture()
def det5(tmp_path):
    for name in list(sys.modules):
        if name.startswith("g2_det") or name.startswith("c27"):
            del sys.modules[name]

    def _no_prep(h, r, c):
        return None

    _stub_hub_imports(_no_prep)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as m

    return m, tmp_path


def test_unprepped_hold_raw_rowkeys_and_train_row_drop(det5):
    D5, tmp_path = det5
    hold_rows = [
        ["Alpha", "1", "x"],
        ["Beta", "2", "y"],
        ["Gamma", "3", "z"],
        ["Delta", "4", "w"],
    ]
    train_perm = [["x", "1", "ALPHA"], ["y", "2", "BETA"], ["z", "3", "GAMMA"], ["w", "4", "DELTA"]]
    p = tmp_path / "t.dat"
    p.write_bytes(b"x")
    hr = (["hdr"], hold_rows)

    def _read(path):
        return hr

    import build_bundle as BB

    BB.read_w2 = _read
    BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
    D5._P = {"hold_rid": [(p, "w2")]}
    D5._BP = {}

    _rid, payload, st, *_ = D5.read_open("hold_rid", need_prim=False)
    assert st == "ok"
    assert payload["nprep"] == 0
    assert payload["prep_fail_reason"] == "prep_empty"
    assert len(payload["rows"]) >= 1

    kh = payload["rows"]
    th = payload["tabs"]
    kt = D5.union_rowkeys(train_perm)[0]
    assert D5.trainside_open_drop_reasons(set(), th, kt, kh, set(), set()) == {"row"}

    id12 = hashlib.sha256(b"hold_rid").hexdigest()[:12]
    entry = {
        "id12": id12,
        "split": "H",
        "reason": "prep_empty",
        "raw_rows": payload["n"],
        "raw_rowkeys": len(payload["rows"]),
    }
    assert re.fullmatch(r"[0-9a-f]{12}", entry["id12"])
    assert "hold_rid" not in str(entry)


def test_trainside_drop_counter_names():
    src = open(os.path.join(G2, "g2_det5.py")).read()
    assert 'for why in ("unread", "row", "table", "col", "rowcount")' in src
    assert 'C[f"trainside_open_families_dropped_{why}"]' in src
