"""D011-1 / plan §3.3 + §3.7 G2 deterministic leakage checks (Hub; aggregates only; no ids, rows or keys printed).
Sides: HOLD = unforced families that are neither assigned TRAIN nor PILOT (one unmarked set; TEST candidates are never named).
TRAINSIDE = forced TRAIN + assigned TRAIN + PILOT (PILOT is filtered too: the P2/P3 re-check trains on it).
Leakage keys (§3.3): products -> product identity (record id, GTIN) and exact normalised ingredient set (>=3 items; capped and full row);
open tables -> full canonical row (sig.norm per cell; rows with <=2 non-missing cells are vocabulary, reported, not keys).
Hard stops (cannot be filtered): a record in both sides; a whole-table canonical hash shared between sides; any HOLD family touching
the C26 blocklist exclusions, a C26 table canon hash, or the D-15 DSLD purge. Everything else: TRAINSIDE rows sharing a HOLD key are
dropped (filter written to ~/c27_data/g2, mode 700) and a second independent pass must find zero shared keys.
Usage: g2_det.py split_families.json train_pilot_assigned.json OUTDIR [LIMIT]"""
import os, sys, json, hashlib, collections, zipfile, re
from multiprocessing import Pool
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_bundle as BB
from sig import sig, norm
from c27.parse import parse_dsld_label, parse_fdc_ingredients
H = os.path.expanduser("~/c27_data")
def hk(s): return hashlib.sha256(s.encode("utf-8", "replace")).digest()[:16]
def gtin(x):
    d = re.sub(r"\D", "", str(x or "")).lstrip("0")
    return d if len(d) >= 7 else None
def txkeys(cap, full):
    out = set()
    for L in (cap, full):
        s = sorted(set(L))
        if len(s) >= 3: out.add(hk("tx\x1f" + "\x1f".join(s)))
    return out
_P = None
def rowkeys(r):
    """full canonical row key (raw table and the rendered/prepped table); rows with <=2 non-missing cells are vocabulary"""
    rows, vocab = set(), 0
    for row in r:
        cells = [norm(c) for c in row if c is not None and norm(c) not in BB.MISSING]
        if len(cells) <= 2: vocab += 1; continue
        rows.add(hk("row\x1f" + "\x1f".join(norm(c) if c is not None else "" for c in row)))
    return rows, vocab
def gkey(g): return hk("gtin\x1f" + g)
def read_open(rid):
    global _P
    if _P is None: _P = BB.open_paths()
    P = _P; pth = P.get(rid) or P.get(rid.casefold())
    if not pth or not pth[0].exists(): return rid, None, "missing"
    try: h, r = (BB.read_w2(pth[0]) if pth[1] == "w2" else BB.read_table(pth[0]))
    except Exception:
        try: h, r = BB.read_fallback(pth[0])
        except Exception: return rid, None, "error"
    rows, vocab = rowkeys(r)
    try: pt = BB.prep_table(h, r, collections.Counter())
    except Exception: pt = None
    if pt: pr, pv = rowkeys(pt[1]); rows |= pr; vocab += pv
    canon = sig(list(h), [[("" if c is None else c) for c in row] for row in r])["canon_sha"]
    return rid, {"rows": rows, "vocab": vocab, "n": len(r), "canon": canon}, "ok"
def main(sf, tp, out, limit=None):
    import pandas as pd
    os.makedirs(out, exist_ok=True); os.chmod(out, 0o700)
    fams = json.load(open(sf))["families"]; tpa = json.load(open(tp))
    trainside = {f["family_id"] for f in fams if f["forced"] == "TRAIN"} | set(tpa["TRAIN"]) | set(tpa["PILOT"])
    hold = {f["family_id"] for f in fams if f["forced"] is None and f["family_id"] not in trainside}
    st = {f["family_id"]: f["source_type"] for f in fams}
    C = collections.Counter(); C["hold_families"] = len(hold); C["trainside_families"] = len(trainside)
    for s in ("open", "dsld", "fdc"): C[f"hold_{s}"] = sum(st[x] == s for x in hold); C[f"trainside_{s}"] = sum(st[x] == s for x in trainside)
    side = {}; members = collections.defaultdict(set); rec_side = collections.defaultdict(set)
    for p in [f"{H}/fam/union/families_union_open.parquet", f"{H}/fam/union/families_union_dsld_fdc.parquet", f"{H}/fam/w2/families_w2.parquet"]:
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id, d.family_id):
            sd = "H" if fid in hold else ("T" if fid in trainside else None)
            if sd: members[fid].add(rid); rec_side[rid].add(sd)
    if limit:
        keep = set(sorted(hold)[:limit]) | set(sorted(trainside)[:limit]); members = {k: v for k, v in members.items() if k in keep}
        rec_side = collections.defaultdict(set)
        for fid, rs in members.items():
            for r in rs: rec_side[r].add("H" if fid in hold else "T")
    C["STOP_record_in_both_sides"] = sum(len(v) == 2 for v in rec_side.values())
    # --- C26 blocklist / purge on HOLD
    hold_recs = {r for f in members if f in hold for r in members[f]}
    exc = set()
    for fn in ("match_result_final.json", "match_result_hubonly.json"):
        exc |= set(json.load(open(f"{H}/c26bl/{fn}"))["excluded_record_ids"])
    C["STOP_hold_c26_excluded_records"] = len(hold_recs & exc)
    touched = set()
    for fn in ("dsld_ids_c26_all.json", "dsld_ids_c26_hub.json", "dsld_ids_c26_main.json"):
        for v in json.load(open(f"{H}/c26bl/{fn}")).get("id_hashes_by_pattern", {}).values(): touched |= set(v)
    C["STOP_hold_dsld_purge_touched"] = sum(hashlib.sha256(f"dsld:{int(r.split(':')[1])}".encode()).hexdigest()[:16] in touched for r in hold_recs if r.startswith("dsld:"))
    c26canon = set()
    for fn in ("blocklist_c26_all.json", "blocklist_c26_hub.json", "blocklist_c26_main.json"):
        c26canon |= {t["canon_sha"] for t in json.load(open(f"{H}/c26bl/{fn}"))["tables"]}
    # --- open tables
    orecs = sorted(r for f in members if st[f] == "open" for r in members[f])
    rside = {r: ("H" if "H" in rec_side[r] else "T") for r in orecs}
    with Pool(48) as pool: res = pool.map(read_open, orecs, chunksize=1)
    KH, KT = {"row": set(), "canon": set()}, {}
    for rid, t, s in res:
        C[f"open_read_{s}_{rside[rid]}"] += 1
        if not t: continue
        if rside[rid] == "H":
            KH["row"] |= t["rows"]; KH["canon"].add(t["canon"]); C["hold_open_rows"] += t["n"]; C["hold_open_vocab_rows"] += t["vocab"]
            C["STOP_hold_table_c26_canon"] += t["canon"] in c26canon
        else: KT[rid] = t
    C["STOP_shared_table_canon"] = sum(t["canon"] in KH["canon"] for t in KT.values())
    drop_rows = {}
    for rid, t in KT.items():
        C["trainside_open_rows"] += t["n"]; C["trainside_open_vocab_rows"] += t["vocab"]
        sh = t["rows"] & KH["row"]
        if sh: drop_rows[rid] = sorted(x.hex() for x in sh); C["trainside_open_rowkeys_dropped"] += len(sh); C["trainside_open_tables_touched"] += 1
    # --- products
    need = {r for f in members if st[f] != "open" for r in members[f]}
    prodk = {}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip")
    for r in (x for x in need if x.startswith("dsld:")):
        try: d = json.loads(z.read(f"DSLD-full-database-JSON/{r.split(':',1)[1]}.json"))
        except KeyError: C["dsld_missing_json"] += 1; continue
        cap, full, _ = parse_dsld_label(d); g = gtin(d.get("upcSku"))
        prodk[r] = (txkeys(cap, full), g)
    import ijson
    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:" + str(it.get("fdcId"))
            if r not in need: continue
            cap, full, _ = parse_fdc_ingredients(it.get("ingredients")); prodk[r] = (txkeys(cap, full), gtin(it.get("gtinUpc")))
    C["products_keyed"] = len(prodk); C["products_unkeyed"] = len(need) - len(prodk)
    HT, HG = set(), set()
    for r in need:
        if r in prodk and "H" in rec_side[r]: HT |= prodk[r][0]; prodk[r][1] and HG.add(prodk[r][1])
    drop_prod = []
    for r in need:
        if r not in prodk or "H" in rec_side[r]: continue
        tx, g = prodk[r]; why = []
        if tx & HT: why.append("tx")
        if g and g in HG: why.append("gtin")
        if why:
            drop_prod.append(r); C["trainside_products_dropped"] += 1
            for w in why: C[f"trainside_products_dropped_by_{w}"] += 1
        C["trainside_products"] += 1
    C["hold_products"] = sum(1 for r in need if "H" in rec_side[r])
    # --- second, independent pass on the filtered TRAINSIDE
    dp = set(drop_prod)
    C["VERIFY_shared_tx_after"] = sum(bool(prodk[r][0] & HT) for r in need if r in prodk and "H" not in rec_side[r] and r not in dp)
    C["VERIFY_shared_gtin_after"] = sum(bool(prodk[r][1] and prodk[r][1] in HG) for r in need if r in prodk and "H" not in rec_side[r] and r not in dp)
    C["VERIFY_shared_rows_after"] = sum(len((t["rows"] - {bytes.fromhex(x) for x in drop_rows.get(rid, [])}) & KH["row"]) for rid, t in KT.items())
    json.dump({"drop_products": sorted(drop_prod), "drop_open_rowkeys": drop_rows}, open(f"{out}/trainside_filter.json", "w"))
    with open(f"{out}/hold_keys.bin", "wb") as fo:
        for k in sorted(KH["row"] | HT | {gkey(g) for g in HG}): fo.write(k)
    stops = {k: v for k, v in C.items() if k.startswith(("STOP_", "VERIFY_"))}
    C["G2_DET_PASS"] = int(all(v == 0 for v in stops.values()) and not limit)
    res = {"counts": dict(sorted(C.items())), "filter_sha256": hashlib.sha256(open(f"{out}/trainside_filter.json", "rb").read()).hexdigest(),
           "hold_keys_sha256": hashlib.sha256(open(f"{out}/hold_keys.bin", "rb").read()).hexdigest(), "limit": limit}
    json.dump(res, open(f"{out}/g2_det_result.json", "w"), indent=1, sort_keys=True); print(json.dumps(res, sort_keys=True))
if __name__ == "__main__": main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else None)
