"""Licence-audit input for wave-2 records in usable (post-screen) families that have no audit verdict yet.
Usage (Hub): licence_input_w2.py PREV_INPUT.json OUT.json  (record verdicts are per record_id; family ids are rebuilt each run)."""
import json, glob, sys, ast, pandas as pd, os
H = os.path.expanduser("~/c27_data")
prev = {r["record_id"] for r in json.load(open(sys.argv[1]))}
usable = set(json.load(open(f"{H}/fam/w2/screen_w2.json"))["usable_family_ids"])
fam = pd.read_parquet(f"{H}/fam/w2/families_w2.parquet")
fid = dict(zip(fam.record_id, fam.family_id))
man = {}
for p in sorted(glob.glob(f"{H}/raw_w2/manifest_*.json")):
    for r in json.load(open(p))["records"]:
        if r.get("status") == "ok": man[r["record_id"]] = r
out = []
for rid, f in sorted(fid.items()):
    if f not in usable or rid in prev or rid not in man: continue
    r = man[rid]; lu = r["licence_uris"]; lu = ast.literal_eval(lu) if isinstance(lu, str) else lu
    out.append(dict(record_id=rid, family_id=f, eu_id=r["eu_id"], licence_uris=lu, download_url=r["download_url"],
                    n_rows=int(r["n_rows"]), n_cols=int(r["n_cols"]), publisher=r["publisher"], catalog=r["catalog"]))
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False)
print(json.dumps({"new_records": len(out), "families": len({x["family_id"] for x in out}), "usable_families": len(usable)}))
