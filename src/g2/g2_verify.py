"""D011-1 G2 second pass, independent of g2_det2.py (fix for hunt H2). Separate process; reads only files on disk.
Own code for: side assignment, cell normalisation, row/ingredient/GTIN keys (JSON + sha1, a different serialisation and hash).
Shared with det2 (disclosed common mode): the raw table readers in build_bundle and the label/ingredient parsers in c27.parse.
It applies trainside_filter.json from disk and counts TRAINSIDE rows/products that still share an (independently computed) HOLD key.
Filter membership of a row is looked up with det2's row key, which tests the filter, not det2's key equality.
Usage: g2_verify.py split_families.json train_pilot_assigned.json G2DIR  -> G2DIR/g2_verify_result.json (counts only)"""
import os, sys, json, hashlib, collections, zipfile, re, unicodedata
from multiprocessing import Pool
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_bundle as BB
from c27.parse import parse_dsld_label, parse_fdc_ingredients
H = os.path.expanduser("~/c27_data")
EMPTY = frozenset(["", "?", "-", "n/a", "na", "nan", "none", "null"])
def canon_cell(x):
    t = " ".join(unicodedata.normalize("NFKC", "%s" % x).split()).strip("\"'").strip().casefold()
    try:
        if re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?", t):
            f = float(t)
            if f == int(f) and abs(f) < 1e15: return str(int(f))
            return repr(f)
    except (ValueError, OverflowError): pass
    return t
def key(kind, items): return hashlib.sha1(json.dumps([kind, items], ensure_ascii=False).encode()).digest()
def vrow(row):
    c = [canon_cell(x) for x in row if x is not None]; c = sorted(v for v in c if v not in EMPTY)
    return key("r", c) if len(c) >= 3 else None
def vtx(items):
    s = sorted(set(canon_cell(x) for x in items) - EMPTY)
    return key("t", s) if len(s) >= 3 else None
def vgtin(x):
    d = "".join(ch for ch in str(x or "") if ch.isdigit()).lstrip("0"); out = set()
    if len(d) >= 7: out.add(d)
    if len(d) == 14:
        e = d[1:].lstrip("0")
        if len(e) >= 7: out.add(e)
    return out
_PM = None
def pmap():
    P = collections.defaultdict(list)
    for k, v in BB.open_paths().items(): P[str(k).lower()].append(v)
    m = json.load(open(f"{H}/raw/open/acquisition_manifest.json")); m = m["records"] if isinstance(m, dict) else m
    for r in m:
        v = (BB.Path(f"{H}/raw/open") / r["path"], "w1")
        if v not in P[str(r["record_id"]).lower()]: P[str(r["record_id"]).lower()].append(v)
    return P
def tables(rid):
    global _PM
    if _PM is None: _PM = pmap()
    out = []
    for p in _PM.get(str(rid).lower(), []):
        if not p[0].exists(): continue
        for f in (BB.read_w2, BB.read_table, BB.read_fallback):
            try:
                h, r = f(p[0])
                if r: out.append((h, r))
            except Exception: pass
    return out
def hold_open(rid):
    ks = set()
    for h, r in tables(rid):
        ks |= {k for k in map(vrow, r) if k}
        try: pt = BB.prep_table(h, r, collections.Counter())
        except Exception: pt = None
        if pt: ks |= {k for k in map(vrow, pt[1]) if k}
    return ks
def train_open(args):
    rid, HK, dropped_keys, table_dropped = args
    import g2_det2 as G
    if table_dropped: return 0, 0
    bad = 0; n = 0
    for h, r in tables(rid):
        rows = list(r)
        try:
            pt = BB.prep_table(h, r, collections.Counter())
            if pt: rows += list(pt[1])
        except Exception: pass
        for row in rows:
            k = vrow(row); n += 1
            if k and k in HK:
                dk = G.rowkeys([row])[0]
                if not (dk & dropped_keys): bad += 1
    return bad, n
_HK = None
def _init(hk): global _HK; _HK = hk
def train_open_w(a): rid, dk, td = a; return train_open((rid, _HK, dk, td))
def main(sf, tp, g2):
    import pandas as pd
    fams = json.load(open(sf))["families"]; tpa = json.load(open(tp)); flt = json.load(open(f"{g2}/trainside_filter.json"))
    fid = lambda f: "%s" % f["family_id"]
    T = set(map(str, tpa["TRAIN"])).union(map(str, tpa["PILOT"])).union(fid(f) for f in fams if f["forced"] == "TRAIN")
    Hs = set(fid(f) for f in fams if f["forced"] is None) - T
    src = {fid(f): f["source_type"] for f in fams}
    C = collections.Counter(); C["v_hold_families"] = len(Hs); C["v_trainside_families"] = len(T)
    side = collections.defaultdict(set)
    for p in ("fam/union/families_union_open.parquet", "fam/union/families_union_dsld_fdc.parquet", "fam/w2/families_w2.parquet"):
        d = pd.read_parquet(f"{H}/{p}", columns=["record_id", "family_id"])
        for r, f in zip(map(str, d.record_id), map(str, d.family_id)):
            if f in Hs: side[r].add(("H", src[f]))
            elif f in T: side[r].add(("T", src[f]))
    C["VERIFY_record_in_both_sides"] = sum(len({s for s, _ in v}) > 1 for v in side.values())
    hopen = sorted(r for r, v in side.items() if ("H", "open") in v); topen = sorted(r for r, v in side.items() if ("T", "open") in v)
    with Pool(64) as pool: HK = set().union(*pool.map(hold_open, hopen, chunksize=1)) if hopen else set()
    C["v_hold_open_rowkeys"] = len(HK)
    dropped_tabs = set(map(str, flt["drop_open_tables"])); drk = flt["drop_open_rowkeys"]
    args = [(r, {bytes.fromhex(x) for x in drk.get(r, [])}, r in dropped_tabs) for r in topen]
    with Pool(64, initializer=_init, initargs=(HK,)) as pool: out = pool.map(train_open_w, args, chunksize=4)
    C["VERIFY_shared_rows_after"] = sum(b for b, _ in out); C["v_trainside_open_rows_checked"] = sum(n for _, n in out)
    prods = {r: v for r, v in side.items() if any(s != "open" for _, s in v)}
    keys = {}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip"); names = set(z.namelist())
    for r in prods:
        if r.startswith("dsld:") and f"DSLD-full-database-JSON/{r[5:]}.json" in names:
            d = json.loads(z.read(f"DSLD-full-database-JSON/{r[5:]}.json")); cap, full, _ = parse_dsld_label(d)
            keys[r] = ({k for k in (vtx(cap), vtx(full)) if k}, vgtin(d.get("upcSku")))
    import ijson
    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:%s" % it.get("fdcId")
            if r in prods: cap, full, _ = parse_fdc_ingredients(it.get("ingredients")); keys[r] = ({k for k in (vtx(cap), vtx(full)) if k}, vgtin(it.get("gtinUpc")))
    HT, HG = set(), set()
    for r, v in prods.items():
        if any(s == "H" for s, _ in v):
            if r not in keys: C["VERIFY_hold_product_unkeyed"] += 1; continue
            HT |= keys[r][0]; HG |= keys[r][1]
    dp = set(map(str, flt["drop_products"]))
    for r, v in prods.items():
        if any(s == "H" for s, _ in v) or r in dp: continue
        if r not in keys: C["VERIFY_trainside_product_unkeyed_kept"] += 1; continue
        C["VERIFY_shared_tx_after"] += bool(keys[r][0] & HT); C["VERIFY_shared_gtin_after"] += bool(keys[r][1] & HG)
    C["v_trainside_products_kept"] = sum(1 for r, v in prods.items() if not any(s == "H" for s, _ in v) and r not in dp)
    C["G2_VERIFY_ZERO"] = int(all(v == 0 for k, v in C.items() if k.startswith("VERIFY_")))
    res = {"version": "g2_verify_v1", "counts": dict(sorted(C.items())), "filter_sha256": hashlib.sha256(open(f"{g2}/trainside_filter.json", "rb").read()).hexdigest()}
    json.dump(res, open(f"{g2}/g2_verify_result.json", "w"), indent=1, sort_keys=True); print(json.dumps(res, sort_keys=True), flush=True)
if __name__ == "__main__": main(sys.argv[1], sys.argv[2], sys.argv[3])
