"""D011-41: TRAIN-only units (giant per-brand + forced TRAIN). Usage: build_train_units.py SPLIT_FAMILIES TRAIN_PILOT_ASSIGNED G2_RUNDIR BRAND_MAP_DIR OUTDIR"""
from __future__ import annotations

import collections
import hashlib
import hmac
import json
import os
import sys

H = os.path.expanduser("~/c27_data")
_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(_REPO, "src", "sampler"))

import build_bundle as BB  # noqa: E402
from brand_map import bhash  # noqa: E402

UNIT_HMAC_KEY = b"c27-brand-unit-v1"
CAP_OPEN_ROWS = 2000
MIN_RECORDS = 5


def dsld_record_h16(rid: str) -> str:
    n = rid.split(":", 1)[1]
    return hashlib.sha256(f"dsld:{int(n)}".encode()).hexdigest()[:16]


def load_touched_h16(c26bl_dir: str | None = None) -> set[str]:
    base = c26bl_dir or os.path.join(H, "c26bl")
    touched: set[str] = set()
    for fn in ("dsld_ids_c26_all.json", "dsld_ids_c26_hub.json", "dsld_ids_c26_main.json"):
        p = os.path.join(base, fn)
        if not os.path.isfile(p):
            continue
        for v in json.load(open(p)).get("id_hashes_by_pattern", {}).values():
            touched |= set(v)
    return touched


def unit_record_order(unit_id: str, record_ids: list[str]) -> list[str]:
    return sorted(
        record_ids,
        key=lambda rid: hmac.new(UNIT_HMAC_KEY, (unit_id + "\x1f" + rid).encode(), hashlib.sha256).digest(),
    )


def cap_open_tables(unit: dict, cap: int = CAP_OPEN_ROWS) -> None:
    if unit.get("source_type") != "open":
        return
    fid = unit["family_id"]
    for t, tab in enumerate(unit.get("tables") or []):
        rows = tab.get("rows") or []
        n = len(rows)
        if n <= cap:
            continue
        keep = sorted(
            sorted(range(n), key=lambda i: hashlib.sha256(f"c27-bb1:{fid}|{t}|{i}".encode()).digest())[:cap]
        )
        tab["rows"] = [rows[i] for i in keep]


def _trainside_families(fams: list[dict], tpa: dict) -> set[str]:
    t = {str(x) for x in tpa["TRAIN"]} | {str(x) for x in tpa.get("PILOT") or []}
    return {str(f["family_id"]) for f in fams if f.get("forced") == "TRAIN"} | t


def _is_purged(rid: str, touched: set[str]) -> bool:
    return rid.startswith("dsld:") and dsld_record_h16(rid) in touched


def _source_of(rid: str) -> str:
    if rid.startswith("dsld:"):
        return "dsld"
    if rid.startswith("fdc:"):
        return "fdc"
    return "open"


def build_units_from_inputs(
    *,
    fams: list[dict],
    tpa: dict,
    giant_id: str,
    primary_by_rid: dict[str, str | None],
    members: dict[str, list[str]],
    products: dict[str, dict],
    touched_h16: set[str],
    drop_products: set[str],
    excluded_families: set[str],
    drop_open_families: set[str],
    open_unit_builder=None,
) -> tuple[list[dict], dict]:
    """Pure builder (fixtures only). Returns (units, audit_counts_and_declared)."""
    declared: dict[str, collections.Counter] = {
        "families": collections.Counter(),
        "records": collections.Counter(),
    }
    trainside = _trainside_families(fams, tpa)
    fam_by_id = {str(f["family_id"]): f for f in fams}
    units: list[dict] = []
    emitted_rids: set[str] = set()
    purged_emitted = 0
    giant_before = collections.Counter()
    giant_after = collections.Counter()

    if giant_id in excluded_families:
        raise SystemExit("STOP giant_family_excluded")
    fam_h16: dict[str, list[str]] = collections.defaultdict(list)
    missing_products = 0
    brand_rec: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    giant_members = list(members.get(giant_id, []))
    for rid in giant_members:
        giant_before[_source_of(rid)] += 1
        if _is_purged(rid, touched_h16):
            declared["records"]["purged"] += 1
            continue
        if rid in drop_products:
            declared["records"]["drop_products"] += 1
            continue
        ph = primary_by_rid.get(rid)
        if ph is None:
            declared["records"]["no_brand"] += 1
            continue
        giant_after[_source_of(rid)] += 1

    by_brand_src: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    for rid in giant_members:
        if _is_purged(rid, touched_h16) or rid in drop_products:
            continue
        ph = primary_by_rid.get(rid)
        if ph is None:
            continue
        src = _source_of(rid)
        if src not in ("dsld", "fdc"):
            continue
        by_brand_src[(ph, src)].append(rid)

    for (ph, src), rids in sorted(by_brand_src.items()):
        unit_id = f"{giant_id}#b{ph}#{src}"
        ordered = unit_record_order(unit_id, rids)
        brand_rec["before_min5"][src] += len(ordered)
        brand_rec["brands_before_min5"][src] += 1
        if len(ordered) < MIN_RECORDS:
            declared["families"]["brand_lt5"] += 1
            declared["records"]["brand_lt5"] += len(ordered)
            continue
        miss = [r for r in ordered if r not in products]
        if miss:
            missing_products += len(miss)
            continue
        prods = [products[r] for r in ordered]
        unit = {
            "family_id": unit_id,
            "parent_family_id": giant_id,
            "cap_group": f"{giant_id}#b{ph}",
            "unit_kind": "giant_brand",
            "source_type": src,
            "products": prods,
            "record_ids": ordered,
        }
        if not BB.feasible(unit):
            declared["families"]["brand_fe1_infeasible"] += 1
            declared["records"]["brand_fe1_infeasible"] += len(ordered)
            continue
        brand_rec["emitted"][src] += len(ordered)
        brand_rec["units_emitted"][src] += 1
        for r in ordered:
            if _is_purged(r, touched_h16):
                purged_emitted += 1
            emitted_rids.add(r)
        units.append(unit)

    forced_train = [
        f
        for f in fams
        if f.get("forced") == "TRAIN"
        and str(f["family_id"]) != giant_id
        and not f.get("forced_reason")
        and str(f["family_id"]) not in excluded_families
    ]
    for f in sorted(forced_train, key=lambda x: str(x["family_id"])):
        fid = str(f["family_id"])
        st = f.get("source_type")
        mem = sorted(set(members.get(fid, [])))
        h16 = hashlib.sha256(fid.encode()).hexdigest()[:16]
        if len(mem) < MIN_RECORDS:
            declared["families"]["lt5_records"] += 1
            fam_h16["lt5_records"].append(h16)
            continue
        if fid in drop_open_families:
            declared["families"]["in_drop_open_families"] += 1
            fam_h16["in_drop_open_families"].append(h16)
            continue
        if st == "open":
            if open_unit_builder is None:
                declared["families"]["open_builder_missing"] += 1
                fam_h16["open_builder_missing"].append(h16)
                continue
            unit = open_unit_builder(fid, mem)
            if unit is None:
                declared["families"]["forced_fe1_infeasible"] += 1
                fam_h16["forced_fe1_infeasible"].append(h16)
                continue
            cap_open_tables(unit)
            unit["unit_kind"] = "forced"
            unit["parent_family_id"] = fid
            unit["cap_group"] = fid
            unit["record_ids"] = list(mem)
            if not BB.feasible(unit):
                declared["families"]["forced_fe1_infeasible"] += 1
                fam_h16["forced_fe1_infeasible"].append(h16)
                continue
            units.append(unit)
            emitted_rids.update(mem)
        else:
            kept = []
            for rid in mem:
                if _is_purged(rid, touched_h16):
                    declared["records"]["purged_forced"] += 1
                    continue
                if rid in drop_products:
                    continue
                kept.append(rid)
            if len(kept) < MIN_RECORDS:
                declared["families"]["touched_lt5_after_purge"] += 1
                fam_h16["touched_lt5_after_purge"].append(h16)
                continue
            miss = [r for r in kept if r not in products]
            if miss:
                missing_products += len(miss)
                continue
            prods = [products[r] for r in kept]
            unit = {
                "family_id": fid,
                "parent_family_id": fid,
                "cap_group": fid,
                "unit_kind": "forced",
                "source_type": st,
                "products": prods,
                "record_ids": kept,
            }
            if not BB.feasible(unit):
                declared["families"]["forced_fe1_infeasible"] += 1
                fam_h16["forced_fe1_infeasible"].append(h16)
                continue
            for r in kept:
                if _is_purged(r, touched_h16):
                    purged_emitted += 1
                emitted_rids.add(r)
            units.append(unit)

    for f in fams:
        if f.get("forced_reason") == "infeasible" and f.get("forced") == "TRAIN":
            declared["families"]["fe1_infeasible"] += 1
            fam_h16["fe1_infeasible"].append(hashlib.sha256(str(f["family_id"]).encode()).hexdigest()[:16])

    units.sort(key=lambda u: u["family_id"])
    audit = {
        "declared": {k: dict(v) for k, v in declared.items()},
        "giant_records_before": dict(giant_before),
        "giant_records_after": dict(giant_after),
        "purged_emitted": purged_emitted,
        "missing_products": missing_products,
        "brand_records": {k: dict(v) for k, v in brand_rec.items()},
        "declared_family_h16": {k: sorted(v) for k, v in fam_h16.items()},
        "emitted_record_ids": emitted_rids,
    }
    n_g = len(giant_members)
    accounted = sum(declared["records"][k] for k in ("purged", "drop_products", "no_brand", "brand_lt5", "brand_fe1_infeasible"))
    accounted += sum(brand_rec["emitted"].values()) + sum(1 for r in giant_members if _source_of(r) == "open")
    audit["giant_partition_ok"] = accounted == n_g and missing_products == 0
    return units, audit


def _file_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _atomic_json(path: str, obj: dict, mode: int = 0o600) -> None:
    tmp = path + ".tmp"
    body = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    with open(tmp, "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.chmod(path, mode)


def _load_g2_exclusion():
    path = os.environ.get("C27_G2_EXCLUDE", "").strip()
    sha_env = os.environ.get("C27_G2_EXCLUDE_SHA256", "").strip()
    if not path and not sha_env:
        return None, None
    if bool(path) != bool(sha_env):
        print("REFUSE: C27_G2_EXCLUDE and C27_G2_EXCLUDE_SHA256 must both be set or both unset", file=sys.stderr)
        sys.exit(2)
    if not os.path.isfile(path):
        print("REFUSE: C27_G2_EXCLUDE file missing", file=sys.stderr)
        sys.exit(2)
    raw = open(path, "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != sha_env:
        print("REFUSE: C27_G2_EXCLUDE sha256 mismatch", file=sys.stderr)
        sys.exit(2)
    obj = json.loads(raw.decode("utf-8"))
    fams = obj.get("families")
    if not isinstance(fams, list) or not fams:
        print("REFUSE: C27_G2_EXCLUDE families invalid", file=sys.stderr)
        sys.exit(2)
    return {str(x) for x in fams}, got


def main(sf_path: str, tpa_path: str, g2_rundir: str, brand_map_dir: str, outdir: str) -> None:
    if os.environ.get("C27_PREP") != "det":
        print("REFUSE: C27_PREP=det required", file=sys.stderr)
        sys.exit(2)
    if os.path.isdir(outdir) and os.listdir(outdir):
        print("REFUSE: OUTDIR not empty", file=sys.stderr)
        sys.exit(2)
    os.makedirs(outdir, mode=0o700, exist_ok=True)

    fams = json.load(open(sf_path))["families"]
    tpa = json.load(open(tpa_path))
    bm = json.load(open(os.path.join(brand_map_dir, "brand_map.json")))
    giant_id = str(bm["giant_family_id"])
    primary_by_rid = {str(k): v for k, v in bm["primary"].items()}

    filt = json.load(open(os.path.join(g2_rundir, "trainside_filter.json")))
    drop_products = set(map(str, filt.get("drop_products") or []))
    drop_open = set(map(str, filt.get("drop_open_families") or []))

    exc_fams, exclusion_sha = _load_g2_exclusion()
    excluded = exc_fams or set()

    touched = load_touched_h16()

    import pandas as pd

    members: dict[str, list[str]] = collections.defaultdict(list)
    for p in (
        f"{H}/fam/union/families_union_open.parquet",
        f"{H}/fam/union/families_union_dsld_fdc.parquet",
        f"{H}/fam/w2/families_w2.parquet",
    ):
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            members[fid].append(rid)
    for fid in members:
        members[fid] = sorted(set(members[fid]))

    # Product load (same as build_bundle.main for needed ids)
    want_forced = {
        str(f["family_id"])
        for f in fams
        if f.get("forced") == "TRAIN" and str(f["family_id"]) != giant_id and not f.get("forced_reason")
    }
    need = set()
    for fid in want_forced | {giant_id}:
        for r in members.get(fid, []):
            if r.startswith(("dsld:", "fdc:")):
                need.add(r)
    products = {}
    import zipfile

    need_dsld = {r.split(":", 1)[1] for r in need if r.startswith("dsld:")}
    need_fdc = {r.split(":", 1)[1] for r in need if r.startswith("fdc:")}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip")
    znames = set(z.namelist())
    for i in need_dsld:
        if f"DSLD-full-database-JSON/{i}.json" not in znames:
            continue
        d = json.loads(z.read(f"DSLD-full-database-JSON/{i}.json"))
        products["dsld:" + i] = BB.build_dsld_product(d)
    if need_fdc:
        import ijson

        z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
        with z2.open(z2.namelist()[0]) as fh:
            for it in ijson.items(fh, "BrandedFoods.item"):
                k = str(it.get("fdcId"))
                if k in need_fdc:
                    products["fdc:" + k] = BB.build_fdc_product(it)

    P = BB.open_paths()
    prep_fn = BB._prep_fn or BB.prep_table
    stats = collections.Counter()

    def open_unit_builder(fid, mem):
        tabs = []
        for rid in mem:
            pth = P.get(rid) or P.get(str(rid).casefold())
            if not pth or not pth[0].exists():
                stats["open_missing_file"] += 1
                continue
            try:
                h, r = BB.read_w2(pth[0]) if pth[1] == "w2" else BB.read_table(pth[0])
            except Exception:
                try:
                    h, r = BB.read_fallback(pth[0])
                except Exception:
                    stats["open_read_error"] += 1
                    continue
            t = prep_fn(h, r, stats)
            if t:
                tabs.append({"cols": t[0], "rows": t[1]})
        if not tabs:
            return None
        return {"family_id": fid, "source_type": "open", "tables": tabs}

    units, audit = build_units_from_inputs(
        fams=fams,
        tpa=tpa,
        giant_id=giant_id,
        primary_by_rid=primary_by_rid,
        members=members,
        products=products,
        touched_h16=touched,
        drop_products=drop_products,
        excluded_families=excluded,
        drop_open_families=drop_open,
        open_unit_builder=open_unit_builder,
    )

    units_path = os.path.join(outdir, "units_train.jsonl")
    with open(units_path, "w") as fo:
        for u in units:
            fo.write(json.dumps(u, ensure_ascii=False, separators=(",", ":")) + "\n")
    os.chmod(units_path, 0o600)
    units_sha = _file_sha256(units_path)

    n_by_kind = collections.Counter()
    n_rec_by_src = collections.Counter()
    for u in units:
        n_by_kind[f"{u.get('unit_kind')}|{u.get('source_type')}"] += 1
        for r in u.get("record_ids") or []:
            n_rec_by_src[_source_of(r)] += 1

    prep_sha = _file_sha256(BB._prep_code_path)
    det = {
        "kind": "UNITS_TRAIN_DET",
        "giant_family_id": giant_id,
        "units_train_sha256": units_sha,
        "n_units": dict(n_by_kind),
        "records_by_source": dict(n_rec_by_src),
        "code_sha256": {
            "build_train_units": _file_sha256(__file__),
            "build_bundle": _file_sha256(BB.__file__),
            "prep": prep_sha,
            "brand_map": _file_sha256(os.path.join(os.path.dirname(__file__), "brand_map.py")),
        },
        "split_families_sha256": _file_sha256(sf_path),
        "tpa_sha256": _file_sha256(tpa_path),
        "trainside_filter_sha256": _file_sha256(os.path.join(g2_rundir, "trainside_filter.json")),
        "brand_map_sha256": _file_sha256(os.path.join(brand_map_dir, "brand_map.json")),
        "exclusion_sha256": exclusion_sha,
        "frozen_rules": {"min_records": MIN_RECORDS, "cap_per_brand": 12, "max_brand_share": 0.01},
        "declared": audit["declared"],
        "giant_records_before_exclusion": audit["giant_records_before"],
        "giant_records_after_exclusion": audit["giant_records_after"],
        "purged_emitted": audit["purged_emitted"],
        "missing_products": audit["missing_products"],
        "brand_records": audit["brand_records"],
        "declared_family_h16": audit["declared_family_h16"],
        "giant_partition_ok": audit["giant_partition_ok"],
        "n_brands_primary": len({v for v in primary_by_rid.values() if v}),
        "open_build_stats": dict(stats),
    }
    _atomic_json(os.path.join(outdir, "UNITS_TRAIN_DET.json"), det)
    if audit["purged_emitted"] != 0 or audit["missing_products"] or not audit["giant_partition_ok"]:
        print("STOP purged_emitted/missing_products/partition", file=sys.stderr)
        sys.exit(3)
    print(json.dumps({"n_units": dict(n_by_kind), "records_by_source": dict(n_rec_by_src), "declared": audit["declared"],
                      "brand_records": audit["brand_records"], "giant_before": audit["giant_records_before"]}, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        print(
            "usage: build_train_units.py SPLIT_FAMILIES TRAIN_PILOT_ASSIGNED G2_RUNDIR BRAND_MAP_DIR OUTDIR",
            file=sys.stderr,
        )
        sys.exit(2)
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
