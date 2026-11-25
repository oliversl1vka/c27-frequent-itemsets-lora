"""D011-1 G2 second pass v2, independent of g2_det3.py (hunt-2 V2/V3/V4/V10). Separate process; reads files on disk only; imports nothing
from g2_det*. Own: side assignment, path map (lower+casefold), cell canonicaliser (float/int based), row/table/ingredient/GTIN keys
(JSON + sha1). Shared with det3 (disclosed common mode): build_bundle readers + prep (via units.jsonl) and c27.parse parsers.
Counts on the FILTERED TRAIN-side (family-level open filter, product-level filter):
  VERIFY_shared_rows_after, VERIFY_shared_table_after, VERIFY_shared_tx_after, VERIFY_shared_gtin_after,
  VERIFY_hold_open_unread, VERIFY_family_neither_side, VERIFY_record_in_both_sides, VERIFY_hold_product_unkeyed,
  VERIFY_trainside_product_unkeyed_kept, VERIFY_trainside_open_unread_kept, VERIFY_nonce_mismatch.
Exit 1 unless all are 0. Usage: g2_verify2.py split_families.json train_pilot_assigned.json units.jsonl RUNDIR"""
import os, sys, json, hashlib, collections, zipfile, re, unicodedata, glob
from pathlib import Path
from multiprocessing import Pool
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
import build_bundle as BB
from c27.parse import parse_dsld_label, parse_fdc_ingredients
H = os.path.expanduser("~/c27_data")
EMPTY = frozenset(["", "?", "-", "n/a", "na", "nan", "none", "null"])
def canon_cell(x):
    t = " ".join(unicodedata.normalize("NFKC", "%s" % x).split()).strip("\"'").strip().casefold()
    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", t): t = t.replace(",", "")
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?", t):
        try:
            f = float(t)
            if f == int(f) and abs(f) < 1e15: return str(int(f))
            return repr(f)
        except (ValueError, OverflowError): pass
    return t
from canon_memo import memo_canon
canon_cell = memo_canon(canon_cell)
def key(kind, items): return hashlib.sha1(json.dumps([kind, items], ensure_ascii=False).encode()).digest()
def vrow(row):
    c = sorted(v for v in (canon_cell(x) for x in row if x is not None) if v not in EMPTY)
    return key("r", c) if len(c) >= 3 else None
def vtables(rows):
    R = [["" if x is None else canon_cell(x) for x in r] for r in rows]
    w = max((len(r) for r in R), default=0)
    if len(R) < 3 or w < 2: return set()
    a = key("T", sorted(json.dumps(sorted(r)) for r in R))
    b = key("C", sorted(json.dumps(sorted(r[j] if j < len(r) else "" for r in R)) for j in range(w)))
    return {a, b}
def vtx(items):
    s = sorted(set(canon_cell(x) for x in items) - EMPTY)
    return key("t", s) if len(s) >= 3 else None
def vgtin(x):
    d = "".join(ch for ch in str(x or "") if ch.isdigit()).lstrip("0"); out = set()
    if len(d) >= 7: out.add(d)
    if len(d) == 14 and len(d[1:].lstrip("0")) >= 7: out.add(d[1:].lstrip("0"))
    return out
_PM = None
def pmap():
    P = collections.defaultdict(set)
    m = json.load(open(f"{H}/raw/open/acquisition_manifest.json")); m = m["records"] if isinstance(m, dict) else m
    for r in m: P[str(r["record_id"]).casefold()].add((f"{H}/raw/open/" + r["path"], "w1"))
    for c in json.load(open(f"{H}/raw_b/open/open_manifest.json"))["candidates"]:
        for f in c.get("files") or []:
            if f.get("role") == "data" and f.get("status") == "ok": P[str(c["record_id"]).casefold()].add((f"{H}/raw_b/open/" + f["path"], "w1b"))
    for mf in glob.glob(f"{H}/raw_w2/manifest_*.json"):
        m2 = json.load(open(mf)); m2 = m2.get("records", list(m2.values()) if all(isinstance(v, dict) for v in m2.values()) else []) if isinstance(m2, dict) else m2
        for r in m2:
            if isinstance(r, dict) and r.get("path"): P[str(r["record_id"]).casefold()].add((f"{H}/raw_w2/" + r["path"], "w2"))
    return P
def scan(rid):
    global _PM
    if _PM is None: _PM = pmap()
    rows, tabs, ok = set(), set(), 0
    for p, _ in sorted(_PM.get(str(rid).casefold(), ())):
        if not os.path.exists(p): continue
        for f in (BB.read_table, BB.read_w2, BB.read_fallback):
            try: h, r = f(Path(p))
            except Exception: continue
            if not r: continue
            ok += 1; rows |= {k for k in map(vrow, r) if k}; tabs |= vtables(r)
    return str(rid), rows, tabs, ok
def main(sf, tp, up, rd):
    det = json.load(open(f"{rd}/g2_det_result.json")); flt = json.load(open(f"{rd}/trainside_filter.json"))
    C = collections.Counter({k: 0 for k in ["VERIFY_shared_rows_after", "VERIFY_shared_table_after", "VERIFY_shared_tx_after", "VERIFY_shared_gtin_after",
        "VERIFY_hold_open_unread", "VERIFY_family_neither_side", "VERIFY_record_in_both_sides", "VERIFY_hold_product_unkeyed",
        "VERIFY_trainside_product_unkeyed_kept", "VERIFY_trainside_open_unread_kept", "VERIFY_nonce_mismatch"]})
    C["VERIFY_nonce_mismatch"] = int(det.get("nonce") != flt.get("nonce") or det.get("filter_sha256") != hashlib.sha256(open(f"{rd}/trainside_filter.json", "rb").read()).hexdigest())
    import pandas as pd
    fams = json.load(open(sf))["families"]; tpa = json.load(open(tp))
    T = set(map(str, tpa["TRAIN"])) | set(map(str, tpa["PILOT"])) | {"%s" % f["family_id"] for f in fams if f["forced"] == "TRAIN"}
    Hs = {"%s" % f["family_id"] for f in fams if f["forced"] is None} - T
    src = {"%s" % f["family_id"]: f["source_type"] for f in fams}
    C["VERIFY_family_neither_side"] = len(set(src) - T - Hs)
    fam_of = {}; side = collections.defaultdict(set)
    for p in ("fam/union/families_union_open.parquet", "fam/union/families_union_dsld_fdc.parquet", "fam/w2/families_w2.parquet"):
        d = pd.read_parquet(f"{H}/{p}", columns=["record_id", "family_id"])
        for r, f in zip(map(str, d.record_id), map(str, d.family_id)):
            if f in Hs or f in T: side[r].add("H" if f in Hs else "T"); fam_of.setdefault(r, f)
    C["VERIFY_record_in_both_sides"] = sum(len(v) > 1 for v in side.values())
    dropF = set(map(str, flt["drop_open_families"])); dropP = set(map(str, flt["drop_products"]))
    orecs = sorted(r for r in side if src[fam_of[r]] == "open")
    with Pool(64) as pool: res = pool.map(scan, orecs, chunksize=1)
    HK, HT = set(), set(); TK = collections.defaultdict(set); TTb = collections.defaultdict(set)
    for rid, rows, tabs, ok in res:
        f = fam_of[rid]
        if f in Hs:
            if not ok: C["VERIFY_hold_open_unread"] += 1
            HK |= rows; HT |= tabs
        elif f not in dropF:
            if not ok: C["VERIFY_trainside_open_unread_kept"] += 1
            TK[f] |= rows; TTb[f] |= tabs
    with open(up) as fh:
        for line in fh:
            u = json.loads(line); f = str(u["family_id"])
            if u["source_type"] != "open": continue
            for t in u.get("tables", []):
                ks = {k for k in map(vrow, t["rows"]) if k}; ts = vtables(t["rows"])
                if f in Hs: HK |= ks; HT |= ts
                elif f in T and f not in dropF: TK[f] |= ks; TTb[f] |= ts
    C["v_hold_open_rowkeys"] = len(HK); C["v_trainside_open_families_kept"] = len(TK)
    C["VERIFY_shared_rows_after"] = sum(len(v & HK) for v in TK.values()); C["VERIFY_shared_table_after"] = sum(bool(v & HT) for v in TTb.values())
    prods = {r for r in side if src[fam_of[r]] != "open"}; keys = {}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip"); names = set(z.namelist())
    for r in prods:
        n = f"DSLD-full-database-JSON/{r[5:]}.json"
        if r.startswith("dsld:") and n in names:
            d = json.loads(z.read(n)); cap, full, _ = parse_dsld_label(d); keys[r] = ({k for k in (vtx(cap), vtx(full)) if k}, vgtin(d.get("upcSku")))
    import ijson
    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:%s" % it.get("fdcId")
            if r in prods: cap, full, _ = parse_fdc_ingredients(it.get("ingredients")); keys[r] = ({k for k in (vtx(cap), vtx(full)) if k}, vgtin(it.get("gtinUpc")))
    HTx, HG = set(), set()
    for r in prods:
        if "H" in side[r]:
            if r not in keys: C["VERIFY_hold_product_unkeyed"] += 1; continue
            HTx |= keys[r][0]; HG |= keys[r][1]
    for r in prods:
        if "H" in side[r] or r in dropP: continue
        if r not in keys: C["VERIFY_trainside_product_unkeyed_kept"] += 1; continue
        C["VERIFY_shared_tx_after"] += bool(keys[r][0] & HTx); C["VERIFY_shared_gtin_after"] += bool(keys[r][1] & HG)
    C["G2_VERIFY_ZERO"] = int(all(v == 0 for k, v in C.items() if k.startswith("VERIFY_")))
    res = {"version": "g2_verify2", "nonce": flt.get("nonce"), "counts": dict(sorted(C.items())), "filter_sha256": det.get("filter_sha256")}
    tmp = f"{rd}/g2_verify_result.json.tmp"
    with open(tmp, "w") as f: json.dump(res, f, indent=1, sort_keys=True); f.flush(); os.fsync(f.fileno())
    os.chmod(tmp, 0o600); os.replace(tmp, f"{rd}/g2_verify_result.json"); print(json.dumps(res, sort_keys=True), flush=True)
    sys.exit(0 if C["G2_VERIFY_ZERO"] else 1)
if __name__ == "__main__": main(*sys.argv[1:5])
