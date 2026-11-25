"""D011-41: primary-brand map for the union giant (counts only on stdout). Usage: brand_map.py SPLIT_FAMILIES TRAIN_PILOT_ASSIGNED OUTDIR"""
from __future__ import annotations

import hashlib
import json
import os
import sys

BRAND_V1_PREFIX = "c27-brand-v1\x1f"
EXPECTED_N_BRANDS = 22548


def bhash(k: str) -> str:
    return hashlib.sha256((BRAND_V1_PREFIX + k).encode()).hexdigest()[:16]


def _brand_sub_keys(record) -> set[str]:
    out: set[str] = set()
    for part in (getattr(record, "brand", None) or [], getattr(record, "sub", None) or []):
        for k in part:
            if k is not None and str(k):
                out.add(str(k))
    return out


def primary_h16(record) -> str | None:
    brand = getattr(record, "brand", None) or []
    if not brand:
        return None
    return bhash(str(brand[0]))


def hold_brand_key_set(hold_records) -> set[str]:
    keys: set[str] = set()
    for r in hold_records:
        for k in _brand_sub_keys(r):
            keys.add(bhash(k))
    return keys


def compute_counts(giant_recs, hold_recs) -> dict:
    """Pure counts from giant-side and HOLD-side records (objects with brand/sub attrs)."""
    primary: dict[str, str | None] = {}
    raw_to_h16: dict[str, str] = {}
    giant_any_keys: set[str] = set()
    for r in giant_recs:
        rid = str(getattr(r, "record_id", r))
        ph = primary_h16(r)
        primary[rid] = ph
        for k in _brand_sub_keys(r):
            h = bhash(k)
            giant_any_keys.add(h)
            raw_to_h16.setdefault(k, h)

    hold_keys = hold_brand_key_set(hold_recs)
    n_brands = len({h for h in primary.values() if h is not None})
    no_brand = sum(1 for h in primary.values() if h is None)
    h16_to_raw: dict[str, set[str]] = {}
    for raw, h in raw_to_h16.items():
        h16_to_raw.setdefault(h, set()).add(raw)
    brand_h16_collisions = sum(len(v) - 1 for v in h16_to_raw.values() if len(v) > 1)
    giant_primary_h = {h for h in primary.values() if h is not None}
    return {
        "giant_records": len(primary),
        "n_brands": n_brands,
        "no_brand": no_brand,
        "brand_h16_collisions": brand_h16_collisions,
        "giant_primary_in_hold_keys": len(giant_primary_h & hold_keys),
        "giant_anykey_in_hold_keys": len(giant_any_keys & hold_keys),
        "primary": primary,
    }


def _file_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _atomic_json(path: str, obj: dict, mode: int = 0o600) -> None:
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, mode=0o700, exist_ok=True)
    tmp = path + ".tmp"
    body = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    with open(tmp, "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.chmod(path, mode)


def _hold_side_families(sf_path: str, tpa_path: str) -> set[str]:
    fams = json.load(open(sf_path))["families"]
    tpa = json.load(open(tpa_path))
    t_side = {str(x) for x in tpa["TRAIN"]} | {str(x) for x in tpa["PILOT"]}
    hold: set[str] = set()
    for f in fams:
        fid = str(f["family_id"])
        if f.get("forced") is None and fid not in t_side:
            hold.add(fid)
    return hold


def _giant_family_id(union_parquet: str) -> str:
    import pyarrow.parquet as pq

    u = pq.read_table(union_parquet).to_pandas()
    g = u[u.giant]
    return str(g.family_id.value_counts().index[0])


def main(sf_path: str, tpa_path: str, outdir: str) -> None:
    sys.path.insert(0, os.path.expanduser("~/c27_ops/famV_run/src"))
    from families.dsld_fdc_v import raw_io
    from families.dsld_fdc_v.graph import record_id as graph_record_id

    workers = int(os.environ.get("C27_BM_WORKERS", "4"))
    raw = os.path.expanduser("~/c27_data/raw")
    d, _ = raw_io.read_dsld(raw_io.find_archive(raw, raw_io.DSLD_ARCHIVE, "DSLD*.zip"), workers=workers)
    f, _ = raw_io.read_fdc(raw_io.find_archive(raw, raw_io.FDC_ARCHIVE, "FoodData_Central_branded*.zip"), workers=workers)
    by_id = {graph_record_id(r): r for r in d + f}

    import pyarrow.parquet as pq

    union_p = os.path.expanduser("~/c27_data/fam/union/families_union_dsld_fdc.parquet")
    giant_fid = _giant_family_id(union_p)
    u = pq.read_table(union_p, columns=["record_id", "family_id"]).to_pandas()
    from types import SimpleNamespace

    def _wrap(rid):
        r = by_id[rid]
        return SimpleNamespace(record_id=rid, brand=list(getattr(r, "brand", None) or []), sub=list(getattr(r, "sub", None) or []))

    g_ids = [str(r) for r in u[u.family_id == giant_fid].record_id]
    giant_recs = [_wrap(r) for r in g_ids if r in by_id]
    hold_fids = _hold_side_families(sf_path, tpa_path)
    hold_recs = [_wrap(str(r)) for r in u[u.family_id.isin(hold_fids)].record_id if str(r) in by_id]

    stats = compute_counts(giant_recs, hold_recs)
    primary = stats.pop("primary")
    os.makedirs(outdir, mode=0o700, exist_ok=True)
    inputs_sha = {
        "split_families": _file_sha256(sf_path),
        "train_pilot_assigned": _file_sha256(tpa_path),
        "families_union_dsld_fdc": _file_sha256(union_p),
    }
    payload = {
        "kind": "C27_BRAND_MAP",
        "giant_family_id": giant_fid,
        "primary": primary,
        "code_sha256": _file_sha256(__file__),
        "inputs_sha256": inputs_sha,
    }
    _atomic_json(os.path.join(outdir, "brand_map.json"), payload)

    count_out = {k: stats[k] for k in stats}
    count_out["giant_members"] = len(g_ids)
    count_out["giant_members_unresolved"] = len(g_ids) - len(giant_recs)
    _atomic_json(os.path.join(outdir, "brand_map_counts.json"), count_out)

    stop = False
    # brand_dist.py (source of the pre-registered 22,548) counted the "<none>" bucket as one brand.
    count_out["n_brands_incl_none_bucket"] = count_out["n_brands"] + (1 if count_out["no_brand"] else 0)
    if count_out["n_brands_incl_none_bucket"] != EXPECTED_N_BRANDS or count_out["giant_members_unresolved"] or count_out["brand_h16_collisions"]:
        stop = True
        _atomic_json(os.path.join(outdir, "STOP"), {"reason": "n_brands/unresolved/collision"})
    if count_out["giant_primary_in_hold_keys"] > 0:
        stop = True
        _atomic_json(os.path.join(outdir, "STOP"), {"reason": "brand_chaining"})
    if stop:
        sys.exit(3)
    print(json.dumps(count_out, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("usage: brand_map.py SPLIT_FAMILIES TRAIN_PILOT_ASSIGNED OUTDIR", file=sys.stderr)
        sys.exit(2)
    main(sys.argv[1], sys.argv[2], sys.argv[3])
