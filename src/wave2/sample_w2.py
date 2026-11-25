"""D009 PW-6 wave-2 sample: deterministic, publisher-stratified. Order within publisher by sha256('c27-w2:'+id); round-robin
over publishers (publisher order by sha256('c27-w2-pub:'+publisher)); at most CAP per publisher per batch. Output: ids for batch."""
import json, hashlib, sys, collections
src, out, N, CAP, SKIP = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), (sys.argv[5] if len(sys.argv) > 5 else None)
H = lambda s: hashlib.sha256(s.encode()).hexdigest()
done = set(json.load(open(SKIP))) if SKIP else set()
by = collections.defaultdict(list)
for l in open(src):
    r = json.loads(l)
    if r["id"] in done or not any(x.get("download_url") for x in r["csv"]): continue
    by[r["publisher"] or r["catalog"] or "?"].append(r)
for p in by: by[p].sort(key=lambda r: H("c27-w2:" + r["id"]))
pubs = sorted(by, key=lambda p: H("c27-w2-pub:" + str(p)))
sel = []
for k in range(CAP):
    for p in pubs:
        if k < len(by[p]): sel.append(by[p][k])
        if len(sel) >= N: break
    if len(sel) >= N: break
json.dump(sel, open(out, "w"))
print(json.dumps({"selected": len(sel), "publishers": len({r['publisher'] for r in sel}), "pool_publishers": len(pubs)}))
