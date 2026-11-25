"""Merge wave-2 licence audit outputs (record-level, disjoint record sets) into one file for build_split_families.py.
Usage: merge_licence.py OUT IN1 IN2 ...  (a record present in two inputs must carry the same verdict, else exit 2)."""
import json, sys, collections
res = {}
for p in sys.argv[2:]:
    for r in json.load(open(p))["results"]:
        if r["record_id"] in res and res[r["record_id"]]["verdict"] != r["verdict"]: sys.exit(f"conflicting verdicts for a record in {p}")
        res[r["record_id"]] = r
R = [res[k] for k in sorted(res)]
s = dict(n=len(R), inputs=sys.argv[2:], verdicts=dict(collections.Counter(r["verdict"] for r in R)))
json.dump(dict(summary=s, results=R), open(sys.argv[1], "w"), indent=1, ensure_ascii=False); print(json.dumps(s))
