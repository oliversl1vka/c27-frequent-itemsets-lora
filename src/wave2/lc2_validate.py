"""D010 LC-2a validation: grok-4.6 vs opus part-1 raw verdicts on manifests/wave2/lc2/input_val.json (criteria pre-registered in D010)."""
import json, sys, collections
W = "manifests/wave2/"
val = [r[0] for r in json.load(open(W + "lc2/input_val.json"))["rows"]]
op = {r["record_id"]: r for r in json.load(open(W + "lc1/second_classification_part1.json"))["rows"]}
g, dup = {}, 0
for r in json.load(open(sys.argv[1]))["rows"]:
    if r["record_id"] in g: dup += 1; g[r["record_id"]] = None
    else: g[r["record_id"]] = r
ok = lambda r: r is not None and r.get("verdict") in ("ALLOWED", "EXCLUDE")
cm = collections.Counter(((g[i]["verdict"] if ok(g.get(i)) else "INVALID"), op[i]["verdict"]) for i in val)
agree = cm[("ALLOWED", "ALLOWED")] + cm[("EXCLUDE", "EXCLUDE")]
ga = sum(v for (a, _), v in cm.items() if a == "ALLOWED")
fa = cm[("ALLOWED", "ALLOWED")] / ga if ga else None
spdx = sum(1 for i in val if ok(g.get(i)) and g[i]["verdict"] == op[i]["verdict"] == "ALLOWED" and g[i].get("spdx") == op[i].get("spdx"))
res = dict(n=len(val), extra=len(set(g) - set(val)), duplicate=dup, confusion={f"grok_{a}|opus_{b}": v for (a, b), v in sorted(cm.items())},
           agreement=round(agree / len(val), 4), grok_allowed=ga, precision_vs_opus=None if fa is None else round(fa, 4),
           spdx_match_joint_allowed=spdx, crit1=agree / len(val) >= 0.95, crit2=fa is not None and fa >= 0.98)
res["PASS"] = res["crit1"] and res["crit2"]
print(json.dumps(res, indent=1))
