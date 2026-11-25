"""Tests for g2g3_train_hashes (synthetic units; monkeypatched g2_check)."""
from __future__ import annotations

import gzip
import hashlib
import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRODUCER_PATH = ROOT / "src" / "g2" / "g2g3_train_hashes.py"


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


def _load_producer():
    _real_c27_pkg()
    g2 = ROOT / "src" / "g2"
    if str(g2) not in sys.path:
        sys.path.insert(0, str(g2))
    spec = importlib.util.spec_from_file_location("g2g3_train_hashes", PRODUCER_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["g2g3_train_hashes"] = mod
    spec.loader.exec_module(mod)
    return mod


def _open_unit(seed: int, fid: str):
    _real_c27_pkg()
    from c27.gen import make_case

    c = make_case(seed, surface="attribute")
    cols = c["columns"]
    table = c["table"]
    return {
        "family_id": fid,
        "source_type": "open",
        "tables": [{"cols": cols, "rows": [[row[col] for col in cols] for row in table]}],
    }


def _product_unit(st: str, seed: int, n: int, fid: str):
    _real_c27_pkg()
    from c27.gen import make_case

    c = make_case(seed, surface="transaction")
    prods = []
    for i, row in enumerate(c["rows"][:n]):
        prods.append(
            {
                "cat": "C1",
                "tx": list(row),
                "attr": {"col_a": f"v{i % 3}", "col_b": f"w{i % 4}", "col_c": f"x{i % 5}"},
            }
        )
    while len(prods) < n:
        i = len(prods)
        prods.append(
            {
                "cat": "C1",
                "tx": [f"extra{i}", f"item{i}b", f"item{i}c"],
                "attr": {"col_a": f"v{i % 3}"},
            }
        )
    return {"family_id": fid, "source_type": st, "products": prods}


def _write_units(path: Path, units: list) -> str:
    lines = [json.dumps(u, ensure_ascii=False, separators=(",", ":")) for u in units]
    path.write_text("\n".join(lines) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stub_env(tmp_path, monkeypatch, prod, units, *, families, train_pilot, g2_filt=None, product_map=None):
    units_path = tmp_path / "units.jsonl"
    units_sha = _write_units(units_path, units)
    sf = tmp_path / "split.json"
    sf.write_text(json.dumps({"families": families}, sort_keys=True))
    tp = tmp_path / "tp.json"
    tp.write_text(json.dumps(train_pilot, sort_keys=True))
    g2 = tmp_path / "g2"
    g2.mkdir()
    filt = {"nonce": "n1", "key_version": "g2v5", "drop_products": [], "drop_open_families": []}
    if g2_filt:
        filt.update(g2_filt)
    (g2 / "trainside_filter.json").write_text(json.dumps(filt))
    record = {"kind": "G2V5_DET_VERIFY_OK_PROVISIONAL", "nonce": "n1", "input_sha256": {"units.jsonl": units_sha}}
    (g2 / "G2V5_DET_VERIFY_OK_PROVISIONAL").write_text("n1\n" + json.dumps(record, sort_keys=True) + "\n")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    rec_path = bundle / "UNITS_REBUILT_DET.json"
    rec_path.write_text(json.dumps({"kind": "UNITS_REBUILT_DET", "units_sha256": units_sha}, sort_keys=True))
    monkeypatch.setenv("C27_UNITS_REBUILT", str(rec_path))
    fsha = hashlib.sha256((g2 / "trainside_filter.json").read_bytes()).hexdigest()

    def _g2_check(_g2):
        return filt, fsha, record

    monkeypatch.setattr(prod, "g2_check", _g2_check)
    if product_map is not None:
        monkeypatch.setattr(prod, "product_record_ids", lambda _fids: product_map)
    out = tmp_path / "train.jsonl.gz"
    return str(units_path), str(sf), str(tp), str(g2), str(out), units_sha


@pytest.fixture(autouse=True)
def _stub_product_io(prod, monkeypatch):
    def gtins(_x):
        return []

    def gkey(g):
        return hashlib.sha256(g.encode()).digest()[:16]

    def union_txkeys(_cap, _full):
        return set()

    monkeypatch.setattr(prod, "_det5_fns", lambda: (gkey, gtins, union_txkeys))
    monkeypatch.setattr(
        prod,
        "raw_products",
        lambda need: {r: {"cap": [], "full": [], "gtin_raw": None} for r in need},
    )


@pytest.fixture(scope="module")
def prod():
    return _load_producer()


def _read_bundle_lines(path: str) -> list[dict]:
    out = []
    with gzip.open(path, "rt", encoding="utf-8") as gz:
        for line in gz:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def test_bundle_format_v2(prod, tmp_path, monkeypatch):
    units = [_open_unit(1, "open-a"), _product_unit("dsld", 2, 8, "dsld-a")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "open-a"}, {"family_id": "dsld-a", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["dsld-a"], "PILOT": []},
        product_map={"dsld-a": [f"dsld:{i}" for i in range(8)]},
    )
    units_p, sf, tp, g2, out, _ = paths
    prod.run(units_p, sf, tp, g2, out, "a" * 40, workers=1)
    lines = _read_bundle_lines(out)
    assert lines[0]["bundle_format"] == 2
    types = [ln["t"] for ln in lines]
    assert "dsld_train" not in types
    assert types.count("train_ids") >= 1
    assert types[-1] == "footer"
    footer = lines[-1]
    assert "hold_check" in footer
    assert "train_dropped_vs_hold" in footer
    assert "dropped_rs_sha256" in footer
    assert (tmp_path / "train.dropped.json").is_file()


def test_hold_drop_counts(prod, tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    _real_c27_pkg()
    from c27.gen import make_case, render

    c = make_case(50, surface="attribute")
    c["family_id"] = "hold-f"
    c["source_type"] = "open"
    c["sha256"] = hashlib.sha256(render(c).encode()).hexdigest()
    hold_rec = canon.case_record(c)
    train_c = copy.deepcopy(c)
    train_c["family_id"] = "train-f"
    train_c["sha256"] = hashlib.sha256(render(train_c).encode()).hexdigest()
    train_rec = canon.case_record(train_c)
    kept, dropped, reasons, _ = prod.apply_hold_filter(
        [{"rec": train_rec, "utx": set()}],
        [{"rec": hold_rec, "utx": set()}],
        set(),
        set(),
    )
    assert len(kept) == 0
    assert len(dropped) == 1
    assert reasons.get("ch") == 1


def test_product_overlap_stop(prod, tmp_path, monkeypatch):
    shared = "gtin-overlap"

    def gtins(_x):
        return [shared]

    def gkey(g):
        return hashlib.sha256(g.encode()).digest()[:16]

    monkeypatch.setattr(prod, "_det5_fns", lambda: (gkey, gtins, lambda _c, _f: set()))
    monkeypatch.setattr(
        prod,
        "raw_products",
        lambda need: {r: {"cap": [], "full": [], "gtin_raw": "x"} for r in need},
    )
    units = [
        _product_unit("dsld", 11, 8, "train-g"),
        _product_unit("dsld", 12, 8, "hold-g"),
    ]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "train-g", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["train-g"], "PILOT": []},
        product_map={
            "train-g": [f"dsld:{i}" for i in range(8)],
            "hold-g": [f"dsld:{i + 50}" for i in range(8)],
        },
    )
    units_p, sf, tp, g2, out, _ = paths
    with pytest.raises(SystemExit) as exc:
        prod.run(units_p, sf, tp, g2, out, "f" * 40)
    assert exc.value.code == 3
    stop = json.loads((tmp_path / "STOP.json").read_text())
    assert stop["counts"]["hold_check"]["g"] > 0


def test_produces_cases(prod, tmp_path, monkeypatch, capsys):
    units = [
        _open_unit(1, "open-a"),
        _product_unit("dsld", 2, 8, "dsld-a"),
        _product_unit("fdc", 3, 8, "fdc-a"),
        _product_unit("dsld", 4, 8, "hold-dsld"),
    ]
    fids = [u["family_id"] for u in units]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": f, "forced": "TRAIN"} for f in fids[:3]],
        train_pilot={"TRAIN": fids[:3], "PILOT": []},
        product_map={
            "dsld-a": [f"dsld:{i}" for i in range(8)],
            "fdc-a": [f"fdc:{i}" for i in range(8)],
            "hold-dsld": [f"dsld:{i + 100}" for i in range(8)],
        },
    )
    units_p, sf, tp, g2, out, _ = paths
    counts = prod.run(units_p, sf, tp, g2, out, "a" * 40, workers=1)
    assert counts["n_case"] > 0
    blob = open(out, "rb").read()
    assert b"col_a=" not in blob and b"ingredient" not in blob.lower()


def test_workers_deterministic(prod, tmp_path, monkeypatch):
    units = [_open_unit(5, "open-w"), _product_unit("dsld", 6, 8, "dsld-w")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "open-w"}, {"family_id": "dsld-w", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["dsld-w"], "PILOT": []},
        product_map={"dsld-w": [f"dsld:{i}" for i in range(8)]},
    )
    units_p, sf, tp, g2, out1, _ = paths
    out2 = str(tmp_path / "train2.jsonl.gz")
    prod.run(units_p, sf, tp, g2, out1, "b" * 40, workers=1)
    prod.run(units_p, sf, tp, g2, out2, "b" * 40, workers=2)
    assert hashlib.sha256(open(out1, "rb").read()).hexdigest() == hashlib.sha256(open(out2, "rb").read()).hexdigest()


def test_pilot_excluded(prod, tmp_path, monkeypatch):
    units = [_open_unit(7, "pilot-fam")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "pilot-fam", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["pilot-fam"], "PILOT": ["pilot-fam"]},
    )
    units_p, sf, tp, g2, out, _ = paths
    counts = prod.run(units_p, sf, tp, g2, out, "c" * 40)
    assert counts["n_case"] == 0


def test_forced_non_train_refuse(prod, tmp_path, monkeypatch):
    units = [_open_unit(8, "bad-f")]
    units_p, sf, tp, g2, out, _ = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "bad-f", "forced": "HOLD"}],
        train_pilot={"TRAIN": ["bad-f"], "PILOT": []},
    )
    with pytest.raises(SystemExit) as exc:
        prod.run(units_p, sf, tp, g2, out, "d" * 40)
    assert exc.value.code == 2


def test_rid_mismatch_stop(prod, tmp_path, monkeypatch):
    units = [_product_unit("dsld", 9, 8, "dsld-m")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "dsld-m", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["dsld-m"], "PILOT": []},
        product_map={"dsld-m": [f"dsld:{i}" for i in range(3)]},
    )
    units_p, sf, tp, g2, out, _ = paths
    with pytest.raises(SystemExit) as exc:
        prod.run(units_p, sf, tp, g2, out, "e" * 40)
    assert exc.value.code == 3
    assert (tmp_path / "STOP.json").is_file()


def test_c26_value_hits_drop_train_and_count_hold(prod, tmp_path, monkeypatch):
    """D011-39 #10: a C26 table whose value hashes cover a TRAIN case drops that case; HOLD hits are counted."""
    units = [_open_unit(5, "open-c"), _open_unit(6, "open-h")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "open-c", "forced": "TRAIN"}, {"family_id": "open-h"}],
        train_pilot={"TRAIN": ["open-c"], "PILOT": []},
        product_map={},
    )
    units_p, sf, tp, g2, out, _ = paths
    base = prod.run(units_p, sf, tp, g2, out, "a" * 40, workers=1, c26_tables=[["0" * 16]])
    assert base["c26_value_train_dropped"] == 0 and base["c26_value_hold_hits"] == 0
    # Build a C26 "table" = the union of value hashes of every TRAIN+HOLD unit cell (hashes only).
    import g2g3_canon as canon
    allsig = set()
    for u in units:
        for t in u["tables"]:
            tbl = [dict(zip(t["cols"], r)) for r in t["rows"]]
            allsig |= canon.c26_value_sig({"surface": "attribute", "columns": t["cols"], "table": tbl})
    assert len(allsig) >= 8
    out2 = str(tmp_path / "c26.jsonl.gz")
    hit = prod.run(units_p, sf, tp, g2, out2, "a" * 40, workers=1, c26_tables=[sorted(allsig)])
    assert hit["c26_value_train_dropped"] > 0
    assert hit["c26_value_hold_hits"] > 0
    assert hit["n_case"] < base["n_case"]


def test_sh_relabelled_copy_dropped(prod):
    """D011-39 N7: a TRAIN case sharing only the structural hash with a HOLD case is dropped."""
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    _real_c27_pkg()
    from c27.gen import make_case, render

    c = make_case(51, surface="attribute")
    c["family_id"] = "hold-s"
    c["source_type"] = "open"
    c["sha256"] = hashlib.sha256(render(c).encode()).hexdigest()
    hold_rec = canon.case_record(c)
    train_rec = dict(canon.case_record(make_case(977, surface="attribute") | {"family_id": "train-s", "source_type": "open", "sha256": "0" * 64}))
    train_rec["sh"] = hold_rec["sh"]
    kept, dropped, reasons, _ = prod.apply_hold_filter(
        [{"rec": train_rec, "utx": set()}], [{"rec": hold_rec, "utx": set()}], set(), set()
    )
    assert not kept and len(dropped) == 1
    assert reasons == {"sh": 1}


def test_raw_products_missing_stop(prod, tmp_path, monkeypatch):
    """D011-39 N3: a TRAIN product without a raw label stops the producer (no silent key loss)."""
    monkeypatch.setattr(prod, "_det5_fns", lambda: (lambda g: b"k" * 16, lambda _x: [], lambda _c, _f: set()))
    monkeypatch.setattr(prod, "raw_products", lambda need: {})
    units = [_product_unit("dsld", 13, 8, "train-r")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "train-r", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["train-r"], "PILOT": []},
        product_map={"train-r": [f"dsld:{i}" for i in range(8)]},
    )
    units_p, sf, tp, g2, out, _ = paths
    with pytest.raises(SystemExit) as exc:
        prod.run(units_p, sf, tp, g2, out, "d" * 40)
    assert exc.value.code == 3
    stop = json.loads((tmp_path / "STOP.json").read_text())
    assert stop["counts"]["raw_products_missing"] == 8


def test_real_producer_output_passes_guard_and_vault(prod, tmp_path, monkeypatch):
    """D011-39 post-review F3: the real producer footer/line shapes go through the guard and the vault parser."""
    units = [
        _open_unit(1, "open-a"),
        _product_unit("dsld", 2, 8, "dsld-a"),
        _product_unit("fdc", 3, 8, "fdc-a"),
        _product_unit("dsld", 4, 8, "hold-dsld"),
    ]
    fids = [u["family_id"] for u in units]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": f, "forced": "TRAIN"} for f in fids[:3]],
        train_pilot={"TRAIN": fids[:3], "PILOT": []},
        product_map={
            "dsld-a": [f"dsld:{i}" for i in range(8)],
            "fdc-a": [f"fdc:{i}" for i in range(8)],
            "hold-dsld": [f"dsld:{i + 100}" for i in range(8)],
        },
    )
    monkeypatch.setattr(
        prod,
        "raw_products",
        lambda need: {r: {"cap": [f"cap-{r}", "x"], "full": [f"full-{r}", "y"], "gtin_raw": None} for r in need},
    )
    units_p, sf, tp, g2, out, _ = paths
    counts = prod.run(units_p, sf, tp, g2, out, "a" * 40, workers=1, c26_tables=[["0" * 16]])
    assert counts["raw_products_missing"] == 0
    footer = _read_bundle_lines(out)[-1]

    gspec = importlib.util.spec_from_file_location("plan_g2_gate_f3", ROOT / "src" / "h1render" / "plan_g2_gate.py")
    gate = importlib.util.module_from_spec(gspec)
    gspec.loader.exec_module(gate)
    assert gate._check_footer_counts(footer) is None

    vspec = importlib.util.spec_from_file_location(
        "vault_g2g3_test_f3", ROOT / "vault-staging" / "d011_37" / "vault-src" / "g2g3_test.py"
    )
    vault = importlib.util.module_from_spec(vspec)
    vspec.loader.exec_module(vault)
    canon = vault.load_canon(str(ROOT))
    res = vault.stream_train_bundle(out, str(ROOT), canon)
    assert res["n_case"] == footer["n_case"] > 0
    assert res["n_hold_fam"] == footer["n_hold_fam"] > 0
    assert res["train_rk"] and res["train_ids"]["utx"]


def test_d011_42_option_a_rk_drops_attribute_rows(prod):
    """D011-42 (Oliver, option a): an attribute TRAIN case sharing a >=3-item row key with HOLD is dropped as rk."""
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    _real_c27_pkg()
    from c27.gen import make_case, render

    c = make_case(51, surface="attribute")
    c["family_id"] = "hold-f"
    c["source_type"] = "fdc"
    c["sha256"] = hashlib.sha256(render(c).encode()).hexdigest()
    hold_rec = canon.case_record(c)
    assert hold_rec["rk"], "fixture needs >=1 row key"
    train_rec = copy.deepcopy(hold_rec)
    for k in ("ch", "vch", "rs", "fk"):
        train_rec[k] = "train-" + str(train_rec[k])
    train_rec["sh"] = None
    train_rec["rk"] = list(hold_rec["rk"])[:1]
    kept, dropped, reasons, _ = prod.apply_hold_filter(
        [{"rec": train_rec, "utx": set()}], [{"rec": hold_rec, "utx": set()}], set(), set())
    assert kept == [] and reasons == {"rk": 1}


def test_d011_42_policy_manifest_pins_producer():
    m = json.loads((ROOT / "manifests" / "attribute_rk_policy_d011_42.json").read_text())
    assert m["option"] == "a"
    got = hashlib.sha256((ROOT / m["producer"]).read_bytes()).hexdigest()
    assert got == m["producer_sha256"]
    pins = json.loads((ROOT / m["vault_pin_file"]).read_text())
    assert pins["code_sha256"][m["producer"]] == got
