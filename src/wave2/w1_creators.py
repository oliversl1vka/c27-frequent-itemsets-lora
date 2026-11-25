"""D010 PC-2b: wave-1 creator per record (OpenML data_set_description.creator; UCI api 'creators'). Normalised like publishers
(NFKC, trim, casefold); a list becomes its sorted members joined by '; '. Missing -> null (family counts as its own publisher).
Usage: w1_creators.py w1_recs.json OUT.json"""
import json, sys, time, unicodedata, urllib.request
def get(u):
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "c27-research"}), timeout=40) as r: return json.load(r)
        except Exception as e: err = e; time.sleep(3 * (k + 1))
    return {"_err": type(err).__name__}
def norm(v):
    if not v: return None
    L = v if isinstance(v, list) else [v]
    L = sorted({unicodedata.normalize("NFKC", str(x)).strip().casefold() for x in L if x and str(x).strip()})
    L = [x for x in L if x not in PLACEHOLDER and not x.startswith("see original")]
    return "; ".join(L) or None
PLACEHOLDER = {"unknown", "n/a", "na", "none", "anonymous", "-", "?"}
out = []
for r in json.load(open(sys.argv[1])):
    if r["source"] == "openml":
        d = get(f"https://www.openml.org/api/v1/json/data/{r['source_id']}"); raw = (d.get("data_set_description") or {}).get("creator")
    elif r["source"] == "uci":
        d = get(f"https://archive.ics.uci.edu/api/dataset?id={r['source_id']}"); raw = (d.get("data") or {}).get("creators")
    else: d, raw = {}, None
    out.append(dict(record_id=r["record_id"], family_id=r["family_id"], creator=norm(raw), fetch_error=d.get("_err")))
json.dump(out, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
import collections
print(json.dumps(dict(n=len(out), with_creator=sum(1 for x in out if x["creator"]), errors=sum(1 for x in out if x["fetch_error"]),
                      top=collections.Counter(x["creator"] for x in out if x["creator"]).most_common(5))))
