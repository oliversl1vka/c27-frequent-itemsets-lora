"""D011-50 (Oliver ruling 2026-11-04 14:37 CET): R4 row-size supplement for the H1-render gate.
Plan §3.3: rows of <=2 items are vocabulary and carry no leakage key, so the amended R4 counts exact / >=0.90 matches only on
neighbour-case rows with >=3 items (transaction: distinct items; attribute/open: non-missing cells).
Read-only re-derivation from the FIXED h1render_dev_cases.json of the existing packet: NO new DEV draw, NO ledger entry.
The search is exhaustive (every TRAIN-side candidate sharing >=1 item/cell; no top-200 cut), so per case it is at least as
strict as h1render_prep; the gate checks all_rows_max_jaccard >= the packet value (reproduction check).
Output OUTDIR/R4_ROWSIZE.json: counts, Jaccards and hashes only (no rows).
Usage: h1render_r4_rowsize.py units.jsonl split_families.json train_pilot_assigned.json g2_dir OUTDIR"""
import collections, hashlib, json, os, sys, zipfile

MIN_ITEMS = 3
KIND = "C27_H1R_R4_ROWSIZE"


def row_items(case, row):
    if case["surface"] == "transaction":
        return len(set(row))
    return sum(v is not None for v in row.values())


def _best_tx(row, tsets, inv):
    s = set(row)
    cand = collections.Counter(i for x in s for i in inv.get(x, ()))
    best = 0.0
    for i, k in cand.items():
        best = max(best, k / len(s | tsets[i]))
    return best


def _best_attr(row, tattr, ainv):
    items = [(k, v) for k, v in row.items() if v is not None]
    cand = collections.Counter(i for kv in items for i in ainv.get(kv, ()))
    best = 0.0
    for i, k in cand.items():
        na = sum(v is not None for v in tattr[i].values())
        best = max(best, k / max(1, len(items) + na - k))
    return best


def _best_open(row, orows, oinv, cnorm):
    vals = set(cnorm(v) for v in row.values() if v is not None)
    cand = set(i for v in vals for i in oinv.get(v, ()))
    best = 0.0
    for i in cand:
        ov = orows[i]
        u = len(vals | ov)
        if u:
            best = max(best, len(vals & ov) / u)
    return best


def case_record(case, tsets, inv, tattr, ainv, orows, oinv, cnorm):
    rows = case["rows"] if case["surface"] == "transaction" else case["table"]
    all_j, ge3_j, n3 = 0.0, 0.0, 0
    for row in rows:
        if case["surface"] == "transaction":
            j = _best_tx(row, tsets, inv)
        elif case["source_type"] != "open":
            j = _best_attr(row, tattr, ainv)
        else:
            j = _best_open(row, orows, oinv, cnorm)
        all_j = max(all_j, j)
        if row_items(case, row) >= MIN_ITEMS:
            n3 += 1
            ge3_j = max(ge3_j, j)
    return {"case_sha256": case["sha256"], "group": case["group"], "n_rows": len(rows), "n_rows_ge3": n3,
            "n_rows_le2": len(rows) - n3, "all_rows_max_jaccard": round(all_j, 4), "all_rows_exact": all_j >= 0.9999,
            "ge3_max_jaccard": round(ge3_j, 4), "ge3_exact": ge3_j >= 0.9999}


def main(up, sf, tp, g2, out):
    sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
    sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
    import g2_det5 as G, build_bundle as BB, pandas as pd, ijson
    from c27.parse import parse_dsld_label, parse_fdc_ingredients
    H = os.path.expanduser("~/c27_data")
    packet_path, cases_path = f"{out}/h1render_packet.json", f"{out}/h1render_dev_cases.json"
    pk = json.load(open(packet_path)); cases_sha = hashlib.sha256(open(cases_path, "rb").read()).hexdigest()
    assert pk["cases_file_sha256"] == cases_sha, "cases file does not match packet"
    cases = [c for c in json.load(open(cases_path)) if c["role"] == "neighbour"]
    fams = {str(f["family_id"]): f for f in json.load(open(sf))["families"]}; tpa = json.load(open(tp))
    trainside = {k for k, f in fams.items() if f["forced"] == "TRAIN"} | set(map(str, tpa["TRAIN"])) | set(map(str, tpa["PILOT"]))
    exc = os.environ.get("C27_G2_EXCLUDE")
    if exc:
        raw_e = open(exc, "rb").read()
        assert hashlib.sha256(raw_e).hexdigest() == os.environ["C27_G2_EXCLUDE_SHA256"], "exclusion sha mismatch"
        trainside -= set(json.loads(raw_e)["families"])
    filt = json.load(open(f"{g2}/trainside_filter.json"))
    dropP = set(map(str, filt["drop_products"])); dropF = set(map(str, filt["drop_open_families"]))
    members = collections.defaultdict(list)
    for p in [f"{H}/fam/union/families_union_open.parquet", f"{H}/fam/union/families_union_dsld_fdc.parquet", f"{H}/fam/w2/families_w2.parquet"]:
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            if fid in trainside: members[fid].append(rid)
    tunits = {}
    for l in open(up):
        u = json.loads(l); f = str(u["family_id"])
        if u["source_type"] == "open" and f in trainside and f not in dropF: tunits[f] = u["tables"]
    need = {r for f in trainside if fams[f]["source_type"] != "open" for r in members[f] if r.startswith(("dsld:", "fdc:")) and r not in dropP}
    raw = {}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip"); g = lambda x, k="langualCodeDescription": (BB.nfc(x.get(k)) if isinstance(x, dict) and x.get(k) else None)
    for r in sorted(x for x in need if x.startswith("dsld:")):
        try: d = json.loads(z.read(f"DSLD-full-database-JSON/{r.split(':',1)[1]}.json"))
        except KeyError: continue
        cap, full, _ = parse_dsld_label(d); first = lambda L, k=None: (g(L[0], k) if (L and k) else (BB.nfc(L[0]) if L and isinstance(L[0], str) else None))
        raw[r] = {"full": full, "attr": {"product_form": g(d.get("physicalState") or {}), "product_type": g(d.get("productType") or {}),
                  "target_group": first(d.get("targetGroups") or []), "claim": first(d.get("claims") or [], "langualCodeDescription"),
                  "user_group": first(d.get("userGroups") or [], "langualCodeDescription")}}
    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:" + str(it.get("fdcId"))
            if r not in need: continue
            cap, full, _ = parse_fdc_ingredients(it.get("ingredients")); s = lambda x: (BB.nfc(str(x)) if x not in (None, "") else None)
            raw[r] = {"full": full, "attr": {"category": s(it.get("brandedFoodCategory")), "serving_unit": s(it.get("servingSizeUnit")),
                      "market_country": s(it.get("marketCountry")), "data_source": s(it.get("dataSource")),
                      "household_unit": s((it.get("householdServingFullText") or "").split(" ")[-1] or None)}}
    keys = sorted(raw)
    tsets = [set(raw[r]["full"]) for r in keys if len(raw[r]["full"]) >= 1]
    inv = collections.defaultdict(list)
    for i, s_ in enumerate(tsets):
        for x in s_: inv[x].append(i)
    tattr = [raw[r]["attr"] for r in keys]
    ainv = collections.defaultdict(list)
    for i, a in enumerate(tattr):
        for k, v in a.items():
            if v is not None: ainv[(k, v)].append(i)
    CAP = 50000; orows = []
    for f, tabs in sorted(tunits.items()):
        for ti, t in enumerate(tabs):
            rows = t["rows"]
            if len(rows) > CAP:
                idx = sorted(range(len(rows)), key=lambda i: hashlib.sha256(f"c27-h1n:{f}|{ti}|{i}".encode()).digest())[:CAP]; rows = [rows[i] for i in sorted(idx)]
            for rr in rows: orows.append(set(G.cnorm5(x) for x in rr if x is not None))
    oinv = collections.defaultdict(list)
    for i, ov in enumerate(orows):
        for v in ov: oinv[v].append(i)
    recs = [case_record(c, tsets, inv, tattr, ainv, orows, oinv, G.cnorm5) for c in cases]
    rec = {"kind": KIND, "min_items": MIN_ITEMS, "ruling": "D011-50 Oliver 2026-11-04 14:37 CET, plan §3.3",
           "packet_sha256": hashlib.sha256(open(packet_path, "rb").read()).hexdigest(), "cases_file_sha256": cases_sha,
           "code_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
           "counts": {"index_products": len(tsets), "index_attr_products": len(tattr), "index_open_rows": len(orows)}, "cases": recs}
    p = f"{out}/R4_ROWSIZE.json"
    assert not os.path.exists(p), "R4_ROWSIZE.json exists; refusing to overwrite"
    json.dump(rec, open(p, "w"), indent=1, sort_keys=True); os.chmod(p, 0o600)
    print(json.dumps(rec["counts"]))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        print(__doc__, file=sys.stderr); sys.exit(1)
    main(*sys.argv[1:])
