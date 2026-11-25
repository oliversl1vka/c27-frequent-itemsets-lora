"""D010 LC-2: blind inputs for the grok-4.6 classifier-2 route (same columns as LC-1; no verdicts, no licence URIs).
  val : first 200 part-1 rows by sha256('c27-lc2-val:'+record_id)  -> manifests/wave2/lc2/input_val.json
  main: part-2 rows UNION all 777 gemini ALLOWED, mixed by sha256('c27-lc2-order:'+id), split into K parts of ~400-500 rows"""
import json, hashlib, sys, math
W = "manifests/wave2/"; COLS = ["record_id", "eu_id", "eu_dataset_url", "csv_url", "publisher"]
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
def dump(rows, path):
    json.dump(dict(columns=COLS, rows=rows), open(path, "w"), indent=0, ensure_ascii=False)
    print(path, len(rows), hashlib.sha256(open(path, "rb").read()).hexdigest()[:16])
p1 = json.load(open(W + "lc1/input_part1.json"))["rows"]
if sys.argv[1] == "val":
    dump(sorted(p1, key=lambda r: h("c27-lc2-val:" + r[0]))[:200], W + "lc2/input_val.json")
else:
    from wave2_c1 import c1  # noqa
    inp = {r["record_id"]: r for f in ("licence_w2_input.json", "licence_w2_input_b4.json", "licence_w2_input_b5.json") for r in json.load(open(W + f))}
    gem = [x["record_id"] for x in json.load(open(W + "licence_w2_c2.json"))["results"] if x["verdict"] == "ALLOWED"]
    p2 = {r[0]: r for r in json.load(open(W + "lc1/input_part2.json"))["rows"]}
    rows = dict(p2)
    for i in gem:
        rows.setdefault(i, [i, inp[i]["eu_id"], "https://data.europa.eu/data/datasets/" + inp[i]["eu_id"], inp[i]["download_url"], inp[i].get("publisher") or ""])
    ids = sorted(rows, key=lambda i: h("c27-lc2-order:" + i))
    K = math.ceil(len(ids) / 450)
    print("gemini_allowed", len(gem), "part2", len(p2), "union", len(ids), "K", K)
    for k in range(K): dump([rows[i] for i in ids[k::K]], W + f"lc2/input_m{k+1}.json")
