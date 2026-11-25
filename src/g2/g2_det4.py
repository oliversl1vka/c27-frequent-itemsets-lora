"""D011-1 G2 deterministic checks, v4 (hunt-3 majors V1/V2 and minors V6/V8; D011-12: every change only adds keys or STOPs).
v4 over v3: (a) numbers: U+2212 and other minus signs -> '-', space/NBSP/thin-space thousands removed, and every row, table and ingredient
key is computed under BOTH number conventions (US: ',' thousands / '.' decimal = the v3 behaviour; EU: '.' thousands / ',' decimal) and
both keys are kept (a superset of v3's keys). (b) HOLD prepped keys: units.jsonl (as v3) PLUS prep_table re-run on every reader result on
every parallel path (det4.paths()), so a HOLD table absent from units still contributes prepped keys. (c) STOP_tpa_conflict replaces the
by-construction-zero both-sides count. (d) The runner exits 1 unless PASS; the PASS marker is fsynced.
--- v3 notes follow ---
D011-1 G2 deterministic checks, v3 (fixes for hunt-2 majors V1-V5 and minors V6/V9/V10/V12; Hub; aggregates only).
Changes from v2 (g2_det2.py, stopped unfinished 11:43 CET):
- Filter is FAMILY-level for open data (V1/V5): a TRAIN-side open family is dropped whole if any of its records is unread on every path, or
  any raw row (all readers, all paths) or any prepped row in units.jsonl (the exact sampler/render input) shares a HOLD row key.
- HOLD prepped keys come from units.jsonl itself, so no recomputation can fail silently (V1). HOLD raw keys: every reader on every path.
- Fail closed: STOP if a HOLD open record is unread on every path, or a HOLD family's units table count is lower than the number of its
  records that the bundle's primary reader chain could read and prep (V1). All STOP_* names are initialised to 0 (V3).
- Fresh run directory (refuses a non-empty OUTDIR), a run nonce in every file, tmp + os.replace writes, and exit 1 unless every STOP is 0 (V3/V4).
- Own path map from the three manifests: casefold keys, never overwrite, w1/w1b/w2 kept as parallel paths (V6). Thousands commas unify (V9).
Keys (plan §3.3): products -> GTIN (digits, leading zeros stripped, >=7; GTIN-14 also without its indicator) + normalised ingredient set
(>=3 items, capped and full); open rows -> sorted multiset of non-missing canonical cells (>=3, else vocabulary); whole tables ->
sorted-rows-of-sorted-cells and per-column value-multiset hashes (STOP if shared).
Usage: g2_det4.py split_families.json train_pilot_assigned.json units.jsonl OUTDIR   (OUTDIR must not exist or be empty)"""
import os, sys, json, hashlib, collections, zipfile, re, unicodedata, secrets, glob
from decimal import Decimal, InvalidOperation
from pathlib import Path
from multiprocessing import Pool
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_bundle as BB
from c27.parse import parse_dsld_label, parse_fdc_ingredients
H = os.path.expanduser("~/c27_data")
MISSING = {"", "?", "n/a", "na", "null", "none", "-", "nan"}
NUM = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?"); THOU = re.compile(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?")
MINUS = dict.fromkeys(map(ord, "\u2212\u2012\u2013\u2014\ufe63\uff0d"), "-")
SPTHOU = re.compile(r"[-+]?\d{1,3}([ \u00a0\u202f\u2009]\d{3})+([.,]\d+)?")
EUTHOU = re.compile(r"[-+]?\d{1,3}(\.\d{3})+(,\d+)?"); EUDEC = re.compile(r"[-+]?\d*,\d+")
def _num(s):
    if NUM.fullmatch(s):
        try:
            s = format(Decimal(s).normalize(), "f")
            if "." in s: s = s.rstrip("0").rstrip(".")
            if s in ("-0", "+0"): s = "0"
        except (InvalidOperation, ValueError): pass
    return s
def cnorm(v, eu=False):
    s = unicodedata.normalize("NFKC", str(v)).translate(MINUS).strip().strip("'\"").strip()
    if SPTHOU.fullmatch(s): s = re.sub(r"[ \u00a0\u202f\u2009]", "", s)
    s = re.sub(r"\s+", " ", s).casefold()
    if not eu:
        if THOU.fullmatch(s): s = s.replace(",", "")
    else:
        if EUTHOU.fullmatch(s): s = s.replace(".", "").replace(",", ".")
        elif EUDEC.fullmatch(s): s = s.replace(",", ".")
        elif THOU.fullmatch(s): s = s.replace(",", "")
    return _num(s)
from canon_memo import memo_canon
cnorm = memo_canon(cnorm)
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
        for eu in (False, True):
            s = sorted({cnorm(x, eu) for x in L} - MISSING)
            if len(s) >= 3: out.add(hk("tx\x1f" + "\x1f".join(s)))
    return out
def rowkeys(rows):
    keys, vocab = set(), 0
    for row in rows:
        for eu in (False, True):
            cells = sorted(c for c in (cnorm(x, eu) for x in row if x is not None) if c not in MISSING)
            if len(cells) <= 2:
                vocab += not eu; continue
            keys.add(hk("row\x1f" + "\x1f".join(cells)))
    return keys, vocab
def tablekeys(rows):
    return _tablekeys(rows, False) | _tablekeys(rows, True)
def _tablekeys(rows, eu):
    R = [[("" if x is None else cnorm(x, eu)) for x in r] for r in rows]
    canon = hk("tab\x1f" + "\n".join(sorted("\x1f".join(sorted(r)) for r in R)))
    ncol = max((len(r) for r in R), default=0)
    cols = [sorted(r[j] if j < len(r) else "" for r in R) for j in range(ncol)]
    colset = hk("col\x1f" + "|".join(sorted(hk("\x1f".join(c)).hex() for c in cols)))
    return {canon, colset} if (len(R) >= 3 and ncol >= 2) else set()
def paths():
    P = collections.defaultdict(list)
    def add(k, v):
        k = str(k).casefold()
        if v not in P[k]: P[k].append(v)
    m = json.load(open(f"{H}/raw/open/acquisition_manifest.json")); m = m["records"] if isinstance(m, dict) else m
    for r in m: add(r["record_id"], (Path(f"{H}/raw/open") / r["path"], "w1"))
    for c in json.load(open(f"{H}/raw_b/open/open_manifest.json"))["candidates"]:
        for f in c.get("files") or []:
            if f.get("role") == "data" and f.get("status") == "ok": add(c["record_id"], (Path(f"{H}/raw_b/open") / f["path"], "w1b"))
    for mf in glob.glob(f"{H}/raw_w2/manifest_*.json"):
        m2 = json.load(open(mf)); m2 = m2.get("records", list(m2.values()) if all(isinstance(v, dict) for v in m2.values()) else []) if isinstance(m2, dict) else m2
        for r in m2:
            if isinstance(r, dict) and r.get("path"): add(r["record_id"], (Path(f"{H}/raw_w2") / r["path"], "w2"))
    return P
def readers(pth):
    out = []
    for f in (BB.read_w2, BB.read_table, BB.read_fallback):
        try:
            h, r = f(pth[0])
            if r: out.append((h, r))
        except Exception: pass
    return out
def primary_ok(pth):
    """the bundle's own chain (build_bundle.main): read_w2|read_table, then read_fallback; then prep_table must return a table"""
    try: h, r = (BB.read_w2(pth[0]) if pth[1] == "w2" else BB.read_table(pth[0]))
    except Exception:
        try: h, r = BB.read_fallback(pth[0])
        except Exception: return False
    try: return bool(BB.prep_table(h, r, collections.Counter()))
    except Exception: return False
_P = None
def read_open(rid):
    global _P
    if _P is None: _P = paths()
    ps = [p for p in _P.get(str(rid).casefold(), []) if p[0].exists()]
    keys, tabs, c26, vocab, n, nread, nprep = set(), set(), set(), 0, 0, 0, 0
    from sig import sig as c26sig
    for p in ps:
        for h, r in readers(p):
            nread += 1; k, v = rowkeys(r); keys |= k; vocab = max(vocab, v); n = max(n, len(r)); tabs |= tablekeys(r)
            try: pt = BB.prep_table(h, r, collections.Counter())
            except Exception: pt = None
            if pt: keys |= rowkeys(pt[1])[0]; tabs |= tablekeys(pt[1]); nprep += 1
            c26.add(c26sig(list(h), [[("" if x is None else x) for x in row] for row in r])["canon_sha"])
    return str(rid), {"rows": keys, "tabs": tabs, "c26": c26, "vocab": vocab, "n": n, "nprep": nprep}, ("ok" if nread else ("missing" if not ps else "error"))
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
    fz = {str(f["family_id"]): f["forced"] for f in fams}; tT = {str(x) for x in tpa["TRAIN"]}; tP = {str(x) for x in tpa["PILOT"]}
    global TPA_CONFLICT
    TPA_CONFLICT = len(tT & tP) + sum(fz.get(x, "?") not in (None, "TRAIN") for x in tT) + sum(fz.get(x, "?") not in (None, "PILOT") for x in tP)
    return fams, trainside, hold, neither, {str(f["family_id"]): f["source_type"] for f in fams}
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
        if n not in names: continue
        d = json.loads(z.read(n)); cap, full, _ = parse_dsld_label(d); prodk[r] = (txkeys(cap, full), gtins(d.get("upcSku")))
    import ijson
    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:" + str(it.get("fdcId"))
            if r in need: cap, full, _ = parse_fdc_ingredients(it.get("ingredients")); prodk[r] = (txkeys(cap, full), gtins(it.get("gtinUpc")))
    return prodk
def units_open(up, want):
    """prepped tables per open family from units.jsonl (exact sampler/render input)"""
    U = {}
    with open(up) as fh:
        for line in fh:
            u = json.loads(line)
            if u["source_type"] == "open" and str(u["family_id"]) in want: U[str(u["family_id"])] = [t["rows"] for t in u.get("tables", [])]
    return U
_BP = None
def _prim(rid):
    """exact build_bundle lookup (BB.open_paths, then rid / rid.casefold()) and reader chain"""
    global _BP
    if _BP is None: _BP = BB.open_paths()
    pth = _BP.get(rid) or _BP.get(str(rid).casefold())
    return str(rid), bool(pth and pth[0].exists() and primary_ok(pth))
STOPS = ["STOP_family_neither_side", "STOP_family_both_sides", "STOP_tpa_conflict", "STOP_hold_family_no_members", "STOP_record_in_both_sides",
         "STOP_hold_c26_excluded_records", "STOP_hold_dsld_purge_touched", "STOP_hold_open_unread", "STOP_hold_units_tables_short",
         "STOP_hold_table_c26_canon", "STOP_shared_table_canon_or_colset", "STOP_hold_products_unkeyed"]
def wjson(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f: json.dump(obj, f, indent=1, sort_keys=True); f.flush(); os.fsync(f.fileno())
    os.chmod(tmp, 0o600); os.replace(tmp, path)
def main(sf, tp, up, out):
    if os.path.exists(out) and os.listdir(out): print("REFUSE: OUTDIR not empty"); sys.exit(2)
    os.makedirs(out, exist_ok=True); os.chmod(out, 0o700); nonce = secrets.token_hex(8)
    fams, trainside, hold, neither, st = sides(sf, tp)
    C = collections.Counter({k: 0 for k in STOPS}); C["hold_families"] = len(hold); C["trainside_families"] = len(trainside)
    C["STOP_family_neither_side"] = len(neither); C["STOP_family_both_sides"] = len(hold & trainside); C["STOP_tpa_conflict"] = TPA_CONFLICT
    members, rec_side, C["parquet_rows_off_sides"] = members_of(hold, trainside)
    C["STOP_hold_family_no_members"] = sum(1 for f in hold if not members.get(f)); C["info_trainside_family_no_members"] = sum(1 for f in trainside if not members.get(f))
    C["STOP_record_in_both_sides"] = sum(len(v) == 2 for v in rec_side.values())
    exc, touched, c26canon = c26_sets()
    hold_recs = {r for f in hold for r in members.get(f, ())}
    C["STOP_hold_c26_excluded_records"] = len(hold_recs & exc)
    C["STOP_hold_dsld_purge_touched"] = sum(hashlib.sha256(f"dsld:{int(r.split(':')[1])}".encode()).hexdigest()[:16] in touched for r in hold_recs if r.startswith("dsld:"))
    ofams = {f for f in members if st[f] == "open"}
    orecs = sorted(r for f in ofams for r in members[f]); fam_of = {r: f for f in ofams for r in members[f]}
    with Pool(64) as pool:
        res = pool.map(read_open, orecs, chunksize=1)
        prim = dict(pool.map(_prim, sorted(r for r in orecs if fam_of[r] in hold), chunksize=1))
    U = units_open(up, ofams)
    KH, TH = set(), set(); KT = collections.defaultdict(set); TT = collections.defaultdict(set); drop_fam = collections.defaultdict(set)
    for rid, t, s in res:
        f = fam_of[rid]; sd = "H" if f in hold else "T"; C[f"open_read_{s}_{sd}"] += 1
        if sd == "H":
            if s != "ok": C["STOP_hold_open_unread"] += 1; continue
            KH |= t["rows"]; TH |= t["tabs"]; C["hold_open_raw_rows"] += t["n"]; C["hold_open_records_reprepped"] += bool(t["nprep"]); C["STOP_hold_table_c26_canon"] += bool(t["c26"] & c26canon)
        else:
            if s != "ok": drop_fam[f].add("unread"); continue
            KT[f] |= t["rows"]; TT[f] |= t["tabs"]
    for f in hold & ofams:
        tabs = U.get(f, []); need = sum(prim.get(r, False) for r in members[f])
        if len(tabs) < need: C["STOP_hold_units_tables_short"] += 1
        for rows in tabs: KH |= rowkeys(rows)[0]; TH |= tablekeys(rows); C["hold_units_rows"] += len(rows)
    for f in trainside & ofams:
        for rows in U.get(f, []): KT[f] |= rowkeys(rows)[0]; TT[f] |= tablekeys(rows); C["trainside_units_rows"] += len(rows)
    for f in trainside & ofams:
        if TT[f] & TH: C["STOP_shared_table_canon_or_colset"] += 1; drop_fam[f].add("table")
        if KT[f] & KH: drop_fam[f].add("row")
    for why in ("unread", "row", "table"): C[f"trainside_open_families_dropped_{why}"] = sum(why in v for v in drop_fam.values())
    C["trainside_open_families"] = len(trainside & ofams); C["trainside_open_families_dropped"] = len(drop_fam)
    need = {r for f in members if st[f] != "open" for r in members[f]}
    prodk = products(need, C); hold_p = {r for r in need if "H" in rec_side[r]}
    C["hold_products"] = len(hold_p); C["STOP_hold_products_unkeyed"] = len(hold_p - set(prodk))
    C["info_hold_products_vocab_only"] = sum(1 for r in hold_p & set(prodk) if not prodk[r][0] and not prodk[r][1])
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
    wjson(f"{out}/trainside_filter.json", {"nonce": nonce, "key_version": "g2v4", "drop_open_families": sorted(drop_fam), "drop_products": drop_prod})
    tmp = f"{out}/hold_keys.bin.tmp"
    with open(tmp, "wb") as fo:
        for k in sorted(KH | HT | {gkey(g) for g in HG}): fo.write(k)
        fo.flush(); os.fsync(fo.fileno())
    os.chmod(tmp, 0o600); os.replace(tmp, f"{out}/hold_keys.bin")
    C["G2_DET_STOPS_ZERO"] = int(all(C[k] == 0 for k in STOPS))
    res = {"version": "g2_det4", "nonce": nonce, "counts": dict(sorted(C.items())),
           "filter_sha256": hashlib.sha256(open(f"{out}/trainside_filter.json", "rb").read()).hexdigest(),
           "hold_keys_sha256": hashlib.sha256(open(f"{out}/hold_keys.bin", "rb").read()).hexdigest()}
    wjson(f"{out}/g2_det_result.json", res); print(json.dumps(res, sort_keys=True), flush=True)
    sys.exit(0 if C["G2_DET_STOPS_ZERO"] else 1)
if __name__ == "__main__": main(*sys.argv[1:5])
