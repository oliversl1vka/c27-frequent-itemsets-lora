"""D011-48: TRAIN purge + HOLD draw-universe parity vs vault run_checks (synthetic only)."""
from __future__ import annotations

import copy
import gzip
import hashlib
import importlib.util
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VAULT_SRC = ROOT / "vault-staging" / "d011_37" / "vault-src" / "g2g3_test.py"
PRODUCER_PATH = ROOT / "src" / "g2" / "g2g3_train_hashes.py"
REHASH_PATH = ROOT / "src" / "g2" / "g2g3_rehash.py"
TRAIN_RENDER_PATH = ROOT / "src" / "h1render" / "train_render.py"
PLAN_PINS = ROOT / "manifests" / "plan_g2_pins.json"


def _real_c27_pkg():
    m = sys.modules.get("c27")
    if m is not None and not hasattr(m, "__path__"):
        for k in [k for k in sys.modules if k == "c27" or k.startswith("c27.")]:
            del sys.modules[k]
    src = str(ROOT / "src")
    if src in sys.path:
        sys.path.remove(src)
    sys.path.insert(0, src)


def _load_vault():
    spec = importlib.util.spec_from_file_location("vault_g2g3_test_d048", VAULT_SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


def _load_rehash(prod):
    spec = importlib.util.spec_from_file_location("g2g3_rehash", REHASH_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["g2g3_rehash"] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_train_render():
    spec = importlib.util.spec_from_file_location("train_render_d048", TRAIN_RENDER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_purge(path: Path, h16_list: list[str]) -> str:
    assert h16_list
    path.write_text(json.dumps({"kind": "C27_DSLD_PURGE_H16", "dsld_id_h16": sorted(h16_list)}, sort_keys=True) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_units(path: Path, units: list) -> str:
    lines = [json.dumps(u, ensure_ascii=False, separators=(",", ":")) for u in units]
    path.write_text("\n".join(lines) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def _product_unit(st: str, seed: int, n: int, fid: str, *, attr=None, tx=None):
    _real_c27_pkg()
    from c27.gen import make_case

    c = make_case(seed, surface="transaction")
    prods = []
    base_tx = list(tx) if tx is not None else None
    for i, row in enumerate(c["rows"][:n]):
        prods.append(
            {
                "cat": "C1",
                "tx": base_tx if base_tx is not None else list(row),
                "attr": attr if attr is not None else {"col_a": f"v{i % 3}", "col_b": f"w{i % 4}"},
            }
        )
    while len(prods) < n:
        i = len(prods)
        prods.append(
            {
                "cat": "C1",
                "tx": base_tx if base_tx is not None else [f"extra{i}", f"item{i}b", f"item{i}c"],
                "attr": {"col_a": f"v{i % 3}"},
            }
        )
    return {"family_id": fid, "source_type": st, "products": prods}


def _stub_env(tmp_path, monkeypatch, prod, units, *, families, train_pilot, product_map=None, purge_h16=None):
    units_path = tmp_path / "units.jsonl"
    units_sha = _write_units(units_path, units)
    sf = tmp_path / "split.json"
    sf.write_text(json.dumps({"families": families}, sort_keys=True))
    tp = tmp_path / "tp.json"
    tp.write_text(json.dumps(train_pilot, sort_keys=True))
    g2 = tmp_path / "g2"
    g2.mkdir()
    filt = {"nonce": "n1", "key_version": "g2v5", "drop_products": [], "drop_open_families": []}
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
    purge_path = None
    if purge_h16 is not None:
        purge_path = tmp_path / "purge.json"
        _write_purge(purge_path, purge_h16)
    out = tmp_path / "train.jsonl.gz"
    return str(units_path), str(sf), str(tp), str(g2), str(out), units_sha, str(purge_path) if purge_path else None


@pytest.fixture(scope="module")
def prod():
    return _load_producer()


@pytest.fixture(scope="module")
def vault():
    return _load_vault()


@pytest.fixture(autouse=True)
def _stub_io(prod, monkeypatch):
    def gtins(_x):
        return []

    def gkey(g):
        return hashlib.sha256(g.encode()).digest()[:16]

    monkeypatch.setattr(prod, "_det5_fns", lambda: (gkey, gtins, lambda _c, _f: set()))
    monkeypatch.setattr(
        prod,
        "raw_products",
        lambda need: {r: {"cap": [], "full": [], "gtin_raw": None} for r in need},
    )


def test_load_dsld_purge_matches_vault(vault, tmp_path):
    tr = _load_train_render()
    p = tmp_path / "purge.json"
    _write_purge(p, ["a" * 16])
    assert tr.load_dsld_purge(str(p))[0] == vault.load_escrow_purge(str(p))


@pytest.mark.parametrize("fixture", ["good", "bad_kind", "empty", "bad_hex"])
def test_load_dsld_purge_accept_refuse(vault, tmp_path, fixture):
    tr = _load_train_render()
    p = tmp_path / "purge.json"
    if fixture == "good":
        _write_purge(p, ["a" * 16, "b" * 16])
        got, sha = tr.load_dsld_purge(str(p))
        assert vault.load_escrow_purge(str(p)) == got
        assert sha == hashlib.sha256(p.read_bytes()).hexdigest()
        return
    if fixture == "bad_kind":
        p.write_text(json.dumps({"kind": "WRONG", "dsld_id_h16": ["a" * 16]}))
    elif fixture == "empty":
        p.write_text(json.dumps({"kind": "C27_DSLD_PURGE_H16", "dsld_id_h16": []}))
    else:
        p.write_text(json.dumps({"kind": "C27_DSLD_PURGE_H16", "dsld_id_h16": ["nothex"]}))
    with pytest.raises(SystemExit) as exc_tr:
        tr.load_dsld_purge(str(p))
    assert exc_tr.value.code == 2
    with pytest.raises(SystemExit):
        vault.load_escrow_purge(str(p))


def test_dsld_rid_h16_matches_canon(prod):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    tr = _load_train_render()
    for rid in ("dsld:42", "dsld:999999"):
        assert tr.dsld_rid_h16(rid) == canon.dsld_h16(rid)


def test_ch_vch_rs_imply_tok_universe_at_j1(prod):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    _real_c27_pkg()
    from c27.gen import make_case, render

    c = make_case(77, surface="attribute")
    c["family_id"] = "hold"
    c["source_type"] = "open"
    c["sha256"] = hashlib.sha256(render(c).encode()).hexdigest()
    hold_u = {
        "hold-f": {
            "family_id": "hold-f",
            "source_type": "open",
            "tables": [{"cols": c["columns"], "rows": [[row[col] for col in c["columns"]] for row in c["table"]]}],
        }
    }
    u = prod.build_hold_universe(hold_u)
    train_c = copy.deepcopy(c)
    train_c["family_id"] = "train"
    train_c["sha256"] = hashlib.sha256(render(train_c).encode()).hexdigest()
    snap = {k: train_c[k] for k in train_c if k not in ("rendered", "gold")}
    assert prod.universe_drop_reason(snap, u) in ("tok_universe", "rk_universe")


def test_projection_row_rk_universe(prod):
    _real_c27_pkg()
    from c27.gen import make_case, render

    c = make_case(88, surface="attribute")
    cols = c["columns"]
    hold_u = {
        "h1": {
            "family_id": "h1",
            "source_type": "open",
            "tables": [{"cols": cols, "rows": [[row[col] for col in cols] for row in c["table"]]}],
        }
    }
    u = prod.build_hold_universe(hold_u)
    sub_cols = cols[: max(3, len(cols) // 2)]
    sub_table = [{k: row[k] for k in sub_cols} for row in c["table"]]
    proj = {
        "surface": "attribute",
        "columns": sub_cols,
        "table": sub_table,
        "family_id": "train",
        "source_type": "open",
    }
    proj["sha256"] = hashlib.sha256(render(proj).encode()).hexdigest()
    snap = {k: proj[k] for k in proj if k not in ("rendered", "gold")}
    assert prod.universe_drop_reason(snap, u) == "rk_universe"


def test_unrelated_train_not_blanket_dropped(prod):
    u = prod.build_hold_universe({"h": _open_unit(99, "h")})
    unrelated = _open_unit(100, "train")
    _real_c27_pkg()
    from c27.gen import make_case, render

    c = make_case(100, surface="attribute")
    c["family_id"] = "train"
    c["source_type"] = "open"
    c["sha256"] = hashlib.sha256(render(c).encode()).hexdigest()
    snap = {k: c[k] for k in c if k not in ("rendered", "gold")}
    assert prod.universe_drop_reason(snap, u) is None


def test_near_dup_pair_tok_universe(prod):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    _real_c27_pkg()
    from c27.gen import make_case, render

    rng = random.Random(48)
    for seed in range(5):
        c = make_case(seed + 200, surface="attribute")
        c["family_id"] = "hold"
        c["source_type"] = "open"
        c["sha256"] = hashlib.sha256(render(c).encode()).hexdigest()
        hold_u = {
            "hf": {
                "family_id": "hf",
                "source_type": "open",
                "tables": [{"cols": c["columns"], "rows": [[row[col] for col in c["columns"]] for row in c["table"]]}],
            }
        }
        u = prod.build_hold_universe(hold_u)
        train_c = copy.deepcopy(c)
        train_c["family_id"] = "train"
        train_c["columns"] = list(reversed(train_c["columns"]))
        train_c["sha256"] = hashlib.sha256(render(train_c).encode()).hexdigest()
        if canon.exact_jaccard(canon.tokens(c), canon.tokens(train_c)) >= canon.NEAR_DUP_J:
            snap = {k: train_c[k] for k in train_c if k not in ("rendered", "gold")}
            assert prod.universe_drop_reason(snap, u) in ("tok_universe", "rk_universe")


def _draw_surrogate_test_cases(hold_units, prod, n_keys=30, *, key_prefix="c27-d048-test", key_indices=None):
    import sampler as S

    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    _real_c27_pkg()
    from c27.gen import render

    indices = list(range(n_keys)) if key_indices is None else key_indices
    pairs = []
    for ki in indices:
        key = f"{key_prefix}-{ki}".encode()
        for u in hold_units:
            fid = u["family_id"]
            st = u["source_type"]
            for j in range(40):
                surface = prod.train_render.pick_surface(key, fid, j, st)
                case, reason = S.draw(u, key, j, surface)
                if case is None:
                    continue
                case["family_id"] = u.get("parent_family_id", fid)
                case["source_type"] = st
                text = render(case)
                case["sha256"] = hashlib.sha256(text.encode()).hexdigest()
                raw = {k: case[k] for k in case if k not in ("rendered", "gold")}
                pairs.append((raw, canon.case_record(case)))
    return pairs


def test_vault_parity_must_be_zero(prod, vault, tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    tr = _load_train_render()
    purge_dummy = "deadbeef00000001"
    purged_rid = "dsld:424242"
    purged_h16 = tr.dsld_rid_h16(purged_rid)
    assert purged_h16 not in {purge_dummy}

    hold_open = _open_unit(301, "hold-open")
    hold_fdc = _product_unit("fdc", 302, 8, "hold-fdc", tx=[f"hf{i}" for i in range(3)])
    train_open = _open_unit(303, "train-open")
    train_dsld = _product_unit("dsld", 304, 8, "train-dsld", tx=[f"tf{i}" for i in range(3)])
    units = [hold_open, hold_fdc, train_open, train_dsld]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "train-open", "forced": "TRAIN"}, {"family_id": "train-dsld", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["train-open", "train-dsld"], "PILOT": []},
        product_map={
            "hold-fdc": [f"fdc:{100 + i}" for i in range(8)],
            "train-dsld": [purged_rid] + [f"dsld:{200 + i}" for i in range(7)],
        },
        purge_h16=[purged_h16, purge_dummy],
    )
    units_p, sf, tp, g2, out, _usha, purge_p = paths
    c26_dir = tmp_path / "c26bl"
    c26_dir.mkdir()
    (c26_dir / "blocklist_c26_x.json").write_text(
        json.dumps({"tables": [{"canon_sha": "c" * 64, "value_hashes": ["0" * 16], "header_hashes": []}]})
    )
    prod.run(
        units_p,
        sf,
        tp,
        g2,
        out,
        "a" * 40,
        workers=1,
        c26_tables=prod.load_c26_tables(str(c26_dir)),
        dsld_purge_path=purge_p,
        c26_canon_shas=prod.load_c26_canon_shas(str(c26_dir)),
    )
    hold_units = [hold_open, hold_fdc]
    test_pairs = _draw_surrogate_test_cases(hold_units, prod)
    assert len(test_pairs) > 20
    canon_mod = vault.load_canon(str(ROOT))
    td = vault.stream_train_bundle(out, str(ROOT), canon_mod)
    c26_escrow = {
        "kind": "C27_C26_CANON",
        "canon_sha": prod.load_c26_canon_shas(str(c26_dir)),
        "tables": prod.load_c26_tables(str(c26_dir)),
    }
    purge_set = vault.load_escrow_purge(purge_p)
    checks, ok, not_run, _rl, _mm = vault.run_checks(test_pairs, td, c26_escrow, purge_set, canon_mod)
    required = json.loads(PLAN_PINS.read_text())["required_zero_checks"]
    for name in required:
        if name not in checks:
            continue
        ent = checks[name]
        if ent["count"] is None:
            assert name in not_run
        else:
            assert ent["count"] == 0, name
    assert ok


def test_duplicate_norm_column_names_in_hold_universe(prod):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    cols = ["dup", "dup", "size", "color"]
    row_vals = ["v1", "v2", "L", "red"]
    unit = {
        "family_id": "dup-col-h",
        "source_type": "open",
        "tables": [{"cols": cols, "rows": [row_vals]}],
    }
    u = prod.build_hold_universe({"dup-col-h": unit})
    assert any(len(s) >= 4 for s in u.row_items.values())
    row_dict = dict(zip(cols, row_vals, strict=True))
    dict_items = {
        f"{canon.norm(c)}={canon.norm(row_dict.get(c))}"
        for c in cols
        if canon.norm(row_dict.get(c)) is not None
    }
    assert len(dict_items) < max(len(s) for s in u.row_items.values())
    sub_cols = cols[:3]
    sub_table = [{c: row_vals[i] for i, c in enumerate(cols) if c in sub_cols} for _ in range(1)]
    sub_table[0] = {sub_cols[0]: row_vals[0], sub_cols[1]: row_vals[1], sub_cols[2]: row_vals[2]}
    proj = {
        "surface": "attribute",
        "columns": sub_cols,
        "table": sub_table,
        "family_id": "train",
        "source_type": "open",
    }
    _real_c27_pkg()
    from c27.gen import render

    proj["sha256"] = hashlib.sha256(render(proj).encode()).hexdigest()
    snap = {k: proj[k] for k in proj if k not in ("rendered", "gold")}
    assert prod.universe_drop_reason(snap, u) in ("rk_universe", "tok_universe")


def test_universe_error_fail_closed(prod):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    u = prod.build_hold_universe({"h": _open_unit(105, "h")})
    assert prod.universe_drop_reason({"surface": "attribute"}, u) == "universe_error"
    _real_c27_pkg()
    from c27.gen import make_case, render

    hc = make_case(106, surface="attribute")
    hc["family_id"] = "hold-f"
    hc["source_type"] = "open"
    hc["sha256"] = hashlib.sha256(render(hc).encode()).hexdigest()
    hold_rec = canon.case_record(hc)
    tc = make_case(107, surface="attribute")
    tc["family_id"] = "train-f"
    tc["source_type"] = "open"
    tc["sha256"] = hashlib.sha256(render(tc).encode()).hexdigest()
    train_rec = canon.case_record(tc)
    kept, _dropped, reasons, _ = prod.apply_hold_filter(
        [{"rec": train_rec, "utx": set()}],
        [{"rec": hold_rec, "utx": set()}],
        set(),
        set(),
        hold_universe=u,
    )
    assert kept == [] and reasons.get("universe_error") == 1


def _control_projection_fixture():
    _real_c27_pkg()
    from c27.gen import make_case

    shared = make_case(418, surface="attribute")
    cols = list(shared["columns"])
    assert len(cols) >= 4
    cols4 = cols[:4]
    table4 = [[row[c] for c in cols4] for row in shared["table"]]
    hold_open = {"family_id": "hold-open", "source_type": "open", "tables": [{"cols": cols4, "rows": table4}]}
    cols3 = cols4[:3]
    table3 = [[row[c] for c in cols3] for row in shared["table"]]
    train_open = {"family_id": "train-open", "source_type": "open", "tables": [{"cols": cols3, "rows": table3}]}
    return hold_open, train_open


def _vault_shared_row_keys(hold_units, prod, vault, td, purge_set, canon_mod, key_indices):
    pairs = _draw_surrogate_test_cases(
        hold_units, prod, key_prefix="c27-d048-control", key_indices=key_indices
    )
    checks, _ok, _nr, _rl, _mm = vault.run_checks(
        pairs, td, {"canon_sha": set(), "tables": [["2" * 16]]}, purge_set, canon_mod
    )
    return checks["shared_row_keys"]["count"], pairs


def test_control_empty_universe_and_no_purge(prod, vault, tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    tr = _load_train_render()
    purged_rid = "dsld:515151"
    purged_h16 = tr.dsld_rid_h16(purged_rid)
    hold_open, train_open = _control_projection_fixture()
    hold_dsld = _product_unit("dsld", 402, 8, "hold-dsld", tx=[f"ctrlhold{i}" for i in range(3)])
    train_dsld = _product_unit("dsld", 403, 8, "train-dsld", tx=[f"onlytrn{i}" for i in range(3)])
    train_keep = _open_unit(411, "train-keep")
    units = [hold_open, hold_dsld, train_open, train_dsld, train_keep]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[
            {"family_id": "train-open", "forced": "TRAIN"},
            {"family_id": "train-dsld", "forced": "TRAIN"},
            {"family_id": "train-keep", "forced": "TRAIN"},
        ],
        train_pilot={"TRAIN": ["train-open", "train-dsld", "train-keep"], "PILOT": []},
        product_map={"hold-dsld": [f"dsld:{10 + i}" for i in range(8)], "train-dsld": [purged_rid] + [f"dsld:{20 + i}" for i in range(7)]},
        purge_h16=[purged_h16],
    )
    units_p, sf, tp, g2, out, _usha, purge_p = paths
    c26_dir = tmp_path / "c26bl"
    c26_dir.mkdir()
    (c26_dir / "blocklist_c26_x.json").write_text(
        json.dumps({"tables": [{"canon_sha": "d" * 64, "value_hashes": ["1" * 16], "header_hashes": []}]})
    )
    empty_u = prod.HoldUniverse()
    real_process = prod._process_unit
    strip_hold = {"on": False}

    def _process_maybe_strip(args):
        res = real_process(args)
        if strip_hold["on"] and args[0].get("family_id") in ("hold-open", "hold-dsld"):
            res = dict(res)
            res["cases"] = []
        return res

    monkeypatch.setattr(prod, "_process_unit", _process_maybe_strip)

    def _no_universe(_hold):
        return empty_u

    monkeypatch.setattr(prod, "build_hold_universe", _no_universe)
    strip_hold["on"] = True
    prod.run(
        units_p,
        sf,
        tp,
        g2,
        out,
        "b" * 40,
        workers=1,
        c26_tables=prod.load_c26_tables(str(c26_dir)),
        dsld_purge_path=None,
        c26_canon_shas=None,
    )
    canon_mod = vault.load_canon(str(ROOT))
    td_broken = vault.stream_train_bundle(out, str(ROOT), canon_mod)
    purge_set = vault.load_escrow_purge(purge_p)
    assert len(td_broken["train_ids"]["d"] & purge_set) > 0
    hold_units = [hold_open, hold_dsld]
    key_indices = None
    for ki in range(64):
        cnt, _pairs = _vault_shared_row_keys(hold_units, prod, vault, td_broken, purge_set, canon_mod, [ki])
        if cnt > 0:
            key_indices = [ki]
            break
    assert key_indices is not None, "bounded key search must find shared_row_keys leak under broken producer"
    leak_cnt, _ = _vault_shared_row_keys(hold_units, prod, vault, td_broken, purge_set, canon_mod, key_indices)
    assert leak_cnt > 0
    strip_hold["on"] = False
    Path(out).unlink(missing_ok=True)
    prod.run(
        units_p,
        sf,
        tp,
        g2,
        out,
        "c" * 40,
        workers=1,
        c26_tables=prod.load_c26_tables(str(c26_dir)),
        dsld_purge_path=purge_p,
        c26_canon_shas=prod.load_c26_canon_shas(str(c26_dir)),
    )
    td_fixed = vault.stream_train_bundle(out, str(ROOT), canon_mod)
    fixed_cnt, _ = _vault_shared_row_keys(hold_units, prod, vault, td_fixed, purge_set, canon_mod, key_indices)
    assert fixed_cnt == 0
    assert len(td_fixed["train_ids"]["d"] & purge_set) == 0


def test_universe_filter_micro_benchmark(prod):
    rng = random.Random(48)
    hold_units = {}
    for fi in range(1500):
        fid = f"bench-h{fi}"
        n_rows = 134 if fi < 1499 else 134
        rows = [[f"v{fi}_{ri}_{cj}" for cj in range(6)] for ri in range(n_rows)]
        hold_units[fid] = {
            "family_id": fid,
            "source_type": "open",
            "tables": [{"cols": [f"c{cj}" for cj in range(6)], "rows": rows}],
        }
    t0 = time.perf_counter()
    u = prod.build_hold_universe(hold_units)
    t_build = time.perf_counter() - t0
    snaps = []
    for ti in range(20000):
        snaps.append(
            {
                "surface": "attribute",
                "columns": ["c0", "c1", "c2"],
                "table": [
                    {
                        "c0": f"t{ti}a",
                        "c1": f"t{ti}b",
                        "c2": rng.choice(["x", "y", "z"]),
                    }
                ],
                "family_id": "train",
                "source_type": "open",
            }
        )
    t1 = time.perf_counter()
    hits = sum(1 for s in snaps if prod.universe_drop_reason(s, u))
    elapsed = time.perf_counter() - t1
    print(
        f"benchmark build_s={t_build:.2f} filter_s={elapsed:.2f} "
        f"n_fam=1500 n_hold_rows=201000 n_train=20000 hits={hits}",
        flush=True,
    )
    assert elapsed < 120.0


def test_d48_preflight_synthetic(prod, vault, tmp_path, monkeypatch):
    rehash_mod = _load_rehash(prod)
    hold_fdc = _product_unit("fdc", 601, 8, "hold-pf", tx=[f"hpf{i}" for i in range(3)])
    train_open = _open_unit(602, "train-pf")
    train_dsld = _product_unit("dsld", 603, 8, "train-dsld-pf", tx=[f"tpf{i}" for i in range(3)])
    units = [hold_fdc, train_open, train_dsld]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[
            {"family_id": "train-pf", "forced": "TRAIN"},
            {"family_id": "train-dsld-pf", "forced": "TRAIN"},
        ],
        train_pilot={"TRAIN": ["train-pf", "train-dsld-pf"], "PILOT": []},
        product_map={
            "hold-pf": [f"fdc:{600 + i}" for i in range(8)],
            "train-dsld-pf": [f"dsld:{700 + i}" for i in range(8)],
        },
        purge_h16=["ab" * 8],
    )
    units_p, sf, tp, g2, out, _usha, purge_p = paths
    c26_dir = tmp_path / "c26bl"
    c26_dir.mkdir()
    (c26_dir / "blocklist_c26_x.json").write_text(
        json.dumps({"tables": [{"canon_sha": "f" * 64, "value_hashes": ["4" * 16], "header_hashes": []}]})
    )
    prod.run(
        units_p,
        sf,
        tp,
        g2,
        out,
        "d" * 40,
        workers=1,
        c26_tables=prod.load_c26_tables(str(c26_dir)),
        dsld_purge_path=purge_p,
        c26_canon_shas=prod.load_c26_canon_shas(str(c26_dir)),
    )
    rp = tmp_path / "rehash.json"
    rehash_mod.run_rehash(
        out,
        units_p,
        sf,
        tp,
        g2,
        str(rp),
        c26_tables=prod.load_c26_tables(str(c26_dir)),
        dsld_purge_path=purge_p,
        c26_canon_shas=prod.load_c26_canon_shas(str(c26_dir)),
    )
    c26_esc = tmp_path / "c26_escrow.json"
    c26_esc.write_text(
        json.dumps(
            {
                "kind": "C27_C26_CANON",
                "canon_sha": sorted(prod.load_c26_canon_shas(str(c26_dir))),
                "tables": prod.load_c26_tables(str(c26_dir)),
            },
            sort_keys=True,
        )
        + "\n"
    )
    pins_path = ROOT / "vault-staging" / "d011_37" / "pins" / "g2g3_pins.json"
    pf_path = ROOT / "audit" / "d048" / "d48_preflight.py"
    spec = importlib.util.spec_from_file_location("d48_preflight_test", pf_path)
    pf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pf)
    monkeypatch.setattr(pf, "_load_producer", lambda _tree: prod)
    monkeypatch.setattr(pf, "_load_vault", lambda _d: vault)
    argv = [
        str(VAULT_SRC.parent),
        str(ROOT),
        str(pins_path),
        out,
        str(rp),
        str(c26_esc),
        purge_p,
        units_p,
        sf,
        tp,
        g2,
        "--alt-keys",
        "4",
    ]
    import io
    from contextlib import redirect_stdout

    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = pf.main(argv)
    assert rc == 0
    doc = json.loads(buf.getvalue().strip())
    assert doc["shared_row_keys"]["count"] == 0
    assert doc["shared_row_keys"]["status"] == "ok"
    assert doc["n_surrogate_cases"] > 0


def test_rehash_with_purge_and_wrong_sha(prod, tmp_path, monkeypatch):
    rehash = _load_rehash(prod)
    units = [_open_unit(501, "open-r")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "open-r", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["open-r"], "PILOT": []},
        purge_h16=["cafebabe00000001"],
    )
    units_p, sf, tp, g2, out, _usha, purge_p = paths
    c26_dir = tmp_path / "c26bl"
    c26_dir.mkdir()
    (c26_dir / "blocklist_c26_x.json").write_text(
        json.dumps({"tables": [{"canon_sha": "e" * 64, "value_hashes": ["3" * 16], "header_hashes": []}]})
    )
    prod.run(
        units_p,
        sf,
        tp,
        g2,
        out,
        "a" * 40,
        c26_tables=prod.load_c26_tables(str(c26_dir)),
        dsld_purge_path=purge_p,
        c26_canon_shas=prod.load_c26_canon_shas(str(c26_dir)),
    )
    rp = tmp_path / "rehash.json"
    report = rehash.run_rehash(
        out,
        units_p,
        sf,
        tp,
        g2,
        str(rp),
        c26_tables=prod.load_c26_tables(str(c26_dir)),
        dsld_purge_path=purge_p,
        c26_canon_shas=prod.load_c26_canon_shas(str(c26_dir)),
    )
    assert report["pass"] is True
    bad = tmp_path / "bad_purge.json"
    bad.write_text(Path(purge_p).read_text().replace("cafebabe", "cafebabf", 1))
    with pytest.raises(SystemExit):
        rehash.run_rehash(
            out,
            units_p,
            sf,
            tp,
            g2,
            str(tmp_path / "r2.json"),
            c26_tables=prod.load_c26_tables(str(c26_dir)),
            dsld_purge_path=str(bad),
            c26_canon_shas=prod.load_c26_canon_shas(str(c26_dir)),
        )


def test_near_dup_integer_threshold(prod):
    assert prod._near_dup_quota_hit(4, 5)
    assert not prod._near_dup_quota_hit(3, 4)
    assert prod._near_dup_quota_hit(12, 15)


def test_open_v_multiset_duplicate_columns_exhaustive(prod):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon
    from itertools import combinations

    tables = [
        {"cols": ["a", "b", "a"], "rows": [["1", "x", "2"], ["2", "y", "2"]]},
        {
            "cols": ["a", "b", "a", "c", "a"],
            "rows": [["1", "w", "2", "q", "3"], ["2", "w", "1", "q", "1"]],
        },
        {"cols": ["A", "b", "a "], "rows": [["p", "r", "P"], ["q", "s", "Q"]]},
    ]
    for ti, tab in enumerate(tables):
        cols = tab["cols"]
        rows = tab["rows"]
        unit = {"family_id": f"dup-ex-{ti}", "source_type": "open", "tables": [tab]}
        u = prod.build_hold_universe({unit["family_id"]: unit})
        item_sets, v_counters = prod._unit_attr_surfaces(unit)
        fam_tok = {t for t, fis in u.tok_to_fams.items() if 0 in fis}
        ncols = len(cols)
        for k in range(1, ncols + 1):
            for ci in combinations(range(ncols), k):
                ci_sorted = sorted(ci)
                cs = [cols[i] for i in ci_sorted]
                for ri, row_vals in enumerate(rows):
                    table = [{cs[t]: rows[ri][ci_sorted[t]] for t in range(k)}]
                    case = {"surface": "attribute", "columns": cs, "table": table}
                    assert Counter(canon.value_rows(case)[0]) <= v_counters[ri]
                    assert set(canon.case_rows(case)[0]) <= item_sets[ri]
                    assert canon.tokens(case) <= fam_tok
    legacy = Counter(canon.norm(v) for c, v in zip(tables[0]["cols"], tables[0]["rows"][0]) if canon.norm(v) is not None)
    cs = tables[0]["cols"]
    table = [{cs[t]: tables[0]["rows"][0][t] for t in range(3)}]
    case = {"surface": "attribute", "columns": cs, "table": table}
    vr0 = Counter(canon.value_rows(case)[0])
    assert vr0 <= prod._attr_row_value_counter(tables[0]["cols"], tables[0]["rows"][0])
    assert not (vr0 <= legacy)


def test_d48_sweep_unit_worker(prod, tmp_path):
    sweep_path = ROOT / "audit" / "d048" / "d48_sweep.py"
    spec = importlib.util.spec_from_file_location("d48_sweep_test", sweep_path)
    sw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sw)
    rows = [[f"a{r}", f"b{r}", f"a2{r}", f"c{r}"] for r in range(6)]
    unit = {
        "family_id": "sw-dup",
        "source_type": "open",
        "tables": [{"cols": ["a", "b", "a", "c"], "rows": rows}],
    }
    units_p = tmp_path / "u.jsonl"
    _write_units(units_p, [unit])
    part = sw.sweep_one_unit((unit, 4, 8, "c27-d048-sweep-test"))
    assert sum(part["violations"].values()) == 0
    assert part["forced_draws"] > 0


def test_d48_sweep_legacy_v_counter_violates(prod, monkeypatch):
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon

    sweep_path = ROOT / "audit" / "d048" / "d48_sweep.py"
    spec = importlib.util.spec_from_file_location("d48_sweep_test2", sweep_path)
    sw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sw)

    def _legacy(cols, row_vals):
        return Counter(canon.norm(v) for c, v in zip(cols, row_vals) if canon.norm(v) is not None)

    monkeypatch.setattr(prod, "_attr_row_value_counter", _legacy)
    rows = [["1", "x", "2"]] * 6
    unit = {
        "family_id": "sw-legacy",
        "source_type": "open",
        "tables": [{"cols": ["a", "b", "a"], "rows": rows}],
    }
    part = sw.sweep_one_unit((unit, 1, 1, "c27-d048-sweep-legacy"))
    assert part["violations"].get("vtok", 0) > 0 or part["violations"].get("row", 0) > 0


def test_d048_sweep_v2_empty_row_contained_nonempty_still_flagged():
    """D011-48 sweep v2: an all-None sampled row is trivially contained; a foreign non-empty row is still a 'row' violation."""
    import importlib.util, os
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    spec = importlib.util.spec_from_file_location("d48_sweep_t", os.path.join(root, "audit", "d048", "d48_sweep.py"))
    sw = importlib.util.module_from_spec(spec); spec.loader.exec_module(sw)
    unit = {"family_id": "f1", "source_type": "open",
            "tables": [{"cols": ["a", "b", "c"], "rows": [["1", "2", "3"], ["4", "5", "6"], [None, None, "9"]]}]}
    u = sw.prod.build_hold_universe({"f1": unit})
    base = {"surface": "attribute", "columns": ["a", "b"]}
    ok = dict(base, table=[{"a": "1", "b": "2"}, {"a": None, "b": None}, {"a": "4", "b": "5"}])
    assert sw._case_violation(ok, u, unit) is None
    bad = dict(base, table=[{"a": "1", "b": "5"}, {"a": None, "b": None}])
    assert sw._case_violation(bad, u, unit) == "row"
