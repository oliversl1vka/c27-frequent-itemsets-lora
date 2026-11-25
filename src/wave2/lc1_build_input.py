"""D010 LC-1: blind classifier-2 input for the Cursor cloud-agent route (wave-2 + sensitivity sample).
Input rows carry only public metadata (record_id, eu_id, data.europa.eu dataset URL, CSV URL, publisher string). No table rows,
no classifier-1 licence URIs, no prior verdicts. Records whose classifier-1 class is not CC-BY-4.0/CC0-1.0 cannot be ALLOWED and are not sent."""
import json, hashlib, sys
from wave2_c1 import c1  # noqa (same c1 as licence_w2)
W = "manifests/wave2/"
def load(f): return json.load(open(W + f))
inp = {r["record_id"]: r for f in ("licence_w2_input.json", "licence_w2_input_b4.json", "licence_w2_input_b5.json") for r in load(f)}
c2 = {x["record_id"]: x for x in load("licence_w2_c2.json")["results"]}
ok = lambda r: c1(r["licence_uris"]) in ("CC-BY-4.0", "CC0-1.0")
todo = []
for rid, r in inp.items():
    if not ok(r): continue
    p = c2.get(rid)
    if p is None or p["c2"] == "NO_PAGE": todo.append(rid)          # batches 4-5 (never classified) + batches 1-3 NO_PAGE
allowed = sorted((x for x in c2.values() if x["verdict"] == "ALLOWED"), key=lambda x: hashlib.sha256(("c27-lc1-sens:" + x["record_id"]).encode()).hexdigest())
NS = int(sys.argv[1]) if len(sys.argv) > 1 else 120
sens = [x["record_id"] for x in allowed[:NS]]
ids = sorted(set(todo) | set(sens), key=lambda i: hashlib.sha256(("c27-lc1-order:" + i).encode()).hexdigest())  # blind mixing
rows = [[i, inp[i]["eu_id"], "https://data.europa.eu/data/datasets/" + inp[i]["eu_id"], inp[i]["download_url"], inp[i].get("publisher") or ""] for i in ids]
K = int(sys.argv[2]) if len(sys.argv) > 2 else 2
for k in range(K):
    part = rows[k::K]
    json.dump(dict(columns=["record_id", "eu_id", "eu_dataset_url", "csv_url", "publisher"], rows=part), open(W + f"lc1/input_part{k+1}.json", "w"), indent=0, ensure_ascii=False)
    print(f"part{k+1}", len(part), hashlib.sha256(open(W + f"lc1/input_part{k+1}.json", "rb").read()).hexdigest()[:16])
json.dump(dict(rule="first %d of the 777 gemini ALLOWED by sha256('c27-lc1-sens:'+record_id)" % NS, record_ids=sens), open(W + "lc1/sensitivity_sample.json", "w"), indent=0)
print("todo", len(todo), "sens", len(sens), "overlap", len(set(todo) & set(sens)), "total", len(ids))
