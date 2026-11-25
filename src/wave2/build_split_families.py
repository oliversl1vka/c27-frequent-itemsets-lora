"""Build manifests/split_families.json (plan §3.4 step 5 input). Runs on the Hub; ids + flags only.
source_type: dsld | fdc | open. Eligible (thresholded, may become TEST_CAND): non-giant, non-pilot families that pass every screen
 - dsld/fdc: >=5 records, not D-15-touched; a family with both DSLD and FDC members (41 families) is typed dsld (keeps the D008 count 361).
 - open: wave-1 171 (pool_open_after_mc.json) + wave-2 families passing PL-1, MC and the two-classifier licence audit (all members ALLOWED).
forced: "PILOT" for pilot_only families; "TRAIN" for giant, <5-record DSLD/FDC and D-15-touched families (never TEST).
Excluded entirely (not listed): open families failing PL-1 / L4 / C26-1 / MC / licence, wave-2 families linked to wave-1.
Usage: python build_split_families.py OPEN_W1_JSON LICENCE_C2_JSON OUT"""
import json, sys, os, math, csv, glob, unicodedata, collections, hashlib, pandas as pd
H = os.path.expanduser("~/c27_data")
# D010 BG-1 family-level features (outcome-blind, computed for every listed family before any split exists)
def _recs(m): return m["records"] if isinstance(m, dict) and "records" in m else m
SHAPE, PUB = {}, {}
for mf in [f"{H}/raw/open/acquisition_manifest.json", f"{H}/raw_b/open/open_manifest.json"] + glob.glob(f"{H}/raw_w2/manifest_*.json"):
    for r in _recs(json.load(open(mf))):
        if not isinstance(r, dict) or "record_id" not in r: continue
        if r.get("publisher"): PUB[r["record_id"]] = unicodedata.normalize("NFKC", str(r["publisher"])).strip().casefold()
        if r.get("n_rows") is not None: SHAPE[r["record_id"]] = (r["n_rows"], r["n_cols"]); continue
        pth = r.get("path"); pth = pth if (pth and os.path.isabs(pth)) else os.path.join(os.path.dirname(mf), pth or "")
        try:
            with open(pth, newline="", encoding="utf-8-sig", errors="replace") as fh:
                rd = csv.reader(fh); hdr = next(rd); n = sum(1 for _ in rd)
            SHAPE[r["record_id"]] = (n, len(hdr))
        except Exception: pass
def open_feats(rids):
    sh = [SHAPE[r] for r in rids if r in SHAPE]
    f = {"log_n_records": math.log1p(len(rids))}
    if sh: f["log_rows"] = math.log1p(sum(a for a, _ in sh) / len(sh)); f["n_cols"] = sum(b for _, b in sh) / len(sh)
    return f
w1 = set(json.load(open(sys.argv[1]))["eval_usable_family_ids_after_mc"])
lic = json.load(open(sys.argv[2]))["results"]
s2 = json.load(open(f"{H}/fam/w2/screen_w2.json"))
f2 = pd.read_parquet(f"{H}/fam/w2/families_w2.parquet")
ok = {r["record_id"] for r in lic if r["verdict"] == "ALLOWED"}
cand = f2[f2.family_id.isin(set(s2["usable_family_ids"]))]
w2 = sorted(fid for fid, g in cand.groupby("family_id") if set(g.record_id) <= ok)
if os.environ.get("C27_FEAS_ALL_W2") == "1":  # feasibility pre-pass only (never the real split): all usable pre-licence families
    w2 = sorted(set(cand.family_id)); print("C27_FEAS_ALL_W2: licence filter OFF (feasibility pre-pass only)")
w2_train = sorted(set(f2.family_id[f2.giant & ~f2.links_wave1]))
u = pd.read_parquet(f"{H}/fam/union/families_union_dsld_fdc.parquet")
# D-15 hit families recomputed with the exact dsld_purge.py logic (that file stores aggregates only); must equal its count (2)
import hashlib
touched = set()
for fn in ("all", "main", "hub"):
    for v in json.load(open(f"{H}/c26bl/dsld_ids_c26_{fn}.json")).get("id_hashes_by_pattern", {}).values(): touched |= set(v)
_ds = u[u.source == "dsld"]
_hitrec = {r for r in _ds.record_id if hashlib.sha256(f"dsld:{int(r.split(':')[1])}".encode()).hexdigest()[:16] in touched}
_fo = pd.read_parquet(f"{H}/fam/dsld_fdc_v/formulas_dsld_fdc_v.parquet")
_tf = set(_fo[_fo.record_id.isin(_hitrec) & (_fo.n_items >= 3)].formula_id)
_same = set(_fo[_fo.formula_id.isin(_tf)].record_id)
hit = set(u.family_id[u.record_id.isin(_hitrec | _same)])
_pc = json.load(open(f"{H}/c26bl/dsld_purge.json"))["families_hit"]
assert len(hit) == _pc, f"D-15 hit families {len(hit)} != dsld_purge.json {_pc}"
g = u.groupby("family_id").agg(n=("record_id", "size"), d=("source", lambda s: (s == "dsld").any()), giant=("giant", "max"), pilot=("pilot_only", "max"))
fam = []
for fid, r in g.iterrows():
    st = "dsld" if r.d else "fdc"
    forced = "PILOT" if r.pilot else ("TRAIN" if (r.giant or r.n < 5 or fid in hit) else None)
    fam.append(dict(family_id=fid, source_type=st, forced=forced, features={"log_n_records": math.log1p(int(r.n))}))
uo = pd.read_parquet(f"{H}/fam/union/families_union_open.parquet")
for fid, gg in uo.groupby("family_id"):
    if fid in w1: fam.append(dict(family_id=fid, source_type="open", forced=None, features=open_feats(list(gg.record_id))))
    # other wave-1 open families (screen-excluded, giant or pilot-only) are not listed: unused in this split (conservative)
F2 = f2.groupby("family_id").record_id.apply(list).to_dict()
for fid in w2: fam.append(dict(family_id=fid, source_type="open", forced=None, features=open_feats(F2[fid])))
for fid in w2_train: fam.append(dict(family_id=fid, source_type="open", forced="TRAIN", features=open_feats(F2[fid])))
ids = [f["family_id"] for f in fam]; assert len(ids) == len(set(ids)), "family id collision"
# D010 FE-1: unforced families that are not case-feasible become forced TRAIN (reason recorded); asserted below
if len(sys.argv) > 4:
    FEAS = set(json.load(open(sys.argv[4]))["feasible_family_ids"])
    for f in fam:
        if f["forced"] is None and f["family_id"] not in FEAS: f["forced"] = "TRAIN"; f["forced_reason"] = "infeasible"
    assert all(f["family_id"] in FEAS for f in fam if f["forced"] is None)
# D010 PC-1..3 cumulative publisher cap: <= 40 TEST-eligible open families per publisher across all waves/batches, applied after
# FE-1. Family publisher = most frequent normalised publisher of its wave-2/backup records (ties: smallest sha256); wave-1
# OpenML/UCI families carry no publisher in their manifests and are each their own publisher (PC-2). Over-cap families -> forced
# TRAIN ("publisher_cap"), chosen by sha256("c27-pubcap:"+family_id) order, never by content.
CAP = 40
# PC-2 (ruling 05:52): wave-1 records use their own creator (OpenML creator / UCI creators, manifests/wave1_creators.json)
for x in json.load(open(os.path.expanduser("~/c27_ops/w2/wave1_creators.json"))):
    if x["creator"]: PUB[x["record_id"]] = x["creator"]
W1R = uo.groupby("family_id").record_id.apply(list).to_dict()
def fam_pub(fid):
    c = collections.Counter(PUB[r] for r in (F2.get(fid) or W1R.get(fid) or []) if r in PUB)
    if not c: return "self:" + fid
    top = max(c.values()); return min((p for p in c if c[p] == top), key=lambda p: hashlib.sha256(p.encode()).hexdigest())
bypub = collections.defaultdict(list)
for f in fam:
    if f["source_type"] == "open" and f["forced"] is None: bypub[fam_pub(f["family_id"])].append(f)
n_capped = 0
for p, L in bypub.items():
    for f in sorted(L, key=lambda f: hashlib.sha256(("c27-pubcap:" + f["family_id"]).encode()).hexdigest())[CAP:]:
        f["forced"] = "TRAIN"; f["forced_reason"] = "publisher_cap"; n_capped += 1
_pc = collections.Counter(fam_pub(f["family_id"]) for f in fam if f["source_type"] == "open" and f["forced"] is None)
assert max(_pc.values(), default=0) <= CAP
print(json.dumps(dict(publisher_cap=CAP, open_publishers=len(_pc), capped_to_train=n_capped, max_per_publisher=max(_pc.values(), default=0))))
fam.sort(key=lambda f: f["family_id"])
json.dump({"families": fam}, open(sys.argv[3], "w"), indent=0)
from collections import Counter
print(json.dumps(dict(total=len(fam), by={f"{a}|{b}": n for (a, b), n in Counter((f["source_type"], f["forced"]) for f in fam).items()},
                      open_w1=len(w1), open_w2_allowed=len(w2), open_w2_train_giant=len(w2_train),
                      open_with_shape=sum(1 for f in fam if f["source_type"] == "open" and "n_cols" in f["features"]))))
