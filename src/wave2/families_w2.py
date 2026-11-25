"""Wave-2 families (Hub), open_l rules unchanged: union-find over E_CONTENT, E_COLUMN_FINGERPRINT, E_SCHEMA (Jaccard>=0.80,
>=2 names), E_URL; joint with ALL wave-1 open records (raw + raw_b tables) and wave-1 union families, so a wave-2 table
linked to any wave-1 record lands in that family (fail closed: such families add no new family). Giant = >1% of a source.
Output: ~/c27_data/fam/w2/families_w2.parquet + stats json (ids/counts only)."""
import glob, json, os, sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
sys.path.insert(0, os.path.expanduser("~/c27_ops/openl_run/src"))
from families.open_l.tables import inspect_table
from families.open_l.graph import MergeGraph
from families.open_l.normalise import normalise_url, exclusion_reason, is_pilot_control
from families.open_l.build import component_is_giant, schema_similarity
import pyarrow as pa, pyarrow.parquet as pq
H = os.path.expanduser("~/c27_data")
def w1_path(rid):
    s, i = rid.split(":")
    for p in (f"{H}/raw/open/tables/{s}-{int(i):08d}.*", f"{H}/raw_b/open/{s}/{i}/*"):
        for f in sorted(glob.glob(p)): return f
def insp(a):
    rid, path = a
    try:
        t = inspect_table(Path(path)); return rid, (t.content_hash, t.column_fingerprint, tuple(sorted(t.schema_names)))
    except Exception: return rid, None
if __name__ == "__main__":
    w1 = pq.read_table(f"{H}/fam/union/families_union_open.parquet").to_pandas()
    man = [r for p in sorted(glob.glob(f"{H}/raw_w2/manifest_*.json")) for r in json.load(open(p))["records"]]
    skipped = Counter(); w2 = []
    for r in man:
        if r["status"] != "ok": skipped["download_" + r["reason"]] += 1; continue
        reason = exclusion_reason(source="eu", name=r["name"], tags=(), urls=(r["download_url"],))
        if reason: skipped[reason] += 1; continue
        w2.append(r)
    jobs = [(rid, w1_path(rid)) for rid in w1.record_id] + [(r["record_id"], f"{H}/raw_w2/{r['path']}") for r in w2]
    jobs = [j for j in jobs if j[1]]
    with ProcessPoolExecutor(32) as ex: ident = dict(ex.map(insp, jobs, chunksize=8))
    unread = [k for k, v in ident.items() if v is None and k.startswith("eu:")]
    skipped["excluded_unreadable"] += len(unread)
    w2 = [r for r in w2 if ident.get(r["record_id"])]
    ids = list(w1.record_id) + [r["record_id"] for r in w2]
    g = MergeGraph(ids)
    for fid, grp in w1.groupby("family_id"):
        m = sorted(grp.record_id)
        for x in m[1:]: g.add(m[0], x, "E_W1_FAMILY")
    ok = {k: v for k, v in ident.items() if v and k in set(ids)}
    g.connect_shared_keys(((v[0], k) for k, v in ok.items()), "E_CONTENT")
    g.connect_shared_keys(((v[1], k) for k, v in ok.items()), "E_COLUMN_FINGERPRINT")
    g.connect_shared_keys(((u, r["record_id"]) for r in w2 for x in (r["download_url"], r.get("access_url"))
                           if (u := normalise_url(x))), "E_URL")
    byname = {}
    for k, v in ok.items():
        for n in v[2]: byname.setdefault(n, []).append(k)
    cand = set()
    for m in byname.values():
        cand.update(combinations(sorted(set(m)), 2))
    for a, b in cand:
        if schema_similarity(frozenset(ok[a][2]), frozenset(ok[b][2])) >= 0.80: g.add(a, b, "E_SCHEMA")
    src = {**{rid: s for rid, s in zip(w1.record_id, w1.source)}, **{r["record_id"]: "eu" for r in w2}}
    tot = Counter(src[i] for i in ids); meta = {r["record_id"]: r for r in w2}
    rows = []; fams = Counter()
    for comp in g.union_find.components():
        fid = min(comp)
        has_w1 = any(not c.startswith("eu:") for c in comp)
        giant = component_is_giant(Counter(src[c] for c in comp), tot)
        pilot = any(is_pilot_control(meta[c]["name"]) for c in comp if c in meta)
        for c in comp:
            if c.startswith("eu:") or (has_w1 and any(x.startswith("eu:") for x in comp)):
                rows.append(dict(record_id=c, family_id=fid, giant=giant, links_wave1=has_w1, pilot_only=pilot))
        if not has_w1: fams["new_giant" if giant else ("new_pilot" if pilot else "new_usable")] += 1
        else: fams["linked_to_wave1"] += 1
    os.makedirs(f"{H}/fam/w2", exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), f"{H}/fam/w2/families_w2.parquet")
    st = dict(w2_manifest=len(man), w2_admitted=len(w2), skipped=dict(skipped), components=dict(fams),
              edges=dict(Counter(e.reason for e in g.edges)), w2_records_in_usable=sum(1 for r in rows if r["record_id"].startswith("eu:") and not r["links_wave1"] and not r["giant"] and not r["pilot_only"]),
              w1_records_in_linked_components=sum(1 for r in rows if not r["record_id"].startswith("eu:")))
    json.dump(st, open(f"{H}/fam/w2/family_stats_w2.json", "w"), indent=1); print(json.dumps(st))
