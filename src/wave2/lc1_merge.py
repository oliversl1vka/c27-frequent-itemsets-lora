"""D010 LC-1 merge. Usage: lc1_merge.py OUT AGENT_PART1.json AGENT_PART2.json [...]
Validates agent outputs against the blind inputs (ids exact; missing/extra/duplicate -> fail closed), applies the unchanged combination rule
(ALLOWED iff agent ALLOWED and agent spdx == classifier-1 class in {CC-BY-4.0, CC0-1.0}), reports the sensitivity agreement on the
120 gemini-ALLOWED sample, and writes one record-level licence file (results[]) over ALL wave-2 records for build_split_families.py:
agent verdicts for every record sent; gemini verdicts kept for the rest (or all 777 replaced when agreement < 95 %, LC-1d)."""
import json, sys, collections
sys.path.insert(0, "src/wave2"); from wave2_c1 import c1
W = "manifests/wave2/"
inp = {r["record_id"]: r for f in ("licence_w2_input.json", "licence_w2_input_b4.json", "licence_w2_input_b5.json") for r in json.load(open(W + f))}
gem = {x["record_id"]: x for x in json.load(open(W + "licence_w2_c2.json"))["results"]}
sent = []
for k in range(1, 10):
    try: sent += [r[0] for r in json.load(open(W + f"lc1/input_part{k}.json"))["rows"]]
    except FileNotFoundError: break
sens = set(json.load(open(W + "lc1/sensitivity_sample.json"))["record_ids"])
ag, problems = {}, collections.Counter()
for p in sys.argv[2:]:
    for r in json.load(open(p))["rows"]:
        if r["record_id"] in ag: problems["duplicate"] += 1; ag[r["record_id"]] = None; continue
        ag[r["record_id"]] = r
problems["extra"] = len(set(ag) - set(sent)); problems["missing"] = len(set(sent) - set(ag))
def combine(rid):
    a = ag.get(rid); k = c1(inp[rid]["licence_uris"])
    if not a: return dict(record_id=rid, c1=k, c2="MISSING", verdict="EXCLUDE", classifier2="cursor-agent")
    ok = a.get("verdict") == "ALLOWED" and a.get("spdx") == k and k in ("CC-BY-4.0", "CC0-1.0")
    return dict(record_id=rid, c1=k, c2=a.get("spdx") or "EXCLUDE", c2_reason=str(a.get("reason", ""))[:200], upstream_url=a.get("upstream_url"),
                verdict="ALLOWED" if ok else "EXCLUDE", classifier2="cursor-agent")
new = {rid: combine(rid) for rid in sent}
agree = sum(new[r]["verdict"] == "ALLOWED" for r in sens if r in new); ns = len(sens)
rate = agree / ns if ns else 0.0
replace_all = rate < 0.95
res = {}
for rid, r in inp.items():
    if rid in new and (rid not in sens or True): res[rid] = new[rid]
    elif rid in gem: res[rid] = dict(gem[rid], classifier2="gemini-3.5-flash-lite")
    else: res[rid] = dict(record_id=rid, c1=c1(r["licence_uris"]), c2="NOT_SENT", verdict="EXCLUDE")
# sample records: agent verdict is used (the stricter route is the one carried forward); LC-1d: if rate < 95 % every gemini ALLOWED needs the agent
need_reaudit = sorted(r for r, x in res.items() if replace_all and x.get("classifier2") == "gemini-3.5-flash-lite" and x["verdict"] == "ALLOWED")
s = dict(n=len(res), sent=len(sent), problems=dict(problems), verdicts=dict(collections.Counter(x["verdict"] for x in res.values())),
         by_classifier=dict(collections.Counter((x.get("classifier2"), x["verdict"]) for x in res.values()).most_common()) if False else
         {f"{a}|{b}": n for (a, b), n in collections.Counter((x.get("classifier2"), x["verdict"]) for x in res.values()).items()},
         sensitivity=dict(n=ns, agree=agree, rate=round(rate, 4), threshold=0.95, reaudit_all_777=replace_all, reaudit_pending=len(need_reaudit)))
json.dump(dict(summary=s, results=[res[k] for k in sorted(res)], reaudit_pending=need_reaudit), open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
print(json.dumps(s))
