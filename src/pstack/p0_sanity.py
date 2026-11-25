"""P-stack / P0 sanity on synthetic c27gen cases (PLAN v4 §4.2, §4.5, P0 = sanity only, not a model contest).
Measures: parse-ok, exact-match / F1 vs gold, loop rate, cap-hit rate, forced-close rate, output length
distribution, throughput -> c(L) points, and token-id resubmission equality.
No restricted data: c27gen only (CC0, seed-deterministic). Writes aggregate JSON + per-case JSONL (synthetic only)."""
import json, os, sys, time, re, argparse, statistics, urllib.request, concurrent.futures as cf, hashlib
sys.path.insert(0, os.path.expanduser("~/c27_ops/src"))
from c27.gen import make_case, conforms, PROMPT_TMPL, KMAX, MINSUP

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8127)
ap.add_argument("--n", type=int, default=64)
ap.add_argument("--seed0", type=int, default=900000)
ap.add_argument("--rung", type=int, default=32768)
ap.add_argument("--answer_budget", type=int, default=4096)
ap.add_argument("--conc", type=int, default=32)
ap.add_argument("--out", default=os.path.expanduser("~/c27_runs/pstack"))
ap.add_argument("--resub", type=int, default=3)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
URL = f"http://127.0.0.1:{a.port}/v1"
MODEL = "qwen3.5-9b"
from transformers import AutoTokenizer
tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-9B", revision="c202236235762e1c871ad0ccb60c8ee5ba337b9a")

def post(path, body, timeout=7200):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def prompt_text(case):
    item_desc = "column=value" if case["surface"] == "attribute" else "one listed ingredient"
    user = PROMPT_TMPL.format(kmax=KMAX, minsup=MINSUP, surface=case["surface"], item_desc=item_desc, table=case["rendered"])
    return tok.apply_chat_template([{"role": "user", "content": user}], tokenize=False, add_generation_prompt=True, enable_thinking=True)

SAMP = dict(temperature=0.6, top_p=0.95, top_k=20, presence_penalty=0.0, repetition_penalty=1.0)

def looped(text, win=200, reps=4):
    t = text[-win * (reps + 1) * 3:]
    if len(t) < win * reps: return False
    tail = t[-win:]
    return t.count(tail) >= reps

def parse_answer(ans):
    m = re.search(r"\{.*\}", ans, re.S)
    if not m: return None
    s = m.group(0)
    for end in range(len(s), 0, -1):
        if s[end - 1] != "}": continue
        try:
            d = json.loads(s[:end]); break
        except Exception: continue
    else:
        return None
    try:
        return {(tuple(sorted(x["items"])), int(x["support"])) for x in d["itemsets"]}
    except Exception:
        return None

def gold_set(case):
    return {(tuple(sorted(x["items"])), x["support"]) for x in json.loads(case["gold"])["itemsets"]}

def run_case(case, seed):
    p = prompt_text(case)
    t0 = time.time()
    r = post("/completions", dict(model=MODEL, prompt=p, max_tokens=a.rung, seed=seed, **SAMP))
    ch = r["choices"][0]; text = ch["text"]; ntok = r["usage"]["completion_tokens"]; ptok = r["usage"]["prompt_tokens"]
    cap_hit = ch["finish_reason"] == "length"
    forced = False; loop = looped(text)
    if "</think>" not in text:
        forced = True
        text2 = text + "\n</think>\n\n"
        r2 = post("/completions", dict(model=MODEL, prompt=p + text2, max_tokens=a.answer_budget, seed=seed + 1, **SAMP))
        ans = r2["choices"][0]["text"]; ntok += r2["usage"]["completion_tokens"]
    else:
        ans = text.split("</think>", 1)[1]
        if cap_hit:  # closed think but answer cut
            pass
    dt = time.time() - t0
    pred = parse_answer(ans); gold = gold_set(case)
    res = dict(id=case["id"], surface=case["surface"], gold_size=case["gold_size"], gold_bin=case["gold_bin"],
               prompt_tokens=ptok, out_tokens=ntok, cap_hit=cap_hit, forced_close=forced, loop=loop, secs=round(dt, 2),
               parse_ok=pred is not None)
    if pred is not None:
        tp = len(pred & gold); fp = len(pred - gold); fn = len(gold - pred)
        res.update(exact=(pred == gold), tp=tp, fp=fp, fn=fn,
                   f1=(1.0 if not pred and not gold else (2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0)))
    return res

cases = []
s = a.seed0
while len(cases) < a.n:
    c = make_case(s, surface=["attribute", "transaction"][len(cases) % 2]); s += 1
    if conforms(c): cases.append(c)
print(f"cases={len(cases)} seeds {a.seed0}..{s-1}", flush=True)
T0 = time.time(); results = []
with cf.ThreadPoolExecutor(a.conc) as ex:
    futs = {ex.submit(run_case, c, 1000 + i): c for i, c in enumerate(cases)}
    for f in cf.as_completed(futs):
        try: r = f.result()
        except Exception as e: r = dict(id=futs[f]["id"], error=repr(e)[:300])
        results.append(r); print(json.dumps(r), flush=True)
wall = time.time() - T0
ok = [r for r in results if "error" not in r]
def rate(k): return round(sum(1 for r in ok if r.get(k)) / max(1, len(ok)), 4)
L = sorted(r["out_tokens"] for r in ok)
agg = dict(stage="P0-sanity", rung=a.rung, n=len(results), errors=len(results) - len(ok), conc=a.conc,
           parse_ok=rate("parse_ok"), exact=rate("exact"), loop_rate=rate("loop"), cap_hit=rate("cap_hit"), forced_close=rate("forced_close"),
           mean_f1=round(statistics.mean([r.get("f1", 0.0) for r in ok]), 4) if ok else None,
           out_tokens=dict(p10=L[len(L)//10] if L else None, median=statistics.median(L) if L else None, p90=L[int(len(L)*.9)] if L else None, max=max(L) if L else None, total=sum(L)),
           wall_s=round(wall, 1), gpu_h_per_1M_out_tokens=round(wall / 3600 / (sum(L) / 1e6), 4) if L else None,
           by_surface={sf: dict(n=sum(1 for r in ok if r["surface"] == sf), exact=round(sum(1 for r in ok if r["surface"] == sf and r.get("exact")) / max(1, sum(1 for r in ok if r["surface"] == sf)), 3)) for sf in ("attribute", "transaction")})
# token-id resubmission (greedy, single stream, sequential)
resub = []
for c in cases[: a.resub]:
    p = prompt_text(c); pid = tok(p, add_special_tokens=False)["input_ids"]
    r = post("/completions", dict(model=MODEL, prompt=pid, max_tokens=1024, temperature=0.0, seed=7, return_token_ids=True))
    out_ids = r["choices"][0].get("token_ids")
    if not out_ids:
        resub.append(dict(id=c["id"], status="no_token_ids_returned")); continue
    k = len(out_ids) // 2
    r2 = post("/completions", dict(model=MODEL, prompt=pid + out_ids[:k], max_tokens=len(out_ids) - k, temperature=0.0, seed=7, return_token_ids=True))
    cont = r2["choices"][0].get("token_ids") or []
    rest = out_ids[k:]
    m = 0
    while m < min(len(cont), len(rest)) and cont[m] == rest[m]: m += 1
    resub.append(dict(id=c["id"], n_out=len(out_ids), split=k, match_prefix=m, full_match=(cont == rest)))
agg["token_id_resubmission"] = resub
json.dump(results, open(f"{a.out}/p0_rung{a.rung}_cases.json", "w"), indent=0)
json.dump(agg, open(f"{a.out}/p0_rung{a.rung}_summary.json", "w"), indent=1)
print("SUMMARY " + json.dumps(agg), flush=True)
