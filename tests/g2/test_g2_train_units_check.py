"""Synthetic tests for g2_train_units_check."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    path = ROOT / "src" / "g2" / "g2_train_units_check.py"
    spec = importlib.util.spec_from_file_location("g2_train_units_check", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["g2_train_units_check"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def chk():
    return _load()


def _hk(s: str) -> bytes:
    return hashlib.sha256(s.encode()).digest()[:16]


class FakeDet5:
    @staticmethod
    def union_txkeys(cap, full):
        s = sorted(set(cap) | set(full))
        if len(s) < 3:
            return set()
        return {_hk("tx:" + "|".join(s))}

    @staticmethod
    def gtins(x):
        return set()

    @staticmethod
    def gkey(g):
        return _hk("gtin:" + g)

    @staticmethod
    def union_rowkeys(rows):
        return set(), 0

    @staticmethod
    def union_tablekeys(rows):
        return set()

    @staticmethod
    def products(need, _c):
        out = {}
        for r in need:
            out[r] = (FakeDet5.union_txkeys(["a", "b", "c"], []), set())
        return out



def _ctx(members, **kw):
    fam_of = {r: f for f, rs in members.items() for r in rs}
    c = dict(fam_of=fam_of, members=members, trainside=set(members), hold_fams=set(), drop_products=set(),
             drop_open=set(), purged_h16=set(), hold_keys=set(), hold_tabs=set(), det5_mod=FakeDet5)
    c.update(kw)
    return c


def _passed(chk, counts):
    return all(counts[k] == 0 for k in chk.MUST_ZERO)


def _bu(uid, parent, rids, src="dsld"):
    return {"family_id": uid, "parent_family_id": parent, "source_type": src, "unit_kind": "giant_brand",
            "record_ids": list(rids), "products": [{"tx": ["x", r, "y"]} for r in rids]}


def test_clean_brand_units_pass(chk):
    units = [_bu("G#b1#dsld", "G", ["dsld:1", "dsld:2"]), _bu("G#b1#fdc", "G", ["fdc:3"], "fdc")]
    members = {"G": ["dsld:1", "dsld:2", "fdc:3"]}
    prodk = FakeDet5.products({"dsld:1", "dsld:2", "fdc:3"}, None)
    counts, add = chk.check_units_train(units, prodk=prodk, **_ctx(members))
    assert _passed(chk, counts) and add == []


def test_must_be_zero_stop_on_duplicate_record(chk):
    units = [_bu("G#b1#dsld", "G", ["dsld:1", "dsld:2"]), _bu("F2", "F2", ["dsld:2"])]
    members = {"G": ["dsld:1", "dsld:2"], "F2": ["dsld:2"]}
    prodk = FakeDet5.products({"dsld:1", "dsld:2"}, None)
    counts, _ = chk.check_units_train(units, prodk=prodk, **_ctx(members))
    assert counts["rec_in_two_units"] == 1
    assert not _passed(chk, counts)


def test_unkeyed_product_stops(chk):
    units = [_bu("G#b1#dsld", "G", ["dsld:1", "dsld:2"])]
    counts, _ = chk.check_units_train(units, prodk=FakeDet5.products({"dsld:1"}, None), **_ctx({"G": ["dsld:1", "dsld:2"]}))
    assert counts["prod_unkeyed"] == 1 and not _passed(chk, counts)


def test_hold_side_drop_and_purged_stop(chk):
    members = {"G": ["dsld:1", "dsld:5", "dsld:7"], "H": ["dsld:9"]}
    units = [_bu("G#b1#dsld", "G", ["dsld:1", "dsld:5", "dsld:7", "dsld:9"])]
    prodk = FakeDet5.products({"dsld:1", "dsld:5", "dsld:7", "dsld:9"}, None)
    ctx = _ctx(members, trainside={"G"}, hold_fams={"H"}, drop_products={"dsld:5"}, purged_h16={chk.dsld_h16("dsld:7")})
    counts, _ = chk.check_units_train(units, prodk=prodk, **ctx)
    assert counts["rec_hold_side"] == 1 and counts["rec_not_trainside"] == 1
    assert counts["rec_in_drop_products"] == 1 and counts["rec_purged"] == 1
    assert counts["rec_not_parent_member"] == 1


def test_plant_controls_all_fire(chk):
    hold_tx = ["h1", "h2", "h3"]
    hk = FakeDet5.union_txkeys(hold_tx, hold_tx)
    row_key = _hk("row:hold")

    class D(FakeDet5):
        @staticmethod
        def union_rowkeys(rows):
            return ({row_key} if ["HOLD"] in rows else set()), 0

    members = {"G": ["dsld:1", "dsld:2", "dsld:3", "dsld:4", "dsld:66"], "O": ["openml:1"], "H": ["dsld:50"]}
    units = [_bu("G#b%d#dsld" % i, "G", ["dsld:%d" % i]) for i in range(1, 5)]
    units.append({"family_id": "O", "parent_family_id": "O", "source_type": "open", "record_ids": ["openml:1"],
                  "tables": [{"cols": ["a"], "rows": [["1"]]}]})
    prodk = FakeDet5.products({"dsld:%d" % i for i in range(1, 5)}, None)
    ctx = _ctx(members, trainside={"G", "O"}, hold_fams={"H"}, hold_keys=hk | {row_key},
               purged_h16={chk.dsld_h16("dsld:66")}, det5_mod=D)
    clean, add = chk.check_units_train(units, prodk=prodk, **ctx)
    assert _passed(chk, clean) and add == []
    ctx["hold_tx"] = hold_tx
    extra = lambda s: {r: (hk, set()) if r == "dsld:50" else (set(), set()) for r in s}
    fired = chk.plant_controls(units, ctx, prodk, extra, "dsld:50", ["HOLD"], "dsld:66")
    assert fired == {"control_a_fired": True, "control_b_fired": True, "control_c_fired": True, "control_d_fired": True}
    assert len(units[0]["record_ids"]) == 1  # original untouched


def test_open_hold_hits_addendum_not_stop(chk):
    row_key = _hk("row:hold")

    class RowDet5(FakeDet5):
        @staticmethod
        def union_rowkeys(rows):
            return {row_key}, 0

    units = [{"family_id": "open1", "parent_family_id": "open1", "source_type": "open",
              "tables": [{"cols": ["a", "b", "c"], "rows": [["1", "2", "3"]]}], "record_ids": ["open:r1"]}]
    counts, addendum = chk.check_units_train(units, prodk={}, **_ctx({"open1": ["open:r1"]}, hold_keys={row_key}, det5_mod=RowDet5))
    assert counts["prod_raw_tx_in_hold"] == 0
    assert len(addendum) == 1
    assert _passed(chk, counts)
