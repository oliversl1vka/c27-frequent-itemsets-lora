"""Apply D007 MC (C26 blocklist) + AJ-2 + D-15 to the C27 union pools. Prints/writes aggregates and C27 record ids only.
Run on the Hub with ~/c27_data/venv-data."""
import os, re, sys, json, glob, hashlib, collections
import pandas as pd, pyarrow.parquet as pq
sys.path.insert(0, os.path.dirname(__file__)); from sig import sig
H = os.path.expanduser; D = H("~/c27_data"); OUT = os.environ.get("MATCH_OUT", f"{D}/c26bl/match_result.json")
bls = [json.load(open(p)) for p in sys.argv[1:]]
T26 = []; seen = set()
for b in bls:
    for t in b["tables"]:
        if t["canon_sha"] in seen: continue
        seen.add(t["canon_sha"]); T26.append((t["canon_sha"], set(t["value_hashes"]) | set(t["header_hashes"])))
canon26 = {c for c, _ in T26}; inv = collections.defaultdict(list)
for i, (_, s) in enumerate(T26):
    for x in s: inv[x].append(i)
# C27 open records
u = pq.read_table(f"{D}/fam/union/families_union_open.parquet").to_pandas()
acq = {r["record_id"]: r for r in json.load(open(f"{D}/raw/open/acquisition_manifest.json"))["records"]}
cand = {c["record_id"]: c for c in json.load(open(f"{D}/raw_b/open/open_manifest.json"))["candidates"]}
def load(rid):
    src, n = rid.split(":", 1)
    if src == "openml" and os.path.exists(f"{D}/raw_b/open/openml/{n}/dataset.pq"):
        return pd.read_parquet(f"{D}/raw_b/open/openml/{n}/dataset.pq").head(200000)
    if src == "uci":
        fs = sorted(glob.glob(f"{D}/raw_b/open/uci/{n}/*.csv"), key=os.path.getsize, reverse=True)
        if fs: return pd.read_csv(fs[0], dtype=str, nrows=200000, on_bad_lines="skip", encoding_errors="replace")
        zs = glob.glob(f"{D}/raw_b/open/uci/{n}/*.zip")
        if zs: return zip_tables(zs[0])
    a = acq.get(rid)
    if a and a.get("path"):
        p = a["path"] if os.path.isabs(a["path"]) else f"{D}/raw/open/{a['path']}"
        if p.endswith(".arff"):
            hdr, rows, data = [], [], False
            for line in open(p, errors="replace"):
                l = line.strip()
                if not l or l.startswith("%"): continue
                if not data:
                    if l.lower().startswith("@attribute"): hdr.append(re.split(r"\s+", l, maxsplit=2)[1].strip("'\""))
                    elif l.lower().startswith("@data"): data = True
                else:
                    rows.append([c.strip().strip("'\"") for c in l.split(",")])
                    if len(rows) >= 200000: break
            return pd.DataFrame([r[:len(hdr)] for r in rows if len(r) >= len(hdr)], columns=hdr)
    return None
def text_table(txt):
    lines = [l for l in txt.splitlines() if l.strip() and not l.lstrip().startswith(("%", "#"))][:200001]
    if len(lines) < 4: return None
    if any(l.lower().startswith("@relation") or l.lower().startswith("@attribute") for l in lines[:50]):
        hdr = [re.split(r"\s+", l.strip(), maxsplit=2)[1].strip("'\"") for l in lines if l.lower().startswith("@attribute")]
        i = next(k for k, l in enumerate(lines) if l.lower().startswith("@data")) + 1
        rows = [[c.strip().strip("'\"") for c in l.split(",")] for l in lines[i:]]
        return hdr, rows
    best = None
    for d in [",", ";", "\t", "|", None]:
        rows = [l.split(d) if d else l.split() for l in lines[:2000]]
        n = collections.Counter(len(r) for r in rows).most_common(1)[0]
        if n[0] >= 2 and n[1] >= 0.8 * len(rows) and (best is None or n[0] > best[1]): best = (d, n[0])
    if not best: return None
    d, k = best; rows = [[c.strip().strip("'\"") for c in (l.split(d) if d else l.split())] for l in lines]
    rows = [r for r in rows if len(r) == k]
    return rows[0], rows[1:]
def zip_tables(zp):
    import zipfile
    out = []
    with zipfile.ZipFile(zp) as z:
        for m in z.infolist():
            ext = os.path.splitext(m.filename)[1].lower()
            if m.is_dir() or m.file_size > 300 * 2**20 or ext not in (".data", ".csv", ".txt", ".tsv", ".arff", ".dat", ".test", ".train", ""): continue
            try: t = text_table(z.read(m).decode("utf-8", "replace"))
            except Exception: t = None
            if t: out.append(t)
    return out or None
def fmt(v):
    if v is None or (isinstance(v, float) and v != v): return ""
    if isinstance(v, float) and v.is_integer(): return str(int(v))
    return str(v)
cands, unread, stats = {}, [], collections.Counter()
for rid in sorted(u.record_id):
    try: df = load(rid)
    except Exception: df = None
    if df is None: unread.append(rid); continue
    parts = df if isinstance(df, list) else [([str(c) for c in df.columns], [[fmt(v) for v in r] for r in df.itertuples(index=False)])]
    t27 = set(); reasons = []
    for hd, rw in parts:
        s = sig(hd, rw); t27 |= set(s["value_hashes"]) | set(s["header_hashes"])
        if s["canon_sha"] in canon26: reasons.append(("a", None, 1.0))
    stats["read"] += 1
    hits = collections.Counter(i for x in t27 for i in inv.get(x, ()))
    for i, k in hits.items():
        n26 = len(T26[i][1])
        if n26 >= 8 and k / n26 >= 0.5: reasons.append(("b", i, round(k / n26, 3)))
        if len(t27) >= 8 and k >= 8 and k / len(t27) >= 0.5: reasons.append(("c", i, round(k / len(t27), 3)))
    name = str((cand.get(rid) or acq.get(rid) or {}).get("name", ""))
    if re.search(r"(?i)car.?insurance", name): reasons.append(("d", None, 1.0))
    if reasons: cands[rid] = reasons
AJ2 = {"openml:378", "openml:381", "openml:382", "uci:127"}
fam = dict(zip(u.record_id, u.family_id))
fam_x = {fam[r] for r in cands} | {fam[r] for r in AJ2 if r in fam} | {fam[r] for r in unread}
excl = sorted(u.record_id[u.family_id.isin(fam_x)])
res = dict(n_c26_tables=len(T26), n_c26_matchable=sum(len(s) >= 8 for _, s in T26), c27_open_records=len(u), read=stats["read"],
           unread=unread, candidates={r: [[a, (hashlib.sha256(T26[i][0].encode()).hexdigest()[:12] if i is not None else None), c] for a, i, c in v] for r, v in cands.items()},
           n_candidates=len(cands), by_rule=dict(collections.Counter(a for v in cands.values() for a in {x[0] for x in v})),
           aj2_present=sorted(AJ2 & set(u.record_id)), families_excluded=len(fam_x), records_excluded=len(excl), excluded_record_ids=excl)
json.dump(res, open(OUT, "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k not in ("candidates", "excluded_record_ids")}))
