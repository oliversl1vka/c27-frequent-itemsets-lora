"""1% re-hash binding for TRAIN hash bundles (Hub; counts/hashes only)."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import os
import sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "src"))
sys.path.insert(0, os.path.join(_REPO, "src", "g2"))

import g2g3_canon as canon  # noqa: E402
import g2g3_train_hashes as prod  # noqa: E402

_CANON_B_FIELDS = ("ch", "vch", "rk", "vk", "rs", "tk", "tv")


def _refuse(msg: str) -> None:
    print(json.dumps({"error": msg}), flush=True)
    sys.exit(2)


def _load_canon_b(path: str):
    spec = importlib.util.spec_from_file_location("canon_b", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "case_record_b"):
        _refuse("canon-b module missing case_record_b")
    return mod


def read_bundle(path: str) -> tuple[dict, dict, list[dict]]:
    header: dict | None = None
    footer: dict | None = None
    cases: list[dict] = []
    with gzip.open(path, "rt", encoding="utf-8") as gz:
        for line in gz:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            t = obj.get("t")
            if t == "header":
                header = obj
            elif t == "case":
                cases.append({k: v for k, v in obj.items() if k != "t"})
            elif t == "footer":
                footer = obj
    if header is None or footer is None:
        _refuse("bundle missing header or footer")
    return header, footer, cases


def select_rehash_families(plain_sha: str, fks: list[str]) -> list[str]:
    scored = []
    for fk in sorted(set(fks)):
        v = int(hashlib.sha256((plain_sha + "|" + fk).encode()).hexdigest()[:16], 16) / 2**64
        scored.append((v, fk))
    scored.sort(key=lambda x: (x[0], x[1]))
    chosen = [fk for v, fk in scored if v < 0.01]
    n = len(scored)
    need = min(10, n)
    if len(chosen) < need:
        chosen = [fk for _, fk in scored[:need]]
    return chosen


def _cases_by_fk(cases: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for c in cases:
        out.setdefault(c["fk"], []).append(c)
    return out


def _norm_cap_items(items: list) -> set[str]:
    return {x for x in (canon.norm(i) for i in items) if x is not None}


def run_rehash(
    bundle_path: str,
    units_path: str,
    split_families_path: str,
    train_pilot_path: str,
    g2_rundir: str,
    out_path: str,
    *,
    dropped_path: str | None = None,
    canon_b_path: str | None = os.path.join(_REPO, "src", "g2", "g2g3_canon_b.py"),
    workers: int = 1,
    c26_tables: list | None = None,
    units_train_path: str | None = None,
    units_train_check_path: str | None = None,
    dsld_purge_path: str | None = None,
    c26_canon_shas: set[str] | None = None,
) -> dict:
    with open(bundle_path, "rb") as bf:
        plain_sha = hashlib.sha256(bf.read()).hexdigest()
    header, footer, bundle_cases = read_bundle(bundle_path)
    if header.get("bundle_format") != prod.BUNDLE_FORMAT:
        _refuse("unsupported bundle_format")
    header_purge_sha = header.get("dsld_purge_sha256")
    purge_set: set[str] | None = None
    dsld_purge_sha256: str | None = None
    if header_purge_sha is not None:
        if not dsld_purge_path:
            _refuse("--dsld-purge required when bundle header carries dsld_purge_sha256")
        purge_set, dsld_purge_sha256 = prod.train_render.load_dsld_purge(dsld_purge_path)
        if dsld_purge_sha256 != header_purge_sha:
            _refuse("dsld-purge file sha256 mismatch vs bundle header")
    elif dsld_purge_path:
        purge_set, dsld_purge_sha256 = prod.train_render.load_dsld_purge(dsld_purge_path)
    if dropped_path is None:
        dropped_path = prod._dropped_sidecar_path(bundle_path)
    try:
        dropped_doc = json.load(open(dropped_path))
        dropped_list = dropped_doc.get("rs") or []
    except (OSError, json.JSONDecodeError):
        _refuse("dropped sidecar unreadable")
    if footer.get("dropped_rs_sha256") != prod._dropped_rs_sha256(dropped_list):
        _refuse("dropped sidecar sha mismatch")

    by_fk = _cases_by_fk(bundle_cases)
    selected_fks = select_rehash_families(plain_sha, list(by_fk))
    fid_by_fk: dict[str, str] = {}
    with open(units_path) as uf:
        for line in uf:
            u = json.loads(line)
            fid = str(u["family_id"])
            fid_by_fk[canon.family_key(fid)] = fid

    selected_fids = {fid_by_fk[fk] for fk in selected_fks if fk in fid_by_fk}

    filt, _fsha, marker_record = prod.g2_check(g2_rundir)
    # D011-41/42: TRAIN-only units (giant brand units + forced) carry fk = parent family; reproduce them like the producer.
    ut_units: list[dict] = []
    gfk: str | None = None
    n_ut_giant_lines = 0
    if units_train_check_path and not units_train_path:
        _refuse("--units-train-check given without --units-train")
    if bool(header.get("units_train_sha256")) != bool(units_train_path):
        _refuse("bundle/units_train binding mismatch")
    if units_train_path and header.get("units_train_sha256") != prod._file_sha256(units_train_path):
        _refuse("units_train sha differs from bundle header")
    if units_train_check_path and header.get("units_train_check_sha256") != prod._file_sha256(units_train_check_path):
        _refuse("units_train check sha differs from bundle header")
    if units_train_path:
        if not units_train_check_path:
            _refuse("--units-train-check required with --units-train")
        _det, _chk, _usha, addendum = prod.train_render._validate_units_train_chain(
            units_train_path, units_train_check_path, g2_rundir, marker_record
        )
        # d043a MUST 2: bind the validated chain itself to the bundle header.
        if _usha != header.get("units_train_sha256"):
            _refuse("validated units_train sha differs from bundle header")
        det_path = os.path.join(os.path.dirname(units_train_path), "UNITS_TRAIN_DET.json")
        if prod._file_sha256(det_path) != header.get("units_train_det_sha256"):
            _refuse("UNITS_TRAIN_DET sha differs from bundle header")
        # d043a MUST 1: the giant family is always re-hashed when the bundle carries units_train.
        giant = _det.get("giant_family_id")
        if not giant:
            _refuse("UNITS_TRAIN_DET has no giant_family_id")
        gfk = canon.family_key(str(giant))
        selected_fks = sorted(set(selected_fks) | {gfk})
        sel = set(selected_fks)
        with open(units_train_path) as tf:
            for line in tf:
                u = json.loads(line)
                u["family_id"] = str(u["family_id"])
                if hashlib.sha256(u["family_id"].encode()).hexdigest()[:16] in addendum:
                    continue
                parent = str(u.get("parent_family_id", u["family_id"]))
                if parent == str(giant):
                    n_ut_giant_lines += 1
                if canon.family_key(parent) in sel:
                    ut_units.append(u)
    units_sha = prod._file_sha256(units_path)
    if (marker_record.get("input_sha256") or {}).get("units.jsonl") != units_sha:
        _refuse("units sha mismatch")

    fams = json.load(open(split_families_path))["families"]
    tpa = json.load(open(train_pilot_path))
    train_ids = {str(f["family_id"]) for f in fams if f.get("forced") == "TRAIN"} | set(map(str, tpa["TRAIN"]))
    exc = prod._load_g2_exclusion()
    if exc:
        train_ids -= set(exc["families"])
    pilot_ids = set(map(str, tpa.get("PILOT") or []))
    drop_f = set(map(str, filt.get("drop_open_families") or []))
    drop_p = set(map(str, filt.get("drop_products") or []))

    units_by_fid: dict[str, dict] = {}
    product_fids: set[str] = set()
    with open(units_path) as uf:
        for line in uf:
            u = json.loads(line)
            u["family_id"] = str(u["family_id"])
            fid = u["family_id"]
            if fid in pilot_ids:
                continue
            if fid not in train_ids or fid not in selected_fids:
                continue
            if u["source_type"] == "open" and fid in drop_f:
                continue
            units_by_fid[fid] = u
            if u["source_type"] != "open":
                product_fids.add(fid)

    if ut_units:
        for u in ut_units:
            parent = str(u.get("parent_family_id", u["family_id"]))
            if parent not in train_ids:
                _refuse("units_train parent not TRAIN")
            if u.get("source_type") != "open":
                rids = list(u.get("record_ids") or [])
                prods = u.get("products") or []
                if len(rids) != len(prods):
                    _refuse("units_train product/record mismatch")
                keep = [(p, r) for p, r in zip(prods, rids) if r not in drop_p and not (purge_set and prod.train_render.is_purged_dsld(r, purge_set))]
                u["products"] = [p for p, _ in keep]
                u["record_ids"] = [r for _, r in keep]
            units_by_fid[u["family_id"]] = u
            selected_fids.add(u["family_id"])
    rid_map = prod.product_record_ids(product_fids) if product_fids else {}
    for fid, u in list(units_by_fid.items()):
        if u["source_type"] == "open":
            continue
        rids = rid_map.get(fid, [])
        if u.get("record_ids") is not None:
            rids = u["record_ids"]
        kept_p = []
        for p, rid in zip(u.get("products") or [], rids):
            if rid in drop_p:
                continue
            if purge_set and prod.train_render.is_purged_dsld(rid, purge_set):
                continue
            kept_p.append(p)
        u["products"] = kept_p
    key = header.get("key", prod.KEY.decode()).encode()
    j_max = int(header.get("j_max", 40))

    reproduced = prod.reproduce_train_for_families(
        units_by_fid,
        selected_fids,
        key=key,
        j_max=j_max,
        workers=workers,
    )
    hold_units: dict[str, dict] = {}
    hold_product_fids: set[str] = set()
    with open(units_path) as uf:
        for line in uf:
            u = json.loads(line)
            u["family_id"] = str(u["family_id"])
            fid = u["family_id"]
            if fid in pilot_ids or fid in train_ids:
                continue
            hold_units[fid] = u
            if u.get("source_type") in ("dsld", "fdc"):
                hold_product_fids.add(fid)
    hold_rid_map = prod.product_record_ids(hold_product_fids) if hold_product_fids else {}
    hold_args = [
        (u, key, j_max)
        for u in sorted(hold_units.values(), key=lambda u: prod.train_render._family_order_key(u, key))
    ]
    hold_items: list[dict] = []
    if hold_args:
        if workers <= 1:
            hold_results = [prod._process_unit(a) for a in hold_args]
        else:
            from multiprocessing import Pool

            with Pool(workers) as pool:
                hold_results = pool.map(prod._process_unit, hold_args, chunksize=4)
        for res in hold_results:
            hold_items.extend(res["cases"])

    gkey_fn, gtins_fn, union_txkeys_fn = prod._det5_fns()
    all_rids: set[str] = set()
    for fid, u in units_by_fid.items():
        all_rids.update(prod._kept_rids_for_unit(fid, u, rid_map, drop_p, purge_set))
    for fid, u in hold_units.items():  # HOLD full raw rows feed the HOLD universe exactly as in the producer
        if u.get("source_type") in ("dsld", "fdc"):
            all_rids.update(hold_rid_map.get(fid, []))
    raw = prod.raw_products(all_rids)
    train_sets: dict[str, set[str]] = {"d": set(), "f": set(), "g": set(), "dtx": set(), "utx": set()}
    for fid, u in units_by_fid.items():
        rids = prod._kept_rids_for_unit(fid, u, rid_map, drop_p, purge_set)
        capped = prod._capped_tx_for_unit(u, rid_map, drop_p, purge_set)
        part = prod._product_key_sets(
            rids,
            raw,
            gkey_fn=gkey_fn,
            gtins_fn=gtins_fn,
            union_txkeys_fn=union_txkeys_fn,
            capped_tx_lists=capped,
        )
        for k in train_sets:
            train_sets[k] |= part[k]

    hold_fam_utx: set[str] = set()
    hold_case_utx: set[str] = set()
    for hi in hold_items:
        hold_case_utx |= hi.get("utx") or set()
    for fid, u in hold_units.items():
        if u.get("source_type") in ("dsld", "fdc"):
            rids = hold_rid_map.get(fid, [])
            capped = [p.get("tx") for p in (u.get("products") or []) if p.get("tx")]
            part = prod._product_key_sets(
                rids,
                raw,
                gkey_fn=gkey_fn,
                gtins_fn=gtins_fn,
                union_txkeys_fn=union_txkeys_fn,
                capped_tx_lists=capped,
            )
            hold_fam_utx |= part.get("utx") or set()

    if c26_tables is not None:  # same C26 value-hash drop as the producer
        c26ix = canon.C26ValueIndex(c26_tables)
        reproduced = [it for it in reproduced if not c26ix.hit(canon.c26_value_sig(it["case"]))]
    if c26_canon_shas:
        reproduced = [it for it in reproduced if it["rec"]["c26"] not in c26_canon_shas]
    hold_universe = prod.build_hold_universe(hold_units)
    kept_items, _drop, _td, _hc = prod.apply_hold_filter(
        reproduced,
        hold_items,
        hold_fam_utx | hold_case_utx,
        train_sets.get("utx", set()),
        hold_universe,
    )
    repro_by_fk: dict[str, dict[str, dict]] = {}
    repro_case_by_rs: dict[str, dict] = {}
    for item in kept_items:
        rec = item["rec"]
        repro_by_fk.setdefault(rec["fk"], {})[rec["rs"]] = rec
        if "case" in item:
            repro_case_by_rs[rec["rs"]] = item["case"]

    mismatch_a = 0
    mismatch_b = 0
    n_cases = 0
    canon_b_mod = _load_canon_b(canon_b_path) if canon_b_path else None

    for fk in selected_fks:
        bundle_recs = {c["rs"]: c for c in by_fk.get(fk, [])}
        repro_map = repro_by_fk.get(fk, {})
        for rs, bc in bundle_recs.items():
            n_cases += 1
            rc = repro_map.get(rs)
            if rc is None or rc != bc:
                mismatch_a += 1
            elif canon_b_mod is not None:
                cs = repro_case_by_rs.get(rs)
                if cs is None:
                    mismatch_b += 1
                else:
                    rb = canon_b_mod.case_record_b(cs)
                    for fld in _CANON_B_FIELDS:
                        if rb.get(fld) != bc.get(fld):
                            mismatch_b += 1
                            break
        for rs in repro_map:
            if rs not in bundle_recs:
                mismatch_a += 1

    raw_mismatch = 0
    raw_missing = 0
    n_raw_rows = 0
    for fid in selected_fids:
        u = units_by_fid.get(fid)
        if not u or u.get("source_type") == "open":
            continue
        rids = prod._kept_rids_for_unit(fid, u, rid_map, drop_p)
        prod_rids = u["record_ids"] if u.get("record_ids") is not None else rid_map.get(fid, [])
        for p, rid in zip(u.get("products") or [], prod_rids):
            if rid in drop_p:
                continue
            if purge_set and prod.train_render.is_purged_dsld(rid, purge_set):
                continue
            n_raw_rows += 1
            entry = raw.get(rid)
            if not entry:
                raw_missing += 1  # D011-39 (Sonnet d039 N3): fail, never skip
                continue
            cap_parse = _norm_cap_items(entry.get("cap") or [])
            cap_unit = _norm_cap_items(p.get("tx") or [])
            if cap_parse != cap_unit:
                raw_mismatch += 1

    report = {
        "kind": "C27_G2G3_REHASH",
        "bundle_plain_sha256": plain_sha,
        "canon_version": canon.CANON_VERSION,
        "dsld_purge_sha256": dsld_purge_sha256,
        "n_families": len(selected_fks),
        "n_cases": n_cases,
        "n_raw_rows": n_raw_rows,
        "mismatch_a": mismatch_a,
        "mismatch_b": mismatch_b,
        "raw_mismatch": raw_mismatch,
        "raw_missing": raw_missing,
        "canon_b_used": bool(canon_b_mod),
        "n_units_train_reproduced": len(ut_units),
        "units_train_giant_forced": gfk is not None,
        "n_units_train_giant_lines": n_ut_giant_lines,
        "n_giant_bundle_cases": len({c["rs"] for c in by_fk.get(gfk, [])}) if gfk else 0,
        "n_giant_repro_cases": len(repro_by_fk.get(gfk, {})) if gfk else 0,
        "pass": bool(canon_b_mod) and n_cases > 0 and mismatch_a == 0 and mismatch_b == 0 and raw_mismatch == 0 and raw_missing == 0
        and (gfk is None or (len({c["rs"] for c in by_fk.get(gfk, [])}) > 0
                             and {c["rs"] for c in by_fk.get(gfk, [])} == set(repro_by_fk.get(gfk, {})))),
    }
    tmp = out_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(report, f, sort_keys=True)
        f.write("\n")
    os.replace(tmp, out_path)
    os.chmod(out_path, 0o600)
    return report


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="1% TRAIN bundle re-hash")
    p.add_argument("bundle")
    p.add_argument("units")
    p.add_argument("split_families")
    p.add_argument("train_pilot")
    p.add_argument("g2_rundir")
    p.add_argument("out")
    p.add_argument("--canon-b", default=os.path.join(_REPO, "src", "g2", "g2g3_canon_b.py"))
    p.add_argument("--dropped")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--c26bl-dir", required=True)
    p.add_argument("--dsld-purge", dest="dsld_purge", default=None)
    p.add_argument("--units-train", dest="units_train", default=None)
    p.add_argument("--units-train-check", dest="units_train_check", default=None)
    args = p.parse_args(argv)
    try:
        report = run_rehash(
            args.bundle,
            args.units,
            args.split_families,
            args.train_pilot,
            args.g2_rundir,
            args.out,
            dropped_path=args.dropped,
            canon_b_path=args.canon_b,
            workers=args.workers,
            c26_tables=prod.load_c26_tables(args.c26bl_dir),
            units_train_path=args.units_train,
            units_train_check_path=args.units_train_check,
            dsld_purge_path=args.dsld_purge,
            c26_canon_shas=prod.load_c26_canon_shas(args.c26bl_dir),
        )
    except SystemExit:
        raise
    except Exception:
        _refuse("internal error")
    print(json.dumps({k: report[k] for k in report if k != "pass"}, sort_keys=True), flush=True)
    sys.exit(0 if report["pass"] else 1)


if __name__ == "__main__":
    main()
