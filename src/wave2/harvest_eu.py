"""Wave-2 (D009 PW-6) metadata harvest from data.europa.eu: datasets with a CSV distribution whose distribution licence is
CC-BY-4.0 or CC0 (dataset-facet + distribution-level check, fail closed). Metadata only; no downloads. Output: data/wave2/eu_candidates.jsonl"""
import json, urllib.parse, urllib.request, time, sys
OK_LIC = {"CC_BY_4_0", "CC0", "CC0_1_0", "https://creativecommons.org/licenses/by/4.0/", "https://creativecommons.org/licenses/by/4.0/legalcode",
          "http://dcat-ap.de/def/licenses/cc-by/4.0", "http://dcat-ap.de/def/licenses/cc-zero", "https://creativecommons.org/publicdomain/zero/1.0/"}
OK_RES = {"http://spdx.org/licenses/CC-BY-4.0", "http://spdx.org/licenses/CC0-1.0"}
FACET_LIC = ["CC_BY_4_0", "https://creativecommons.org/licenses/by/4.0/", "http://dcat-ap.de/def/licenses/cc-zero",
             "https://creativecommons.org/licenses/by/4.0/legalcode", "http://dcat-ap.de/def/licenses/cc-by/4.0", "https://creativecommons.org/licenses/by/4.0/deed.de"]
B = "https://data.europa.eu/api/hub/search"
def get(u):
    for k in range(5):
        try: return json.load(urllib.request.urlopen(u, timeout=120))
        except Exception as e: time.sleep(5 * (k + 1)); err = e
    raise err
def lic_ok(l):
    if not l: return False
    return l.get("id") in OK_LIC or l.get("resource") in OK_RES or l.get("resource") in OK_LIC
out = open(sys.argv[1] if len(sys.argv) > 1 else "/workspace/c27_work/data/wave2/eu_candidates.jsonl", "w"); seen = set(); n = 0
for L in FACET_LIC:
    F = urllib.parse.quote(json.dumps({"format": ["CSV"], "license": [L]}))
    d = get(f"{B}/search?filter=dataset&limit=1000&scroll=true&facets={F}")["result"]
    while d.get("results"):
        for r in d["results"]:
            if r["id"] in seen: continue
            csv = [x for x in r.get("distributions", []) if (x.get("format") or {}).get("id") == "CSV" and lic_ok(x.get("license"))]
            if not csv: continue
            seen.add(r["id"]); n += 1
            t = r.get("title") or {}
            out.write(json.dumps({"id": r["id"], "title": t.get("en") or next(iter(t.values()), ""), "publisher": (r.get("publisher") or {}).get("name"),
                "country": (r.get("country") or {}).get("id"), "catalog": (r.get("catalog") or {}).get("id"),
                "licence": sorted({(x["license"].get("resource") or x["license"].get("id")) for x in csv}),
                "csv": [{"download_url": (x.get("download_url") or [None])[0], "access_url": (x.get("access_url") or [None])[0]} for x in csv][:5]}) + "\n")
        sid = d.get("scrollId")
        if not sid: break
        d = get(f"{B}/scroll?scrollId={urllib.parse.quote(sid)}")["result"]
    print(L, n, flush=True)
print(json.dumps({"datasets_csv_licence_ok": n}))
