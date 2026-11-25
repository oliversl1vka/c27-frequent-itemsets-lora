"""D010 LC-2c: final record-level licence file (fail closed). Classifier 2 = opus LC-1 part 1 only; part-2 records and all
gemini-3.5-flash-lite verdicts are EXCLUDE (not audited by a validated second classifier). Combination rule unchanged.
Usage: lc2c_final_licence.py OUT"""
import json, sys, collections
sys.path.insert(0, "src/wave2"); from wave2_c1 import c1
W = "manifests/wave2/"
inp = {r["record_id"]: r for f in ("licence_w2_input.json", "licence_w2_input_b4.json", "licence_w2_input_b5.json") for r in json.load(open(W + f))}
p1 = [r[0] for r in json.load(open(W + "lc1/input_part1.json"))["rows"]]
op, prob = {}, collections.Counter()
for r in json.load(open(W + "lc1/second_classification_part1.json"))["rows"]:
    if r["record_id"] in op: prob["duplicate"] += 1
    op[r["record_id"]] = r
prob["missing"] = len(set(p1) - set(op)); prob["extra"] = len(set(op) - set(p1))
assert all(v == 0 for v in prob.values()), prob
res = []
for rid, r in inp.items():
    k = c1(r["licence_uris"]); a = op.get(rid)
    if a is None: res.append(dict(record_id=rid, c1=k, c2="NOT_AUDITED_LC2C", verdict="EXCLUDE", classifier2=None)); continue
    ok = a["verdict"] == "ALLOWED" and a.get("spdx") == k and k in ("CC-BY-4.0", "CC0-1.0")
    res.append(dict(record_id=rid, c1=k, c2=a.get("spdx") or "EXCLUDE", c2_reason=str(a.get("reason", ""))[:200], upstream_url=a.get("upstream_url"),
                    verdict="ALLOWED" if ok else "EXCLUDE", classifier2="claude-opus-5-5"))
s = dict(n=len(res), problems=dict(prob), verdicts=dict(collections.Counter(x["verdict"] for x in res)),
         by_classifier={f"{a}|{b}": v for (a, b), v in collections.Counter((x["classifier2"], x["verdict"]) for x in res).items()},
         sensitivity=dict(note="LC-2c: gemini verdicts unused (LC-1d 46/61 < 0.95; LC-2a grok validation failed); part 2 not audited -> EXCLUDE", reaudit_pending=0))
json.dump(dict(summary=s, results=res), open(sys.argv[1], "w")); print(json.dumps(s))
