"""D011-41 consumer tests: skip accounting (declared h16 / undeclared STOP) and producer open record ids."""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _h16(s):
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def _tr():
    return _load("train_render", "src/h1render/train_render.py")


FAMS = [
    {"family_id": "G", "source_type": "dsld", "forced": "TRAIN"},
    {"family_id": "small", "source_type": "fdc", "forced": "TRAIN"},
    {"family_id": "inf", "source_type": "open", "forced": "TRAIN", "forced_reason": "infeasible"},
    {"family_id": "touched", "source_type": "dsld", "forced": "TRAIN"},
    {"family_id": "big_nounit", "source_type": "open", "forced": "TRAIN"},
]
TRAIN = {f["family_id"] for f in FAMS}
BRAND = [{"family_id": "G#bx#dsld", "parent_family_id": "G"}]
MC = {"small": 3, "inf": 9, "touched": 25, "big_nounit": 40}


def _acct(tr, det, **kw):
    return tr._account_train_family_skips(fams=FAMS, train_ids=TRAIN, pilot_ids=set(), units_by_fid={},
                                          units_train_units=BRAND, drop_open=set(), units_train_det=det, giant_id="G",
                                          stop_on_undeclared=True, member_counts=MC, **kw)


def test_undeclared_skip_stops():
    tr = _tr()
    c, stop = _acct(tr, {"declared_family_h16": {"touched_lt5_after_purge": [_h16("touched")]}})
    assert stop and c["train_family_undeclared_skip"] == 1  # big_nounit
    assert c["giant_parent"] == 1 and c["lt5_records"] == 1 and c["fe1_infeasible"] == 1
    assert c["touched_lt5_after_purge"] == 1


def test_all_declared_passes():
    tr = _tr()
    det = {"declared_family_h16": {"touched_lt5_after_purge": [_h16("touched")],
                                   "forced_fe1_infeasible": [_h16("big_nounit")]}}
    c, stop = _acct(tr, det)
    assert not stop and c.get("train_family_undeclared_skip", 0) == 0


def test_open_builder_missing_is_not_an_allowed_skip():
    tr = _tr()
    det = {"declared_family_h16": {"touched_lt5_after_purge": [_h16("touched")],
                                   "open_builder_missing": [_h16("big_nounit")]}}
    c, stop = _acct(tr, det)
    assert stop


def test_producer_open_units_contribute_no_product_rids():
    p = _load("g2g3_train_hashes_t", "src/g2/g2g3_train_hashes.py")
    u = {"family_id": "O", "source_type": "open", "record_ids": ["openml:1"]}
    assert p._kept_rids_for_unit("O", u, {}, set()) == []
    b = {"family_id": "G#b#dsld", "source_type": "dsld", "record_ids": ["dsld:1", "dsld:2"],
         "products": [{"tx": ["a"]}, {"tx": ["b"]}]}
    assert p._kept_rids_for_unit("G#b#dsld", b, {}, {"dsld:2"}) == ["dsld:1"]
