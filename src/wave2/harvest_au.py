"""D010 BK-2 backup harvest (run ONLY if BK-1 triggers): data.gov.au CKAN, CSV resources, license_id in the H1a-allowed set.
Output rows in the eu_candidates format so sample_w2/download_w2/families_w2/screen_w2/licence_w2 run unchanged."""
import json, sys, time, urllib.request, urllib.parse
API = "https://data.gov.au/data/api/3/action/package_search"
OK = {"cc-by-4": "http://spdx.org/licenses/CC-BY-4.0", "cc-by-4.0": "http://spdx.org/licenses/CC-BY-4.0",
      "CC-BY-4.0": "http://spdx.org/licenses/CC-BY-4.0", "cc-zero": "http://spdx.org/licenses/CC0-1.0"}
fq = "res_format:CSV AND license_id:(" + " OR ".join(OK) + ")"
out = open(sys.argv[1], "w"); n = start = 0
while True:
    q = urllib.parse.urlencode({"fq": fq, "rows": 500, "start": start, "sort": "name asc"})
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "c27-research"}), timeout=90) as r: res = json.load(r)["result"]; break
        except Exception:
            time.sleep(5 * (k + 1))
    else: raise SystemExit("harvest failed")
    for p in res["results"]:
        if p.get("license_id") not in OK: continue
        csv = [{"download_url": x.get("url"), "access_url": f"https://data.gov.au/data/dataset/{p['name']}"} for x in p.get("resources", [])
               if (x.get("format") or "").strip().upper() == "CSV" and x.get("url")]
        if not csv: continue
        out.write(json.dumps({"id": "au-" + p["name"], "title": p.get("title"), "publisher": (p.get("organization") or {}).get("title"),
                              "country": "au", "catalog": "data-gov-au", "licence": [OK[p["license_id"]]], "csv": csv}) + "\n"); n += 1
    start += 500
    if start >= res["count"]: break
print(json.dumps({"datasets_csv_licence_ok": n}))
