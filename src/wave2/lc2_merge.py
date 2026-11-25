"""D010 LC-2 merge. Usage: lc2_merge.py OUT P1_OPUS.json GROK_M1.json ... GROK_MK.json
Classifier 2 per wave-2 record: part-1 rows -> opus (LC-1); part-2 rows + all 777 gemini-ALLOWED -> grok-4.6 (LC-2b); gemini verdicts are no
longer used. Rows audited by BOTH opus and grok (the part-1 rows among the 777) are ALLOWED only if both allow (stricter). Combination rule
unchanged: ALLOWED iff c2 verdict ALLOWED and c2 spdx == classifier-1 class in {CC-BY-4.0, CC0-1.0}. Missing/duplicate/extra -> EXCLUDE + counted."""
import json, sys, collections, glob
sys.path.insert(0, "src/wave2"); from wave2_c1 import c1
W = "manifests/wave2/"
inp = {r["record_id"]: r for f in ("licence_w2_input.json", "licence_w2_input_b4.json", "licence_w2_input_b5.json") for r in json.load(open(W + f))}
p1_ids = [r[0] for r in json.load(open(W + "lc1/input_part1.json"))["rows"]]
m_ids = [r[0] for f in sorted(glob.glob(W + "lc2/input_m*.json")) for r in json.load(open(f))["rows"]]
prob = collections.Counter()
def load(paths, expected):
    d = {}
    for p in paths:
        for r in json.load(open(p))["rows"]:
            if r["record_id"] in d: prob["duplicate"] += 1; d[r["record_id"]] = None
            else: d[r["record_id"]] = r
    prob["extra"] += len(set(d) - set(expected)); prob["missing"] += len(set(expected) - set(d)); return d
op = load([sys.argv[2]], p1_ids); gr = load(sys.argv[3:], m_ids)
def allow(a, k): return bool(a) and a.get("verdict") == "ALLOWED" and a.get("spdx") == k and k in ("CC-BY-4.0", "CC0-1.0")
res = {}
for rid, r in inp.items():
    k = c1(r["licence_uris"]); src = []
    if rid in p1_ids: src.append(("claude-opus-5-5", op.get(rid)))
    if rid in m_ids: src.append(("grok-4.6", gr.get(rid)))
    if not src: res[rid] = dict(record_id=rid, c1=k, c2="NOT_SENT", verdict="EXCLUDE", classifier2=None); continue
    ok = all(allow(a, k) for _, a in src)
    res[rid] = dict(record_id=rid, c1=k, c2="|".join(str((a or {}).get("spdx") or "MISSING") for _, a in src), verdict="ALLOWED" if ok else "EXCLUDE",
                    classifier2="+".join(m for m, _ in src), c2_reason=" | ".join(str((a or {}).get("reason", "MISSING"))[:150] for _, a in src))
s = dict(n=len(res), sent_opus=len(p1_ids), sent_grok=len(m_ids), problems=dict(prob), verdicts=dict(collections.Counter(x["verdict"] for x in res.values())),
         by_classifier={f"{a}|{b}": v for (a, b), v in collections.Counter((x["classifier2"], x["verdict"]) for x in res.values()).most_common()},
         sensitivity=dict(note="LC-1d replaced by LC-2b: all 777 gemini ALLOWED re-audited by grok-4.6; gemini verdicts unused", reaudit_pending=0))
json.dump(dict(summary=s, results=list(res.values())), open(sys.argv[1], "w"))
print(json.dumps(s, indent=1))
