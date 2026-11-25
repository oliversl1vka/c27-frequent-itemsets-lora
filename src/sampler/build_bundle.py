"""D010 SM-3: build sampler units for every eligible (unforced) and PILOT family in manifests/split_families.json, outcome-blind,
before assign-split. Runs on the Hub. Output: ~/c27_data/bundle/units.jsonl (+ units_manifest.json: per-family sha256 of the unit
line, aggregate counts). No ids or rows are printed. Usage: build_bundle.py split_families.json OUTDIR"""
import json, sys, os, re, csv, io, math, glob, hashlib, zipfile, collections, unicodedata
H = os.path.expanduser("~/c27_data")
sys.path.insert(0, os.path.expanduser("~/c27_ops/openl_run/src")); sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from families.open_l.tables import read_table
import families as _fam_pkg
_fam_pkg.__path__.append(os.path.expanduser("~/c27_ops/openb_run/src/families"))
from families.open_b.tables import read_text_table, TEXT_EXT, SKIP_NAME_PARTS
def _df_rows(df):
    hdr = tuple(str(c) for c in df.columns)
    rows = [tuple(None if (v is None or (isinstance(v, float) and v != v)) else str(v) for v in r) for r in df.itertuples(index=False, name=None)]
    return hdr, rows
def read_fallback(path):
    """UCI zip archives and irregular CSVs: the open_b reader (the one the family build used); largest text member of a zip."""
    if path.suffix.casefold() == ".zip":
        z = zipfile.ZipFile(path)
        mem = [i for i in z.infolist() if not i.is_dir() and os.path.splitext(i.filename)[1].casefold() in TEXT_EXT
               and not any(x in i.filename.casefold() for x in SKIP_NAME_PARTS)]
        if not mem: raise ValueError("zip without text table")
        m = sorted(mem, key=lambda i: (-i.file_size, i.filename))[0]
        df, _ = read_text_table(z.read(m), os.path.splitext(m.filename)[1].casefold())
    else:
        df, _ = read_text_table(path.read_bytes(), path.suffix.casefold())
    return _df_rows(df)
import c27.parse as _parse
PIN = "93f16cd7ecbe83209cf9bd9f66b1ba2711445f823d0ec8265e1755fbc8d97100"  # TASK_SPEC_G1a_v1 §1
from c27.parse import parse_dsld_label, parse_fdc_ingredients

def _assert_parse_pin():
    if os.environ.get("C27_SKIP_PARSE_PIN") == "1":
        return
    assert hashlib.sha256(open(_parse.__file__, "rb").read()).hexdigest() == PIN, "parse.py is not the G1a-pinned version"

_assert_parse_pin()  # import-time pin kept (h1render_prep imports this module); C27_SKIP_PARSE_PIN=1 is for synthetic tests only
_prep_mode = "bb"
_prep_fn = None
_prep_code_path = __file__

def prep_table(headers, rows, stats):
    """TASK_SPEC §3 + §3.5 steps 1-3 on the full table -> (cols, rows) or None."""
    return _prep_table_impl(headers, rows, stats)

from pathlib import Path
MISSING = {"", "?", "n/a", "na", "null", "none", "-"}
ID_RE = re.compile(r"(^|[_\s.])(id|uuid|guid|key|code|nr|no|number|index)$", re.I)
TOTAL = {"total", "sum", "all", "totals", "celkem", "gesamt", "insgesamt", "summe", "totale", "totaal", "suma", "razem", "σύνολο"}
YEAR = re.compile(r"^(19|20)\d{2}$")
def nfc(s): return unicodedata.normalize("NFC", s).strip()
def sig3(x):
    if x == 0 or not math.isfinite(x): return x
    return round(x, -int(math.floor(math.log10(abs(x)))) + 2)
def fmt(x): return ("%g" % x)

def _prep_table_bb(headers, rows, stats):
    if not rows or len(headers) < 2: stats["tab_too_small"] += 1; return None
    hdr = [nfc(str(h)) for h in headers]
    if sum(bool(YEAR.match(h)) for h in hdr) >= 0.5 * len(hdr): stats["tab_crosstab"] += 1; return None
    cols = list(zip(*rows)) if rows else []
    clean = []
    for c in cols:
        v = [None if (x is None or str(x).strip().casefold() in MISSING) else nfc(str(x)) for x in c]
        clean.append(v)
    for v in clean:
        if any(x is not None and x.casefold() in TOTAL for x in v): stats["tab_totals_row"] += 1; return None
    keep_c, keep_v = [], []
    for h, v in zip(hdr, clean):
        nm = [x for x in v if x is not None]; d = set(nm)
        if len(d) < 2: stats["col_constant"] += 1; continue
        if ID_RE.search(h) or (len(nm) >= 20 and len(d) / len(nm) >= 0.9 and not _numeric(d)): stats["col_idlike"] += 1; continue
        if len(d) > 20:
            if not _numeric(d): stats["col_card_gt20"] += 1; continue
            f = sorted(float(x) for x in nm); n = len(f)
            edges = sorted(set(sig3(f[min(n - 1, int(q * n))]) for q in (0.25, 0.5, 0.75)) | {sig3(f[0]), sig3(f[-1])})
            if len(edges) < 2: stats["col_constant"] += 1; continue
            def lab(x, e=edges):
                x = float(x)
                for a, b in zip(e[:-2], e[1:-1]):
                    if x < b: return f"[{fmt(a)},{fmt(b)})"
                return f"[{fmt(e[-2])},{fmt(e[-1])}]"
            v = [None if x is None else lab(x) for x in v]; stats["col_binned"] += 1
            if ID_RE.search(h): continue
        v = [None if (x is not None and len(f"{h}={x}") > 64) else x for x in v]
        if len({x for x in v if x is not None}) < 2: stats["col_constant"] += 1; continue
        keep_c.append(h); keep_v.append(v)
    if len(keep_c) < 3: stats["tab_lt3_cols"] += 1; return None
    return keep_c, [list(r) for r in zip(*keep_v)]

_prep_table_impl = _prep_table_bb

def _g2_dir():
    return os.path.expanduser(os.environ.get("C27_G2_DIR", "~/c27_ops/g2"))

def _load_det_prep():
    g2 = _g2_dir()
    if g2 not in sys.path:
        sys.path.insert(0, g2)
    import g2_prep_det as _g2pd
    path = os.path.realpath(_g2pd.__file__)
    if path.endswith(".pyc"):
        path = path[:-1]
    return _g2pd.prep_table_det, path

def set_prep(fn):
    global _prep_fn, _prep_mode, _prep_code_path, _prep_table_impl
    if fn is _prep_table_bb or getattr(fn, "__name__", None) == "_prep_table_bb":
        _prep_fn = _prep_table_bb
        _prep_table_impl = _prep_table_bb
        _prep_mode = "bb"
        _prep_code_path = __file__
    else:
        _prep_fn = fn
        _prep_table_impl = fn
        _prep_mode = "det"
        path = getattr(fn, "__prep_code_path__", None)
        if path:
            _prep_code_path = path
        else:
            _prep_code_path = _load_det_prep()[1]

def _init_prep_from_env():
    global _prep_code_path
    if os.environ.get("C27_PREP") == "det":
        fn, path = _load_det_prep()
        fn.__prep_code_path__ = path
        set_prep(fn)
        _prep_code_path = path
    else:
        set_prep(_prep_table_bb)

_init_prep_from_env()

def _numeric(d):
    try: [float(x) for x in d]; return True
    except ValueError: return False
def read_w2(path):
    raw = open(path, "rb").read()
    try: txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError: txt = raw.decode("cp1252", errors="replace")
    best = max([",", ";", "\t", "|"], key=lambda d: txt[:20000].splitlines()[0].count(d) if txt else 0)
    rd = list(csv.reader(io.StringIO(txt), delimiter=best)); return tuple(rd[0]), [tuple(r) for r in rd[1:] if len(r) == len(rd[0])]
def open_paths():
    P = {}
    m = json.load(open(f"{H}/raw/open/acquisition_manifest.json")); m = m["records"] if isinstance(m, dict) else m
    for r in m: P[str(r["record_id"]).casefold()] = (Path(f"{H}/raw/open") / r["path"], "w1")
    for c in json.load(open(f"{H}/raw_b/open/open_manifest.json"))["candidates"]:
        for f in c.get("files") or []:
            if f.get("role") == "data" and f.get("status") == "ok": P.setdefault(str(c["record_id"]).casefold(), (Path(f"{H}/raw_b/open") / f["path"], "w1b"))
    for mf in glob.glob(f"{H}/raw_w2/manifest_*.json"):
        m2 = json.load(open(mf)); m2 = m2.get("records", list(m2.values()) if all(isinstance(v, dict) for v in m2.values()) else []) if isinstance(m2, dict) else m2
        for r in m2:
            if isinstance(r, dict) and r.get("path"): P[r["record_id"]] = (Path(f"{H}/raw_w2") / r["path"], "w2")
    return P
def feasible(u):
    """D010 FE-1 case feasibility (outcome-blind)."""
    if u["source_type"] == "open": return any(len(t["cols"]) >= 3 and len(t["rows"]) >= 5 for t in u["tables"])
    P2 = u["products"]; by = collections.Counter(p["cat"] for p in P2 if p["tx"])
    cols = {k for p in P2 for k in p["attr"]}
    at = len(P2) >= 5 and sum(2 <= len({p["attr"].get(k) for p in P2 if p["attr"].get(k) is not None}) <= 20 for k in cols) >= 3
    return any(v >= 5 for v in by.values()) or at


def build_dsld_product(d):
    cap, _, _ = parse_dsld_label(d)
    g = lambda x, k="langualCodeDescription": (nfc(x.get(k)) if isinstance(x, dict) and x.get(k) else None)
    first = lambda L, k=None: (g(L[0], k) if (L and k) else (nfc(L[0]) if L and isinstance(L[0], str) else None))
    return {
        "cat": g(d.get("productType") or {}),
        "tx": cap,
        "attr": {
            "product_form": g(d.get("physicalState") or {}),
            "product_type": g(d.get("productType") or {}),
            "target_group": first(d.get("targetGroups") or []),
            "claim": first(d.get("claims") or [], "langualCodeDescription"),
            "user_group": first(d.get("userGroups") or [], "langualCodeDescription"),
        },
    }


def build_fdc_product(it):
    cap, _, _ = parse_fdc_ingredients(it.get("ingredients"))
    s = lambda x: (nfc(str(x)) if x not in (None, "") else None)
    return {
        "cat": s(it.get("brandedFoodCategory")),
        "tx": cap,
        "attr": {
            "category": s(it.get("brandedFoodCategory")),
            "serving_unit": s(it.get("servingSizeUnit")),
            "market_country": s(it.get("marketCountry")),
            "data_source": s(it.get("dataSource")),
            "household_unit": s((it.get("householdServingFullText") or "").split(" ")[-1] or None),
        },
    }


def main(sf, out):
    _assert_parse_pin()
    os.makedirs(out, exist_ok=True); stats = collections.Counter()
    prep_fn = _prep_fn if _prep_fn is not None else _prep_table_impl
    fam = [f for f in json.load(open(sf))["families"] if f["forced"] in (None, "PILOT")]
    want = {f["family_id"]: f for f in fam}
    import pandas as pd
    members = collections.defaultdict(list)
    for p in [f"{H}/fam/union/families_union_open.parquet", f"{H}/fam/union/families_union_dsld_fdc.parquet", f"{H}/fam/w2/families_w2.parquet"]:
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id, d.family_id):
            if fid in want: members[fid].append(rid)
    for fid in members: members[fid] = sorted(set(members[fid]))
    P = open_paths()
    need_dsld = {r.split(":", 1)[1] for f in fam if f["source_type"] != "open" for r in members[f["family_id"]] if r.startswith("dsld:")}
    need_fdc = {r.split(":", 1)[1] for f in fam if f["source_type"] != "open" for r in members[f["family_id"]] if r.startswith("fdc:")}
    prod = {}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip")
    for i in need_dsld:
        d = json.loads(z.read(f"DSLD-full-database-JSON/{i}.json"))
        prod["dsld:" + i] = build_dsld_product(d)
    stats["dsld_products"] = len(prod)
    if need_fdc:
        import ijson
        z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
        with z2.open(z2.namelist()[0]) as fh:
            for it in ijson.items(fh, "BrandedFoods.item"):
                k = str(it.get("fdcId"))
                if k not in need_fdc: continue
                prod["fdc:" + k] = build_fdc_product(it)
    stats["products_total"] = len(prod)
    man, feas = {}, []
    with open(f"{out}/units.jsonl", "w") as fo:
        for f in sorted(fam, key=lambda x: x["family_id"]):
            fid, st = f["family_id"], f["source_type"]
            if st == "open":
                tabs = []
                for rid in members[fid]:
                    pth = P.get(rid) or P.get(rid.casefold())
                    if not pth or not pth[0].exists(): stats["open_missing_file"] += 1; continue
                    try: h, r = (read_w2(pth[0]) if pth[1] == "w2" else read_table(pth[0]))
                    except Exception:
                        try: h, r = read_fallback(pth[0]); stats["open_read_fallback"] += 1
                        except Exception: stats["open_read_error"] += 1; continue
                    t = prep_fn(h, r, stats)
                    if t: tabs.append({"cols": t[0], "rows": t[1]})
                unit = {"family_id": fid, "source_type": st, "tables": tabs}; stats["open_units_with_table"] += bool(tabs)
            else:
                P2 = [prod[r] for r in members[fid] if r in prod]; stats["prod_missing"] += sum(r not in prod for r in members[fid])
                unit = {"family_id": fid, "source_type": st, "products": P2}
            line = json.dumps(unit, ensure_ascii=False, separators=(",", ":")); fo.write(line + "\n")
            man[fid] = hashlib.sha256(line.encode()).hexdigest(); stats[f"units_{st}"] += 1
            if feasible(unit): feas.append(fid); stats[f"feasible_{st}"] += 1
    prep_sha = hashlib.sha256(open(_prep_code_path, "rb").read()).hexdigest()
    json.dump({"n_units": len(man), "unit_sha256": man, "prep": _prep_mode, "prep_code_sha256": prep_sha, "stats": dict(stats)}, open(f"{out}/units_manifest.json", "w"))
    json.dump({"feasible_family_ids": sorted(feas)}, open(f"{out}/feasible.json", "w"))
    print(json.dumps({"n_units": len(man), "stats": dict(stats)}))
if __name__ == "__main__": main(sys.argv[1], sys.argv[2])
