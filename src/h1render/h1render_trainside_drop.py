"""D011-50 (Oliver ruling t119u, 15:15 CET): TRAIN-side exclusion for H1-render R5-flagged DEV families.
General rule: for every neighbour case of a flagged DEV family, find (exhaustively, no top-k cut) the TRAIN-side records attaining
that case's maximum row Jaccard (ties included) and exclude their whole TRAIN families from TRAIN render. Then recompute, read-only,
each flagged case's new nearest TRAIN neighbour with those families removed (strictly lower than before by construction).
Fixed h1render_dev_cases.json: NO new DEV draw, NO ledger entry. Frozen split unchanged (training-side filter, like D011-34).
Writes (Hub only, 0600): OUT/TRAIN_DROP_FAMILIES.json (family ids = base exclusion ∪ new; for C27_G2_EXCLUDE of train_render),
OUT/TRAIN_DROP_SUMMARY.json (counts / Jaccards / 16-hex hashes only; safe to commit).
Usage: h1render_trainside_drop.py units.jsonl split_families.json train_pilot_assigned.json g2_dir H1_OUTDIR OUT FAMHASH [FAMHASH...]"""
import collections, hashlib, json, os, sys, zipfile

KIND = "family_exclusion_train_only"
sh = lambda s: hashlib.sha256(s.encode()).hexdigest()[:16]


def row_items(case, row):
    return len(set(row)) if case["surface"] == "transaction" else sum(v is not None for v in row.values())


def per_record_best(case, tsets, inv, tattr, ainv, orows, oinv, cnorm):
    """{('p'|'a'|'o', index): best Jaccard over the case's rows} plus {(kind,index): best over >=3-item rows}."""
    rows = case["rows"] if case["surface"] == "transaction" else case["table"]
    best, best3 = {}, {}
    for row in rows:
        ge3 = row_items(case, row) >= 3
        if case["surface"] == "transaction":
            s = set(row); cand = collections.Counter(i for x in s for i in inv.get(x, ()))
            js = {("p", i): k / len(s | tsets[i]) for i, k in cand.items()}
        elif case["source_type"] != "open":
            items = [(k, v) for k, v in row.items() if v is not None]; cand = collections.Counter(i for kv in items for i in ainv.get(kv, ()))
            js = {("a", i): k / max(1, len(items) + sum(v is not None for v in tattr[i].values()) - k) for i, k in cand.items()}
        else:
            vals = set(cnorm(v) for v in row.values() if v is not None); cand = set(i for v in vals for i in oinv.get(v, ()))
            js = {("o", i): (len(vals & orows[i]) / len(vals | orows[i]) if (vals | orows[i]) else 0.0) for i in cand}
        for key, j in js.items():
            if j > best.get(key, 0.0): best[key] = j
            if ge3 and j > best3.get(key, 0.0): best3[key] = j
    return best, best3


def plan_drop(case_bests, fam_of):
    """case_bests: list of best-dicts. Returns (drop_families, per-case stats) — ties at each case's max (eps 1e-9)."""
    drop, stats = set(), []
    for best in case_bests:
        mx = max(best.values(), default=0.0)
        tied = {k for k, j in best.items() if j >= mx - 1e-9} if mx > 0 else set()
        fams = {fam_of(k) for k in tied}
        drop |= fams
        stats.append({"max_before": round(mx, 4), "tied_records": len(tied), "tied_families": len(fams)})
    return drop, stats


def after_drop(best, best3, fam_of, drop):
    a = max((j for k, j in best.items() if fam_of(k) not in drop), default=0.0)
    b = max((j for k, j in best3.items() if fam_of(k) not in drop), default=0.0)
    return round(a, 4), round(b, 4)


def main(up, sf, tp, g2, h1out, out, famhashes):
    sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
    sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
    import g2_det5 as G, build_bundle as BB, pandas as pd, ijson
    from c27.parse import parse_dsld_label, parse_fdc_ingredients
    H = os.path.expanduser("~/c27_data")
    cases_path = f"{h1out}/h1render_dev_cases.json"; pk = json.load(open(f"{h1out}/h1render_packet.json"))
    cases_sha = hashlib.sha256(open(cases_path, "rb").read()).hexdigest(); assert pk["cases_file_sha256"] == cases_sha
    flagged = [c for c in json.load(open(cases_path)) if c["role"] == "neighbour" and sh(c["family_id"]) in set(famhashes)]
    assert {sh(c["family_id"]) for c in flagged} == set(famhashes), "flagged family hash not among neighbour cases"
    fams = {str(f["family_id"]): f for f in json.load(open(sf))["families"]}; tpa = json.load(open(tp))
    train = {k for k, f in fams.items() if f["forced"] == "TRAIN"} | set(map(str, tpa["TRAIN"])); pilot = set(map(str, tpa["PILOT"]))
    base_exc = open(os.environ["C27_G2_EXCLUDE"], "rb").read()
    assert hashlib.sha256(base_exc).hexdigest() == os.environ["C27_G2_EXCLUDE_SHA256"]
    base_fams = [str(x) for x in json.loads(base_exc)["families"]]
    trainside = (train | pilot) - set(base_fams)
    filt = json.load(open(f"{g2}/trainside_filter.json")); dropP = set(map(str, filt["drop_products"])); dropF = set(map(str, filt["drop_open_families"]))
    fam_rec = {}
    for p in [f"{H}/fam/union/families_union_dsld_fdc.parquet"]:
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            if fid in trainside and fams[fid]["source_type"] != "open": fam_rec[rid] = fid
    tunits = {}
    for l in open(up):
        u = json.loads(l); f = str(u["family_id"])
        if u["source_type"] == "open" and f in trainside and f not in dropF: tunits[f] = u["tables"]
    need = {r for r in fam_rec if r.startswith(("dsld:", "fdc:")) and r not in dropP}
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
    keys = sorted(raw); pkeys = [r for r in keys if len(raw[r]["full"]) >= 1]
    tsets = [set(raw[r]["full"]) for r in pkeys]; inv = collections.defaultdict(list)
    for i, s_ in enumerate(tsets):
        for x in s_: inv[x].append(i)
    tattr = [raw[r]["attr"] for r in keys]; ainv = collections.defaultdict(list)
    for i, a in enumerate(tattr):
        for k, v in a.items():
            if v is not None: ainv[(k, v)].append(i)
    CAP = 50000; orows, ofam = [], []
    for f, tabs in sorted(tunits.items()):
        for ti, t in enumerate(tabs):
            rows = t["rows"]
            if len(rows) > CAP:
                idx = sorted(range(len(rows)), key=lambda i: hashlib.sha256(f"c27-h1n:{f}|{ti}|{i}".encode()).digest())[:CAP]; rows = [rows[i] for i in sorted(idx)]
            for rr in rows: orows.append(set(G.cnorm5(x) for x in rr if x is not None)); ofam.append(f)
    oinv = collections.defaultdict(list)
    for i, ov in enumerate(orows):
        for v in ov: oinv[v].append(i)
    fam_of = lambda k: fam_rec[pkeys[k[1]]] if k[0] == "p" else (fam_rec[keys[k[1]]] if k[0] == "a" else ofam[k[1]])
    bests = [per_record_best(c, tsets, inv, tattr, ainv, orows, oinv, G.cnorm5) for c in flagged]
    drop, stats = plan_drop([b for b, _ in bests], fam_of)
    drop_train, drop_pilot = drop & train, drop & pilot
    recs = []
    for c, (b, b3), st in zip(flagged, bests, stats):
        a, a3 = after_drop(b, b3, fam_of, drop)
        recs.append(dict(st, family_hash=sh(c["family_id"]), group=c["group"], case_sha256=c["sha256"], max_after=a, ge3_max_after=a3,
                         ge3_max_before=round(max(b3.values(), default=0.0), 4)))
    os.makedirs(out, mode=0o700, exist_ok=True)
    fp = f"{out}/TRAIN_DROP_FAMILIES.json"; assert not os.path.exists(fp), "refusing to overwrite"
    new = sorted(drop_train - set(base_fams))
    dobj = {"kind": KIND, "decision": "D011-50 (Oliver t119u) + D011-34 base", "base_exclusion_sha256": os.environ["C27_G2_EXCLUDE_SHA256"],
            "families": sorted(set(base_fams) | set(new)), "base_families_n": len(base_fams), "new_train_families_n": len(new),
            "note": "TRAIN-render-only exclusion (pass via C27_G2_EXCLUDE to train_render); DEV/HOLD use the D011-34 base file; frozen split unchanged"}
    json.dump(dobj, open(fp, "w"), indent=1, sort_keys=True); os.chmod(fp, 0o600)
    summ = {"kind": "C27_H1R_TRAIN_DROP_SUMMARY", "cases_file_sha256": cases_sha, "flagged_family_hashes": sorted(famhashes),
            "code_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
            "drop_families_file_sha256": hashlib.sha256(open(fp, "rb").read()).hexdigest(),
            "tied_families_total": len(drop), "tied_train_families": len(drop_train), "tied_pilot_families_not_trained": len(drop_pilot),
            "new_train_families_excluded": len(new), "new_train_family_hashes": [sh(f) for f in new], "cases": recs}
    sp = f"{out}/TRAIN_DROP_SUMMARY.json"; json.dump(summ, open(sp, "w"), indent=1, sort_keys=True); os.chmod(sp, 0o600)
    print(json.dumps({k: v for k, v in summ.items() if k != "cases"})); [print(json.dumps(r)) for r in recs]


if __name__ == "__main__":
    if len(sys.argv) < 8:
        print(__doc__, file=sys.stderr); sys.exit(1)
    main(*sys.argv[1:7], sys.argv[7:])
