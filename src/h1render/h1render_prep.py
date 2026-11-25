"""D011-6 H1-render preparation (Hub; the packet is aggregates and hashes only, no rows). Plan §8 H1-render: 10 rendered DEV examples
checked against raw records (2 per source×surface group) + neighbour review (closest TRAIN-side neighbour for 20 DEV cases).
Packet rules (plan §9.1): reviewer prompts contain no row-level data, so render-vs-raw is checked by code and reported as booleans
and counts. DEV cases are drawn with the frozen sampler draw() and a fixed public key (H1-render sample, not the P1 DEV set).
TRAIN-side = TRAIN + PILOT after the G2 filter. Open TRAIN tables are capped at 50,000 prepped rows each (smallest
sha256("c27-h1n:"+rid+"|"+i)); this is a disclosed approximation for the neighbour search only.
Usage: h1render_prep.py units.jsonl split_families.json train_pilot_assigned.json dev_assigned.json g2_dir OUTDIR [--provisional-dryrun]"""
import sys, os, json, hashlib, collections, zipfile, hmac
from multiprocessing import Pool
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
import sampler as S, g2_det5 as G, g2_consensus as C
import g2_prep_det as G2PREP
from c27.parse import parse_dsld_label, parse_fdc_ingredients
from datetime import datetime
H = os.path.expanduser("~/c27_data"); KEY = b"c27-h1render-dev-v1"; CAP = 50000
_REFUSE_G2 = "REFUSE: G2 v5 det+verify results missing, failing, or not from the same run"
_REFUSE_PROV = "REFUSE: G2 not PASS (PROVISIONAL)"
import build_bundle as BB


def _load_g2_exclusion():
    path = os.environ.get("C27_G2_EXCLUDE", "").strip()
    sha_env = os.environ.get("C27_G2_EXCLUDE_SHA256", "").strip()
    if not path and not sha_env:
        return None
    if bool(path) != bool(sha_env):
        print("REFUSE: C27_G2_EXCLUDE and C27_G2_EXCLUDE_SHA256 must both be set or both unset", flush=True)
        sys.exit(2)
    if not os.path.isfile(path):
        print(f"REFUSE: C27_G2_EXCLUDE file missing: {path}", flush=True)
        sys.exit(2)
    raw = open(path, "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != sha_env:
        print("REFUSE: C27_G2_EXCLUDE sha256 mismatch", flush=True)
        sys.exit(2)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        print("REFUSE: C27_G2_EXCLUDE JSON malformed", flush=True)
        sys.exit(2)
    fams = obj.get("families")
    if not isinstance(fams, list) or not fams or not all(isinstance(x, str) for x in fams):
        print("REFUSE: C27_G2_EXCLUDE families must be a non-empty list of strings", flush=True)
        sys.exit(2)
    return {"families": [str(x) for x in fams], "families_n": len(fams)}


def g2_guard(g2, provisional_dryrun=False):
    det = json.load(open(f"{g2}/g2_det_result.json")); ver = json.load(open(f"{g2}/g2_verify_result.json")); filt = json.load(open(f"{g2}/trainside_filter.json"))
    fsha = hashlib.sha256(open(f"{g2}/trainside_filter.json", "rb").read()).hexdigest()
    det5_path = os.path.realpath(G.__file__)
    if det5_path.endswith(".pyc"):
        det5_path = det5_path[:-1]
    if not (det["counts"].get("G2_DET_STOPS_ZERO") == 1 and ver["counts"].get("G2_VERIFY_ZERO") == 1 and det["nonce"] == ver["nonce"] == filt["nonce"]
            and det["filter_sha256"] == ver["filter_sha256"] == fsha and filt.get("key_version") == "g2v5"
            and C.check_provisional(g2, det, ver, fsha, det5_path)):
        print(_REFUSE_G2); sys.exit(2)
    if not provisional_dryrun and not C.check_consensus(g2, det, ver, fsha, det5_path):  # D011-36: pass code dir (was always False)
        print(_REFUSE_PROV); sys.exit(2)
    return det, ver, filt, fsha


def _provisional_dryrun_write(script, counts):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    d = os.path.join(os.path.expanduser("~"), "c27_dryrun", f"{script}_{stamp}")
    os.makedirs(d, mode=0o700)
    payload = dict(counts); payload["mode"] = "PROVISIONAL_DRYRUN"
    p = os.path.join(d, "counts.json")
    with open(p, "w") as f: json.dump(payload, f)
    os.chmod(p, 0o600)


def sh(s): return hashlib.sha256(s.encode()).hexdigest()[:16]
_P = None
def prepped(arg):
    rid, cap = arg
    global _P
    if _P is None: _P = BB.open_paths()
    pth = _P.get(rid) or _P.get(rid.casefold())
    if not pth or not pth[0].exists(): return rid, None
    try: h, r = (BB.read_w2(pth[0]) if pth[1] == "w2" else BB.read_table(pth[0]))
    except Exception:
        try: h, r = BB.read_fallback(pth[0])
        except Exception: return rid, None
    try: t = G2PREP.prep_table_det(h, r, collections.Counter())
    except Exception: t = None
    if not t: return rid, None
    cols, rows = t
    if cap and len(rows) > CAP:
        idx = sorted(range(len(rows)), key=lambda i: hashlib.sha256(f"c27-h1n:{rid}|{i}".encode()).digest())[:CAP]; rows = [rows[i] for i in sorted(idx)]
    return rid, (list(cols), [list(x) for x in rows])
def main(up, sf, tp, dp, g2, out, provisional_dryrun=False):
    import pandas as pd
    det, ver, filt, fsha = g2_guard(g2, provisional_dryrun)
    if not provisional_dryrun:
        os.makedirs(out, exist_ok=True); os.chmod(out, 0o700)
    C = collections.Counter()
    fams = {str(f["family_id"]): f for f in json.load(open(sf))["families"]}; tpa = json.load(open(tp)); dev = set(map(str, json.load(open(dp))["DEV"]))
    trainside = {k for k, f in fams.items() if f["forced"] == "TRAIN"} | set(map(str, tpa["TRAIN"])) | set(map(str, tpa["PILOT"]))
    exc = _load_g2_exclusion()
    if exc:
        exc_f = set(exc["families"])
        trainside -= exc_f
        dev -= exc_f
        C["excluded_families_n"] = exc["families_n"]
    assert not (dev & trainside)
    dropP = set(map(str, filt["drop_products"])); dropF = set(map(str, filt["drop_open_families"]))
    members = collections.defaultdict(list)
    for p in [f"{H}/fam/union/families_union_open.parquet", f"{H}/fam/union/families_union_dsld_fdc.parquet", f"{H}/fam/w2/families_w2.parquet"]:
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            if fid in dev or fid in trainside: members[fid].append(rid)
    # ---- draw DEV cases: 6 per (source, surface) group: 2 render check + 4 neighbour review
    units, tunits = [], {}
    for l in open(up):
        u = json.loads(l); u["family_id"] = str(u["family_id"])
        if u["family_id"] in dev: units.append(u)
        elif u["source_type"] == "open" and u["family_id"] in trainside and u["family_id"] not in dropF: tunits[u["family_id"]] = u["tables"]
    order = sorted(units, key=lambda u: hmac.new(KEY, u["family_id"].encode(), hashlib.sha256).hexdigest())
    groups = [("open", "attribute"), ("dsld", "transaction"), ("dsld", "attribute"), ("fdc", "transaction"), ("fdc", "attribute")]
    cases = []
    for st, sf_ in groups:
        got = 0
        for u in order:
            if got >= 6 or u["source_type"] != st: continue
            for j in range(20):
                c, r = S.draw(u, KEY, j, sf_)
                if c is not None:
                    c["family_id"] = u["family_id"]; c["role"] = "render" if got < 2 else "neighbour"; c["group"] = f"{st}|{sf_}"; cases.append(c); got += 1; break
        C[f"cases_{st}_{sf_}"] = got
    if not provisional_dryrun:
        json.dump(cases, open(f"{out}/h1render_dev_cases.json", "w")); os.chmod(f"{out}/h1render_dev_cases.json", 0o600)
        for _lp in (os.path.expanduser("~/c27_ops/ledger"), os.path.join(os.path.dirname(__file__), "..", "ledger")):
            if os.path.isdir(_lp):
                sys.path.insert(0, os.path.abspath(_lp)); break
        import devtest_ledger
        _cases_path = f"{out}/h1render_dev_cases.json"
        devtest_ledger.record("DEV", "h1render_prep", "D011-8", len(cases),
            hashlib.sha256(open(_cases_path, "rb").read()).hexdigest(),
            hashlib.sha256(open(__file__, "rb").read()).hexdigest())
    # ---- raw products for the DEV case families and all TRAIN-side product families
    need = {r for f in {c["family_id"] for c in cases} | {x for x in trainside if fams[x]["source_type"] != "open"} for r in members[f] if fams[f]["source_type"] != "open"}
    need = {r for r in need if r.startswith(("dsld:", "fdc:"))}
    raw = {}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip"); g = lambda x, k="langualCodeDescription": (BB.nfc(x.get(k)) if isinstance(x, dict) and x.get(k) else None)
    for r in (x for x in need if x.startswith("dsld:")):
        try: d = json.loads(z.read(f"DSLD-full-database-JSON/{r.split(':',1)[1]}.json"))
        except KeyError: continue
        cap, full, _ = parse_dsld_label(d); first = lambda L, k=None: (g(L[0], k) if (L and k) else (BB.nfc(L[0]) if L and isinstance(L[0], str) else None))
        raw[r] = {"tx": cap, "full": full, "attr": {"product_form": g(d.get("physicalState") or {}), "product_type": g(d.get("productType") or {}),
                  "target_group": first(d.get("targetGroups") or []), "claim": first(d.get("claims") or [], "langualCodeDescription"),
                  "user_group": first(d.get("userGroups") or [], "langualCodeDescription")}}
    import ijson
    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:" + str(it.get("fdcId"))
            if r not in need: continue
            cap, full, _ = parse_fdc_ingredients(it.get("ingredients")); s = lambda x: (BB.nfc(str(x)) if x not in (None, "") else None)
            raw[r] = {"tx": cap, "full": full, "attr": {"category": s(it.get("brandedFoodCategory")), "serving_unit": s(it.get("servingSizeUnit")),
                      "market_country": s(it.get("marketCountry")), "data_source": s(it.get("dataSource")),
                      "household_unit": s((it.get("householdServingFullText") or "").split(" ")[-1] or None)}}
    C["raw_products_loaded"] = len(raw)
    # ---- open prepped tables (DEV case families + TRAIN-side)
    devo = {r for f in {c["family_id"] for c in cases if c["source_type"] == "open"} for r in members[f]}
    orecs = sorted(devo)  # DEV render trace only, via the bundle's own reader chain; TRAIN-side neighbours come from units.jsonl (V5)
    with Pool(48) as pool: OT = dict(pool.map(prepped, [(r, False) for r in orecs], chunksize=1))
    C["open_tables_read"] = sum(v is not None for v in OT.values()); C["open_tables_unread"] = sum(v is None for v in OT.values())
    # ---- render-vs-raw checks (by code)
    render = []
    for c in cases:
        if c["role"] != "render": continue
        recs = members[c["family_id"]]; chk = {"case_sha256": c["sha256"], "group": c["group"], "n_rows": c["n_rows"], "gold_size": c["gold_size"], "gold_bin": c["gold_bin"],
                                              "family_hash": sh(c["family_id"]), "n_family_records": len(recs)}
        if c["surface"] == "transaction":
            rawsets = [raw[r]["tx"] for r in recs if r in raw]
            chk["rows_traced_to_raw_record"] = sum(any(row == rs for rs in rawsets) for row in c["rows"]); chk["rows_total"] = len(c["rows"])
        elif c["source_type"] != "open":
            rawattr = [raw[r]["attr"] for r in recs if r in raw]
            chk["rows_traced_to_raw_record"] = sum(any(all(a.get(k) == v for k, v in row.items()) for a in rawattr) for row in c["table"]); chk["rows_total"] = len(c["table"])
        else:
            n = 0
            for row in c["table"]:
                ok = False
                for r in recs:
                    t = OT.get(r)
                    if not t: continue
                    cols, rows = t
                    if not all(k in cols for k in row): continue
                    ix = [cols.index(k) for k in row]; tgt = [row[k] for k in row]
                    if any([rr[i] for i in ix] == tgt for rr in rows): ok = True; break
                n += ok
            chk["rows_traced_to_raw_record"] = n; chk["rows_total"] = len(c["table"])
        rt = S.mine_agreed(S.parse_render(c["rendered"], c["surface"]), S.MINSUP, S.KMAX)
        chk["roundtrip_gold_equal"] = bool(rt[1] and S.gold_json(rt[0]) == c["gold"])
        chk["rendered_chars"] = len(c["rendered"]); chk["non_ascii_chars"] = sum(ord(x) > 127 for x in c["rendered"])
        chk["nfc_stable"] = __import__("unicodedata").normalize("NFC", c["rendered"]) == c["rendered"]
        render.append(chk)
    # ---- neighbour review: closest TRAIN-side neighbour per DEV case row
    tsets = [(r, set(v["full"])) for f in trainside if fams[f]["source_type"] != "open" for r in members[f] if (v := raw.get(r)) and r not in dropP and len(v["full"]) >= 1]
    inv = collections.defaultdict(list)
    for i, (_, s) in enumerate(tsets):
        for x in s: inv[x].append(i)
    tattr = [(r, raw[r]["attr"]) for f in trainside if fams[f]["source_type"] != "open" for r in members[f] if r in raw and r not in dropP]
    ainv = collections.defaultdict(list)
    for i, (_, a) in enumerate(tattr):
        for k, v in a.items():
            if v is not None: ainv[(k, v)].append(i)
    orows = []
    for f, tabs in sorted(tunits.items()):
        for ti, t in enumerate(tabs):
            rows = t["rows"]
            if len(rows) > CAP:
                idx = sorted(range(len(rows)), key=lambda i: hashlib.sha256(f"c27-h1n:{f}|{ti}|{i}".encode()).digest())[:CAP]; rows = [rows[i] for i in sorted(idx)]
            for rr in rows: orows.append((f"{f}#{ti}", t["cols"], rr))
    C["trainside_open_families_used"] = len(tunits); C["trainside_open_rows_indexed"] = len(orows)
    oinv = collections.defaultdict(list)
    for i, (_, cols, rr) in enumerate(orows):
        for v in set(G.cnorm5(x) for x in rr if x is not None): oinv[v].append(i)
    C["neighbour_index_products"] = len(tsets); C["neighbour_index_open_rows"] = len(orows)
    neigh = []
    for c in cases:
        if c["role"] != "neighbour": continue
        best = (0.0, None)
        if c["surface"] == "transaction":
            for row in c["rows"]:
                s = set(row); cand = collections.Counter(i for x in s for i in inv.get(x, ()))
                for i, k in cand.most_common(200):
                    j = k / len(s | tsets[i][1])
                    if j > best[0]: best = (j, tsets[i][0])
        elif c["source_type"] != "open":
            for row in c["table"]:
                items = [(k, v) for k, v in row.items() if v is not None]; cand = collections.Counter(i for kv in items for i in ainv.get(kv, ()))
                for i, k in cand.most_common(200):
                    na = sum(v is not None for v in tattr[i][1].values()); j = k / max(1, len(items) + na - k)
                    if j > best[0]: best = (j, tattr[i][0])
        else:
            for row in c["table"]:
                vals = set(G.cnorm5(v) for v in row.values() if v is not None)
                post = sorted((oinv.get(v, []) for v in vals), key=len)
                cand = collections.Counter(i for p in post[:3] for i in p[:200000])
                for i, k in cand.most_common(200):
                    ov = set(G.cnorm5(x) for x in orows[i][2] if x is not None); j = len(vals & ov) / len(vals | ov)
                    if j > best[0]: best = (j, orows[i][0])
        neigh.append({"case_sha256": c["sha256"], "group": c["group"], "n_rows": c["n_rows"], "family_hash": sh(c["family_id"]),
                      "nearest_trainside_row_jaccard": round(best[0], 4), "nearest_record_hash": sh(best[1]) if best[1] else None,
                      "nearest_is_exact_row": best[0] >= 0.9999})
    if provisional_dryrun:
        _provisional_dryrun_write("h1render_prep", dict(C)); print(json.dumps(dict(C))); return
    pk = {"gate": "H1-render", "sampler_key": KEY.decode(), "render_check": render, "neighbour_review": neigh, "counts": dict(C),
          "cases_file_sha256": hashlib.sha256(open(f"{out}/h1render_dev_cases.json", "rb").read()).hexdigest()}
    json.dump(pk, open(f"{out}/h1render_packet.json", "w"), indent=1, sort_keys=True); print(json.dumps(dict(C)))
if __name__ == "__main__":
    args = sys.argv[1:]
    dry = bool(args and args[-1] == "--provisional-dryrun")
    if dry: args = args[:-1]
    if len(args) != 6:
        print("usage: h1render_prep.py units.jsonl split_families.json train_pilot_assigned.json dev_assigned.json g2_dir OUTDIR [--provisional-dryrun]", file=sys.stderr); sys.exit(1)
    main(*args, provisional_dryrun=dry)
