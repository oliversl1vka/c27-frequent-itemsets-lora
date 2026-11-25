"""D011-41 synthetic tests for brand_map and build_train_units."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
SAMPLER = ROOT / "src" / "sampler"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _stub_build_bundle():
    bb = types.ModuleType("build_bundle")
    bb.feasible = lambda u: len(u.get("products") or u.get("tables") or []) >= 5
    sys.modules["build_bundle"] = bb
    return bb


@pytest.fixture
def brand_map():
    return _load("brand_map_t", SAMPLER / "brand_map.py")


@pytest.fixture
def build_train_units():
    os.environ["C27_SKIP_PARSE_PIN"] = "1"
    _stub_build_bundle()
    if str(SAMPLER) not in sys.path:
        sys.path.insert(0, str(SAMPLER))
    return _load("build_train_units_t", SAMPLER / "build_train_units.py")


def _rec(rid, brand=None, sub=None):
    return SimpleNamespace(record_id=rid, brand=list(brand or []), sub=list(sub or []))


def test_bhash_deterministic(brand_map):
    h1 = brand_map.bhash("Acme")
    h2 = brand_map.bhash("Acme")
    assert h1 == h2
    assert len(h1) == 16
    assert brand_map.bhash("Other") != h1


def test_compute_counts_collisions_and_chaining(brand_map):
    giant = [_rec("fdc:1", ["A"]), _rec("fdc:2", ["B"]), _rec("dsld:3", [])]
    hold = [_rec("fdc:9", ["A", "subA"])]
    c = brand_map.compute_counts(giant, hold)
    assert c["n_brands"] == 2
    assert c["no_brand"] == 1
    assert c["giant_primary_in_hold_keys"] == 1
    assert c["brand_h16_collisions"] == 0


def test_unit_hmac_order_differs_from_id_order(build_train_units):
    uid = "G#babc#dsld"
    rids = ["dsld:10", "dsld:2", "dsld:99"]
    ordered = build_train_units.unit_record_order(uid, rids)
    assert ordered != sorted(rids)
    assert build_train_units.unit_record_order(uid, rids) == ordered


def test_build_units_partition_and_purge(build_train_units, brand_map):
    giant = "G1"
    touched = {build_train_units.dsld_record_h16("dsld:999")}
    primary = {
        "fdc:1": brand_map.bhash("B1"),
        "fdc:2": brand_map.bhash("B1"),
        "fdc:3": brand_map.bhash("B1"),
        "fdc:4": brand_map.bhash("B1"),
        "fdc:5": brand_map.bhash("B1"),
        "dsld:999": brand_map.bhash("Bx"),
    }
    prod = {}
    for i in range(1, 6):
        prod[f"fdc:{i}"] = {
            "cat": "C",
            "tx": [f"i{i}", f"j{i}", f"k{i}"],
            "attr": {"a": str(i), "b": str(i + 1), "c": str(i + 2)},
        }
    fams = [{"family_id": giant, "source_type": "dsld", "forced": "TRAIN"}]
    units, audit = build_train_units.build_units_from_inputs(
        fams=fams,
        tpa={"TRAIN": [], "PILOT": []},
        giant_id=giant,
        primary_by_rid=primary,
        members={giant: list(primary.keys())},
        products=prod,
        touched_h16=touched,
        drop_products=set(),
        excluded_families=set(),
        drop_open_families=set(),
    )
    assert audit["purged_emitted"] == 0
    assert len(units) == 1
    assert len(units[0]["record_ids"]) == 5
    all_r = [r for u in units for r in u["record_ids"]]
    assert len(all_r) == len(set(all_r))
    assert audit["giant_partition_ok"] and audit["declared"]["records"]["purged"] == 1
    assert audit["giant_records_before"] == {"fdc": 5, "dsld": 1}


def test_build_units_missing_product_fails_closed(build_train_units, brand_map):
    giant = "G1"
    primary = {f"fdc:{i}": brand_map.bhash("B1") for i in range(1, 7)}
    primary["fdc:7"] = None
    prod = {f"fdc:{i}": {"cat": "C", "tx": [f"i{i}", "j", "k"], "attr": {}} for i in range(1, 6)}
    units, audit = build_train_units.build_units_from_inputs(
        fams=[{"family_id": giant, "source_type": "dsld", "forced": "TRAIN"}], tpa={"TRAIN": [], "PILOT": []},
        giant_id=giant, primary_by_rid=primary, members={giant: sorted(primary) + ["fdc:8"]}, products=prod,
        touched_h16=set(), drop_products={"fdc:8"}, excluded_families=set(), drop_open_families=set())
    assert units == [] and audit["missing_products"] == 1 and not audit["giant_partition_ok"]
    assert audit["declared"]["records"]["drop_products"] == 1 and audit["declared"]["records"]["no_brand"] == 1


def test_build_bundle_product_refactor_byte_identical(monkeypatch):
    before = dict(sys.modules)
    try:
        _refactor_impl(monkeypatch)
    finally:  # hub stubs replace c27/build_bundle modules; restore so later tests import the real package
        for k in set(sys.modules) - set(before):
            del sys.modules[k]
        sys.modules.update(before)


def _refactor_impl(monkeypatch):
    os.environ["C27_SKIP_PARSE_PIN"] = "1"
    sys.path.insert(0, str(ROOT / "tests" / "h1render"))
    from test_units_rebuild_det import _install_hub_stubs

    _install_hub_stubs()
    parse = _load("c27_parse_bb", ROOT / "src" / "c27" / "parse.py")
    sys.modules["c27.parse"] = parse
    bb_path = SAMPLER / "build_bundle.py"
    # Inline expected from pre-refactor construction for one DSLD/FDC fixture.
    d = {
        "productType": {"langualCodeDescription": "TypeA"},
        "physicalState": {"langualCodeDescription": "Liquid"},
        "targetGroups": ["Adults"],
        "claims": [{"langualCodeDescription": "None"}],
        "userGroups": [],
    }
    it = {
        "fdcId": 42,
        "ingredients": "water, salt, pepper",
        "brandedFoodCategory": "Snacks",
        "servingSizeUnit": "g",
        "marketCountry": "US",
        "dataSource": "LI",
        "householdServingFullText": "1 cup",
    }
    cap_d, _, _ = parse.parse_dsld_label(d)
    cap_f, _, _ = parse.parse_fdc_ingredients(it.get("ingredients"))
    import unicodedata

    def nfc(s):
        return unicodedata.normalize("NFC", s).strip()

    g = lambda x, k="langualCodeDescription": (nfc(x.get(k)) if isinstance(x, dict) and x.get(k) else None)
    first = lambda L, k=None: (g(L[0], k) if (L and k) else (nfc(L[0]) if L and isinstance(L[0], str) else None))
    expected_dsld = {
        "cat": g(d.get("productType") or {}),
        "tx": cap_d,
        "attr": {
            "product_form": g(d.get("physicalState") or {}),
            "product_type": g(d.get("productType") or {}),
            "target_group": first(d.get("targetGroups") or []),
            "claim": first(d.get("claims") or [], "langualCodeDescription"),
            "user_group": first(d.get("userGroups") or [], "langualCodeDescription"),
        },
    }
    s = lambda x: (nfc(str(x)) if x not in (None, "") else None)
    expected_fdc = {
        "cat": s(it.get("brandedFoodCategory")),
        "tx": cap_f,
        "attr": {
            "category": s(it.get("brandedFoodCategory")),
            "serving_unit": s(it.get("servingSizeUnit")),
            "market_country": s(it.get("marketCountry")),
            "data_source": s(it.get("dataSource")),
            "household_unit": s((it.get("householdServingFullText") or "").split(" ")[-1] or None),
        },
    }
    bb = _load("build_bundle_ref", bb_path)
    assert json.dumps(bb.build_dsld_product(d), sort_keys=True) == json.dumps(expected_dsld, sort_keys=True)
    assert json.dumps(bb.build_fdc_product(it), sort_keys=True) == json.dumps(expected_fdc, sort_keys=True)
