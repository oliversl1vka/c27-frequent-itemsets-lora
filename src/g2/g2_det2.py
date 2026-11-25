"""D011-1 G2 deterministic checks, v2 (fixes for the D011-3 hunt findings H1-H8; Hub; aggregates only; no ids, rows or keys printed).
v1 (g2_det.py) was stopped unfinished at 11:16 CET after the hunt; it never produced a result.
Sides: HOLD = families with forced None that are neither assigned TRAIN nor PILOT (one unmarked set). TRAINSIDE = forced TRAIN + assigned TRAIN + PILOT.
Every family must land on exactly one side (forced-PILOT families must be in the PILOT list), else a STOP (H8). Ids are coerced with str().
Canonical cell (H3/H4): NFKC, casefold, strip quotes/whitespace, collapse spaces; numbers -> canonical decimal ("1.0" == "1" == "1.00").
Leakage keys (plan §3.3):
  products: GTIN (digits, leading zeros stripped, >=7; a 14-digit GTIN also keys without its packaging indicator, H7) and the exact
            normalised ingredient set (>=3 items; capped and full row).
  open rows: column-order-invariant row key = sorted multiset of non-missing canonical cells (H5); rows with <=2 non-missing cells are
            vocabulary, not keys. Rows come from every reader that parses the file (primary and fallback, H6) and from the prepped table.
  tables: sorted-rows-of-sorted-cells hash AND sorted per-column value-multiset hash (column-order and header-relabel invariant, H5);
            the plan's frequency-vector fingerprint is reported as info (it collides for unrelated same-shape tables).
Hard stops (fail closed, H1): record in both sides; family on neither side; HOLD family with no members; HOLD open table unread on
every path; HOLD product unkeyed or with missing JSON; shared table hash/fingerprint between sides; HOLD touching C26 exclusions, a C26 table
hash or the DSLD purge. TRAINSIDE tables unread on every path and TRAINSIDE products unkeyed are dropped whole (cannot be screened).
Other TRAINSIDE rows/products that share a HOLD key are dropped. The independent second pass is g2_verify.py (separate process, own code, H2).
Usage: g2_det2.py split_families.json train_pilot_assigned.json OUTDIR"""
import os, sys, json, hashlib, collections, zipfile, re, unicodedata
from decimal import Decimal, InvalidOperation
from multiprocessing import Pool
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_bundle as BB
from c27.parse import parse_dsld_label, parse_fdc_ingredients
H = os.path.expanduser("~/c27_data")
MISSING = {"", "?", "n/a", "na", "null", "none", "-", "nan"}
NUM = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")
def cnorm(v):
    s = unicodedata.normalize("NFKC", str(v)).strip().strip("'\"").strip()
    s = re.sub(r"\s+", " ", s).casefold()
    if NUM.fullmatch(s.replace(",", "")) and s.count(",") == 0:
        try:
            d = Decimal(s).normalize(); s = format(d, "f")
            if "." in s: s = s.rstrip("0").rstrip(".")
            if s in ("-0", "+0"): s = "0"
        except (InvalidOperation, ValueError): pass
    return s
def hk(s): return hashlib.sha256(s.encode("utf-8", "replace")).digest()[:16]
def gtins(x):
    d = re.sub(r"\D", "", str(x or "")).lstrip("0"); out = set()
    if len(d) >= 7: out.add(d)
    if len(d) == 14 and len(d[1:].lstrip("0")) >= 7: out.add(d[1:].lstrip("0"))
    return out
def gkey(g): return hk("gtin\x1f" + g)
def txkeys(cap, full):
    out = set()
    for L in (cap, full):
        s = sorted({cnorm(x) for x in L} - MISSING)
        if len(s) >= 3: out.add(hk("tx\x1f" + "\x1f".join(s)))
    return out
def rowkeys(rows):
    keys, vocab = set(), 0
    for row in rows:
        cells = sorted(c for c in (cnorm(x) for x in row if x is not None) if c not in MISSING)
        if len(cells) <= 2: vocab += 1; continue
        keys.add(hk("row\x1f" + "\x1f".join(cells)))
    return keys, vocab
def tablekeys(rows):
    """exact canonical keys, invariant to column order and header labels: sorted rows of sorted cells, and the sorted set of per-column
    value multisets. (A frequency-only fingerprint is reported as info only: it collides for unrelated same-shape tables.)"""
    R = [[("" if x is None else cnorm(x)) for x in r] for r in rows]
    canon = hk("tab\x1f" + "\n".join(sorted("\x1f".join(sorted(r)) for r in R)))
    ncol = max((len(r) for r in R), default=0)
    cols = [sorted(r[j] if j < len(r) else "" for r in R) for j in range(ncol)]
    colset = hk("col\x1f" + "|".join(sorted(hk("\x1f".join(c)).hex() for c in cols)))
    fp = hk("fp\x1f%d\x1f" % len(R) + "|".join(sorted(",".join(map(str, sorted(collections.Counter(c).values()))) for c in cols)))
    return canon, colset, fp, len(R) >= 3 and ncol >= 2
_P = None
def paths():
    P = collections.defaultdict(list)
    for k, v in BB.open_paths().items(): P[str(k).casefold()].append(v)
    m = json.load(open(f"{H}/raw/open/acquisition_manifest.json")); m = m["records"] if isinstance(m, dict) else m
    for r in m:
        v = (BB.Path(f"{H}/raw/open") / r["path"], "w1")
        if v not in P[str(r["record_id"]).casefold()]: P[str(r["record_id"]).casefold()].append(v)
    return P
def readers(pth):
    out = []
    for f in ((BB.read_w2, BB.read_fallback) if pth[1] == "w2" else (BB.read_table, BB.read_fallback, BB.read_w2)):
        try:
            h, r = f(pth[0])
            if r: out.append((h, r))
        except Exception: pass
    return out
def read_open(rid):
    global _P
    if _P is None: _P = paths()
    ps = [p for p in _P.get(str(rid).casefold(), []) if p[0].exists()]
    from sig import sig as c26sig
    keys, vocab, tabs, fps, c26, n, prep_fail, nread = set(), 0, set(), set(), set(), 0, 0, 0
    for p in ps:
        for h, r in readers(p):
            nread += 1; k, v = rowkeys(r); keys |= k; vocab = max(vocab, v); n = max(n, len(r))
            c, cs, fp, ok = tablekeys(r)
            if ok: tabs |= {c, cs}; fps.add(fp)
            c26.add(c26sig(list(h), [[("" if x is None else x) for x in row] for row in r])["canon_sha"])
            try: pt = BB.prep_table(h, r, collections.Counter())
            except Exception: pt = None
            if pt: keys |= rowkeys(pt[1])[0]
            else: prep_fail += 1
    st = "ok" if nread else ("missing" if not ps else "error")
    return str(rid), {"rows": keys, "vocab": vocab, "n": n, "tabs": tabs, "fps": fps, "c26": c26, "prep_fail": prep_fail, "npaths": len(ps)}, st
def c26_sets():
    exc = set()
    for fn in ("match_result_final.json", "match_result_hubonly.json"): exc |= set(map(str, json.load(open(f"{H}/c26bl/{fn}"))["excluded_record_ids"]))
    touched = set()
    for fn in ("dsld_ids_c26_all.json", "dsld_ids_c26_hub.json", "dsld_ids_c26_main.json"):
        for v in json.load(open(f"{H}/c26bl/{fn}")).get("id_hashes_by_pattern", {}).values(): touched |= set(v)
    c26canon = set()
    for fn in ("blocklist_c26_all.json", "blocklist_c26_hub.json", "blocklist_c26_main.json"):
        c26canon |= {t["canon_sha"] for t in json.load(open(f"{H}/c26bl/{fn}"))["tables"]}
    return exc, touched, c26canon
def sides(sf, tp):
    fams = json.load(open(sf))["families"]; tpa = json.load(open(tp))
    T = {str(x) for x in tpa["TRAIN"]} | {str(x) for x in tpa["PILOT"]}
    trainside = {str(f["family_id"]) for f in fams if f["forced"] == "TRAIN"} | T
    hold = {str(f["family_id"]) for f in fams if f["forced"] is None and str(f["family_id"]) not in trainside}
    neither = {str(f["family_id"]) for f in fams} - hold - trainside
    st = {str(f["family_id"]): f["source_type"] for f in fams}
    return fams, trainside, hold, neither, st
def members_of(hold, trainside):
    import pandas as pd
    members = collections.defaultdict(set); rec_side = collections.defaultdict(set); unk = 0
    for p in [f"{H}/fam/union/families_union_open.parquet", f"{H}/fam/union/families_union_dsld_fdc.parquet", f"{H}/fam/w2/families_w2.parquet"]:
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            sd = "H" if fid in hold else ("T" if fid in trainside else None)
            if sd: members[fid].add(rid); rec_side[rid].add(sd)
            else: unk += 1
    return members, rec_side, unk
def products(need, C):
    prodk = {}; z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip"); names = set(z.namelist())
    for r in (x for x in need if x.startswith("dsld:")):
        n = f"DSLD-full-database-JSON/{r.split(':', 1)[1]}.json"
        if n not in names: C["dsld_missing_json"] += 1; continue
        d = json.loads(z.read(n)); cap, full, _ = parse_dsld_label(d); prodk[r] = (txkeys(cap, full), gtins(d.get("upcSku")))
    import ijson
    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:" + str(it.get("fdcId"))
            if r in need: cap, full, _ = parse_fdc_ingredients(it.get("ingredients")); prodk[r] = (txkeys(cap, full), gtins(it.get("gtinUpc")))
    return prodk
def main(sf, tp, out):
    os.makedirs(out, exist_ok=True); os.chmod(out, 0o700)
    fams, trainside, hold, neither, st = sides(sf, tp)
    C = collections.Counter(); C["hold_families"] = len(hold); C["trainside_families"] = len(trainside)
    C["STOP_family_neither_side"] = len(neither); C["STOP_family_both_sides"] = len(hold & trainside)
    for s in ("open", "dsld", "fdc"): C[f"hold_{s}"] = sum(st[x] == s for x in hold); C[f"trainside_{s}"] = sum(st[x] == s for x in trainside)
    members, rec_side, C["parquet_rows_off_sides"] = members_of(hold, trainside)
    C["STOP_hold_family_no_members"] = sum(1 for f in hold if not members.get(f))
    C["trainside_family_no_members"] = sum(1 for f in trainside if not members.get(f))
    C["STOP_record_in_both_sides"] = sum(len(v) == 2 for v in rec_side.values())
    exc, touched, c26canon = c26_sets()
    hold_recs = {r for f in hold for r in members.get(f, ())}
    C["STOP_hold_c26_excluded_records"] = len(hold_recs & exc)
    C["STOP_hold_dsld_purge_touched"] = sum(hashlib.sha256(f"dsld:{int(r.split(':')[1])}".encode()).hexdigest()[:16] in touched for r in hold_recs if r.startswith("dsld:"))
    orecs = sorted(r for f in members if st[f] == "open" for r in members[f])
    rside = {r: ("H" if "H" in rec_side[r] else "T") for r in orecs}
    with Pool(64) as pool: res = pool.map(read_open, orecs, chunksize=1)
    KH = set(); TH = set(); FH = set(); KT = {}; drop_tables = []; C["STOP_hold_table_c26_canon"] = 0
    for rid, t, s in res:
        sd = rside[rid]; C[f"open_read_{s}_{sd}"] += 1; C[f"open_prep_fail_{sd}"] += bool(t["prep_fail"])
        if s != "ok":
            if sd == "H": C["STOP_hold_open_unread"] += 1
            else: drop_tables.append(rid)
            continue
        if sd == "H":
            KH |= t["rows"]; TH |= t["tabs"]; FH |= t["fps"]; C["STOP_hold_table_c26_canon"] += bool(t["c26"] & c26canon); C["hold_open_rows"] += t["n"]; C["hold_open_vocab_rows"] += t["vocab"]
        else: KT[rid] = t
    C["STOP_shared_table_canon_or_colset"] = sum(bool(t["tabs"] & TH) for t in KT.values())
    C["info_trainside_tables_freq_fp_match_hold"] = sum(bool(t["fps"] & FH) for t in KT.values())
    drop_rows = {}
    for rid, t in KT.items():
        C["trainside_open_rows"] += t["n"]; C["trainside_open_vocab_rows"] += t["vocab"]
        sh = t["rows"] & KH
        if sh: drop_rows[rid] = sorted(x.hex() for x in sh); C["trainside_open_rowkeys_dropped"] += len(sh); C["trainside_open_tables_touched"] += 1
    C["trainside_open_tables_dropped_unread"] = len(drop_tables)
    need = {r for f in members if st[f] != "open" for r in members[f]}
    prodk = products(need, C)
    hold_p = {r for r in need if "H" in rec_side[r]}
    C["hold_products"] = len(hold_p); C["STOP_hold_products_unkeyed"] = len(hold_p - set(prodk))
    C["STOP_hold_dsld_missing_json"] = sum(1 for r in hold_p if r.startswith("dsld:") and r not in prodk)
    HT, HG = set(), set()
    for r in hold_p & set(prodk): HT |= prodk[r][0]; HG |= prodk[r][1]
    drop_prod = []
    for r in sorted(need - hold_p):
        C["trainside_products"] += 1
        if r not in prodk: drop_prod.append(r); C["trainside_products_dropped_unkeyed"] += 1; continue
        tx, g = prodk[r]; why = (["tx"] if tx & HT else []) + (["gtin"] if g & HG else [])
        if why:
            drop_prod.append(r); C["trainside_products_dropped"] += 1
            for w in why: C[f"trainside_products_dropped_by_{w}"] += 1
    json.dump({"drop_products": drop_prod, "drop_open_tables": sorted(drop_tables), "drop_open_rowkeys": drop_rows, "key_version": "g2v2"}, open(f"{out}/trainside_filter.json", "w"))
    with open(f"{out}/hold_keys.bin", "wb") as fo:
        for k in sorted(KH | HT | {gkey(g) for g in HG}): fo.write(k)
    os.chmod(f"{out}/trainside_filter.json", 0o600); os.chmod(f"{out}/hold_keys.bin", 0o600)
    stops = {k: v for k, v in C.items() if k.startswith("STOP_")}
    C["G2_DET_STOPS_ZERO"] = int(all(v == 0 for v in stops.values()))
    res = {"version": "g2_det2", "counts": dict(sorted(C.items())), "filter_sha256": hashlib.sha256(open(f"{out}/trainside_filter.json", "rb").read()).hexdigest(),
           "hold_keys_sha256": hashlib.sha256(open(f"{out}/hold_keys.bin", "rb").read()).hexdigest(), "pass_requires": "G2_DET_STOPS_ZERO and g2_verify VERIFY_* all 0"}
    json.dump(res, open(f"{out}/g2_det_result.json", "w"), indent=1, sort_keys=True); print(json.dumps(res, sort_keys=True), flush=True)
if __name__ == "__main__": main(sys.argv[1], sys.argv[2], sys.argv[3])
