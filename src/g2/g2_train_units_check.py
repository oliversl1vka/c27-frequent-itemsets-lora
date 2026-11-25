"""D011-41 scoped G2 check for units_train (D011-29 item 1 amendment). Counts and hashes only on stdout/output.
Usage: g2_train_units_check.py UNITS_TRAIN_DIR G2_RUNDIR SPLIT_FAMILIES TRAIN_PILOT_ASSIGNED OUT_JSON
       [--plant-control SCRATCHDIR --hold-units UNITS_JSONL]
Uses the run-13 det5 key functions unchanged (imported from C27_G2_DIR, default ~/c27_ops/g2); refuses if g2_det5.py's sha256
differs from the code_sha256 recorded in the run-13 marker."""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import os
import shutil
import sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
H = os.path.expanduser("~/c27_data")
MUST_ZERO = (
    "rec_not_trainside", "rec_hold_side", "rec_in_drop_products", "rec_purged", "rec_in_two_units",
    "rec_not_parent_member", "rec_unknown_family", "units_record_product_len_mismatch", "prod_unkeyed",
    "prod_raw_tx_in_hold", "prod_gtin_in_hold", "unit_tx_in_hold", "binding_mismatch",
)


def _file_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _h16(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def _load_bin_keys(path: str) -> set[bytes]:
    raw = open(path, "rb").read()
    return {raw[i : i + 16] for i in range(0, len(raw), 16)}


def _sides(fams: list[dict], tpa: dict) -> tuple[set[str], set[str]]:
    t = {str(x) for x in tpa["TRAIN"]} | {str(x) for x in tpa.get("PILOT") or []}
    trainside = {str(f["family_id"]) for f in fams if f.get("forced") == "TRAIN"} | t
    hold = {str(f["family_id"]) for f in fams if f.get("forced") is None and str(f["family_id"]) not in trainside}
    return trainside, hold


def dsld_h16(rid: str) -> str:
    return hashlib.sha256(f"dsld:{int(rid.split(':', 1)[1])}".encode()).hexdigest()[:16]


def _import_det5():
    g2 = os.path.expanduser(os.environ.get("C27_G2_DIR", "~/c27_ops/g2"))
    if g2 not in sys.path:
        sys.path.insert(0, g2)
    import g2_det5 as det5  # noqa: E402
    import g2_det3 as det3  # noqa: E402

    return det5, det3


def _rowkeys(det5, rows):
    rk = det5.union_rowkeys(rows)
    return rk[0] if isinstance(rk, tuple) else rk


def check_units_train(units, *, fam_of, members, trainside, hold_fams, drop_products, drop_open, purged_h16,
                      hold_keys, hold_tabs, det5_mod, prodk):
    """prodk: record_id -> (tx key set, gtin set) from det5.products (raw). Returns (counts, addendum unit h16 list)."""
    C = collections.Counter({k: 0 for k in MUST_ZERO})
    addendum: set[str] = set()
    seen: set[str] = set()
    for u in units:
        uid = str(u["family_id"])
        parent = str(u.get("parent_family_id", uid))
        st = u.get("source_type")
        rids = [str(r) for r in (u.get("record_ids") or [])]
        if st != "open":
            prods = u.get("products") or []
            if len(rids) != len(prods):
                C["units_record_product_len_mismatch"] += 1
        pmem = set(members.get(parent, ()))
        for rid in rids:
            if rid in seen:
                C["rec_in_two_units"] += 1
            seen.add(rid)
            fam = fam_of.get(rid)
            if fam is None:
                C["rec_unknown_family"] += 1
            else:
                if fam in hold_fams:
                    C["rec_hold_side"] += 1
                if fam not in trainside:
                    C["rec_not_trainside"] += 1
            if rid in drop_products:
                C["rec_in_drop_products"] += 1
            if rid.startswith("dsld:") and dsld_h16(rid) in purged_h16:
                C["rec_purged"] += 1
            if rid not in pmem:
                C["rec_not_parent_member"] += 1
        if st == "open":
            hit = parent in drop_open
            for tab in u.get("tables") or []:
                rows = tab.get("rows") or []
                if _rowkeys(det5_mod, rows) & hold_keys or det5_mod.union_tablekeys(rows) & hold_tabs:
                    hit = True
            if hit:
                addendum.add(_h16(uid))
            continue
        for rid, p in zip(rids, u.get("products") or []):
            e = prodk.get(rid)
            if not e:
                C["prod_unkeyed"] += 1
                continue
            tx, g = e
            C["prod_raw_tx_in_hold"] += bool(tx & hold_keys)
            C["prod_gtin_in_hold"] += sum(det5_mod.gkey(x) in hold_keys for x in g)
            L = p.get("tx") or []
            C["unit_tx_in_hold"] += bool(det5_mod.union_txkeys(L, L) & hold_keys)
    return dict(C), sorted(addendum)


def _members():
    import pandas as pd

    members = collections.defaultdict(set)
    fam_of = {}
    for p in (f"{H}/fam/union/families_union_open.parquet", f"{H}/fam/union/families_union_dsld_fdc.parquet",
              f"{H}/fam/w2/families_w2.parquet"):
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            members[fid].add(rid)
            fam_of[rid] = fid
    return members, fam_of


def _marker(g2_rundir):
    mp = os.path.join(g2_rundir, "G2V5_DET_VERIFY_OK_PROVISIONAL")
    if not os.path.isfile(mp):
        print("REFUSE: run-13 marker missing", flush=True)
        sys.exit(2)
    rec = {}
    for ln in open(mp).read().splitlines():
        try:
            o = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if isinstance(o, dict) and "code_sha256" in o:
            rec = o
    return mp, rec


def plant_controls(units, ctx, prodk, products_fn, hold_rid, hold_open_row, purged_rid):
    """Plant (a) HOLD product, (b) duplicate record, (c) purged id, (d) HOLD open row on a deep copy; returns fired flags."""
    det5 = ctx["det5_mod"]
    pu = copy.deepcopy(units)
    brand = [u for u in pu if u.get("unit_kind") == "giant_brand"]
    opens = [u for u in pu if u.get("source_type") == "open"]
    extra = products_fn({hold_rid, purged_rid} - {None})
    pk = dict(prodk)
    pk.update(extra)
    fired = {}
    # (a)
    a = brand[0]
    a["record_ids"].append(hold_rid)
    a["products"].append({"cat": None, "tx": ctx["hold_tx"], "attr": {}})
    # (b)
    b = brand[1]
    b["record_ids"].append(brand[2]["record_ids"][0])
    b["products"].append(brand[2]["products"][0])
    # (c)
    c = brand[3]
    c["record_ids"].append(purged_rid)
    c["products"].append({"cat": None, "tx": [], "attr": {}})
    # (d)
    if opens and hold_open_row is not None:
        opens[0]["tables"][0]["rows"].append(hold_open_row)
    kw = {k: v for k, v in ctx.items() if k not in ("hold_tx",)}
    cnt, add = check_units_train(pu, prodk=pk, **kw)
    fired["control_a_fired"] = bool(cnt["rec_hold_side"] and cnt["prod_raw_tx_in_hold"] and cnt["unit_tx_in_hold"])
    fired["control_b_fired"] = bool(cnt["rec_in_two_units"])
    fired["control_c_fired"] = bool(cnt["rec_purged"])
    if opens and hold_open_row is not None:
        fired["control_d_fired"] = _h16(str(opens[0]["family_id"])) in add
    else:
        fired["control_d_fired"] = "n/a"
    return fired


def main(argv=None):
    p = argparse.ArgumentParser()
    for a in ("units_train_dir", "g2_rundir", "split_families", "train_pilot_assigned", "out_json"):
        p.add_argument(a)
    p.add_argument("--plant-control")
    p.add_argument("--hold-units")
    a = p.parse_args(argv)
    det5, det3 = _import_det5()
    det5_path = os.path.realpath(det5.__file__)
    det5_sha = _file_sha256(det5_path[:-1] if det5_path.endswith(".pyc") else det5_path)
    mp, mrec = _marker(a.g2_rundir)
    want = (mrec.get("code_sha256") or {}).get("g2_det5.py")
    if want != det5_sha:
        print("REFUSE: g2_det5.py sha differs from run-13 marker", flush=True)
        sys.exit(2)
    up = os.path.join(a.units_train_dir, "units_train.jsonl")
    dp = os.path.join(a.units_train_dir, "UNITS_TRAIN_DET.json")
    usha = _file_sha256(up)
    det = json.load(open(dp))
    fams = json.load(open(a.split_families))["families"]
    tpa = json.load(open(a.train_pilot_assigned))
    trainside, hold = _sides(fams, tpa)
    filt = json.load(open(os.path.join(a.g2_rundir, "trainside_filter.json")))
    drop_p = set(map(str, filt.get("drop_products") or []))
    drop_o = set(map(str, filt.get("drop_open_families") or []))
    hk = _load_bin_keys(os.path.join(a.g2_rundir, "hold_keys.bin"))
    ht = _load_bin_keys(os.path.join(a.g2_rundir, "hold_tabs.bin"))
    members, fam_of = _members()
    _, touched, _ = det3.c26_sets()
    units = [json.loads(ln) for ln in open(up) if ln.strip()]
    need = {str(r) for u in units if u.get("source_type") != "open" for r in u.get("record_ids") or []}
    prodk = det5.products(need, collections.Counter())
    ctx = dict(fam_of=fam_of, members=members, trainside=trainside, hold_fams=hold, drop_products=drop_p, drop_open=drop_o,
               purged_h16=touched, hold_keys=hk, hold_tabs=ht, det5_mod=det5)
    counts, addendum = check_units_train(units, prodk=prodk, **ctx)
    counts["binding_mismatch"] = int(det.get("units_train_sha256") != usha)
    out = {
        "kind": "G2_TRAIN_UNITS_CHECK", "provisional": True, "reason": "pending vault canary-verify for run 13 (D011-41 §1)",
        "units_train_sha256": usha, "units_train_det_sha256": _file_sha256(dp), "marker_sha256": _file_sha256(mp),
        "hold_keys_sha256": _file_sha256(os.path.join(a.g2_rundir, "hold_keys.bin")),
        "hold_tabs_sha256": _file_sha256(os.path.join(a.g2_rundir, "hold_tabs.bin")),
        "g2_det5_sha256": det5_sha, "g2_train_units_check_sha256": _file_sha256(__file__),
        "n_units": len(units), "n_records_keyed": len(need), "counts": counts,
        "addendum_drop_open_units": addendum, "n_addendum_drop_open_units": len(addendum),
        "pass": all(counts[k] == 0 for k in MUST_ZERO),
    }
    if a.plant_control:
        os.makedirs(a.plant_control, mode=0o700, exist_ok=True)
        scratch = os.path.join(a.plant_control, "units_train.planted.jsonl")
        shutil.copyfile(up, scratch)
        os.chmod(scratch, 0o600)
        hold_rid = hold_tx = None
        import zipfile
        parse_dsld_label = det5.parse_dsld_label
        z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip")
        names = set(z.namelist())
        for rid in sorted(r for f in sorted(hold) for r in members.get(f, ()) if r.startswith("dsld:")):
            n = f"DSLD-full-database-JSON/{rid.split(':', 1)[1]}.json"
            if n in names:
                cap, _full, _ = parse_dsld_label(json.loads(z.read(n)))
                if len(set(cap)) >= 3:
                    hold_rid, hold_tx = rid, cap
                    break
        giant = str(det.get("giant_family_id"))
        purged_rid = next((r for r in sorted(members.get(giant, ())) if r.startswith("dsld:") and dsld_h16(r) in touched), None)
        hold_row = None
        if a.hold_units:
            for ln in open(a.hold_units):
                u = json.loads(ln)
                if u.get("source_type") == "open" and str(u["family_id"]) in hold:
                    for t in u.get("tables") or []:
                        for r in t.get("rows") or []:
                            if r and _rowkeys(det5, [r]) & hk:
                                hold_row = r
                                break
                        if hold_row:
                            break
                if hold_row:
                    break
        ctx["hold_tx"] = hold_tx
        planted_units = [json.loads(ln) for ln in open(scratch) if ln.strip()]
        def dsld_only(need):  # same DSLD branch as det5.products (avoids a second full FDC stream)
            o = {}
            for r in need:
                n = f"DSLD-full-database-JSON/{r.split(':', 1)[1]}.json"
                if r.startswith("dsld:") and n in names:
                    d = json.loads(z.read(n))
                    cap, full, _ = det5.parse_dsld_label(d)
                    o[r] = (det5.union_txkeys(cap, full), det5.gtins(d.get("upcSku")))
            return o

        fired = plant_controls(planted_units, ctx, prodk, dsld_only, hold_rid, hold_row, purged_rid)
        out["plant_control_inputs_found"] = {"hold_dsld": hold_rid is not None, "purged_in_giant": purged_rid is not None,
                                             "hold_open_row": hold_row is not None}
        os.remove(scratch)
        out["plant_control"] = fired
        out["plant_control_pass"] = all(v is True or v == "n/a" for v in fired.values())
        out["pass"] = out["pass"] and out["plant_control_pass"]
    tmp = a.out_json + ".tmp"
    with open(tmp, "w") as f:
        json.dump(out, f, sort_keys=True)
        f.write("\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, a.out_json)
    print(json.dumps({k: out[k] for k in ("counts", "n_units", "n_records_keyed", "n_addendum_drop_open_units", "pass")}
                     | {"plant_control": out.get("plant_control")}, sort_keys=True), flush=True)
    if not out["pass"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
