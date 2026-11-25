"""P-stack diagnostic: greedy determinism and token-id resubmission on c27gen (synthetic only).
For each case: (1) greedy 1024 tokens twice -> repeat agreement; (2) resubmit prompt+first k output ids,
greedy the rest -> agreement with run 1 after the split; (3) resubmit the same prefix twice -> self-agreement.
Writes ~/c27_runs/pstack/resub_diag_<tag>.json. Sequential, single stream."""
import json, os, sys, argparse, urllib.request
sys.path.insert(0, os.path.expanduser("~/c27_ops/src"))
from c27.gen import make_case, conforms, PROMPT_TMPL, KMAX, MINSUP
from transformers import AutoTokenizer
ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8127); ap.add_argument("--tag", required=True)
ap.add_argument("--n", type=int, default=4); ap.add_argument("--seed0", type=int, default=900000); a = ap.parse_args()
URL = f"http://127.0.0.1:{a.port}/v1"; MODEL = "qwen3.5-9b"
tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-9B", revision="c202236235762e1c871ad0ccb60c8ee5ba337b9a")
def post(b):
    r = urllib.request.Request(URL + "/completions", data=json.dumps(dict(model=MODEL, temperature=0.0, seed=7, return_token_ids=True, **b)).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=3600) as f: return json.loads(f.read())["choices"][0]["token_ids"]
def agree(x, y):
    m = 0
    while m < min(len(x), len(y)) and x[m] == y[m]: m += 1
    return m
cases, s = [], a.seed0
while len(cases) < a.n:
    c = make_case(s, surface=["attribute", "transaction"][len(cases) % 2]); s += 1
    if conforms(c): cases.append(c)
out = []
for c in cases:
    item = "column=value" if c["surface"] == "attribute" else "one listed ingredient"
    p = tok.apply_chat_template([{"role": "user", "content": PROMPT_TMPL.format(kmax=KMAX, minsup=MINSUP, surface=c["surface"], item_desc=item, table=c["rendered"])}], tokenize=False, add_generation_prompt=True, enable_thinking=True)
    pid = tok(p, add_special_tokens=False)["input_ids"]
    g1 = post(dict(prompt=pid, max_tokens=1024)); g2 = post(dict(prompt=pid, max_tokens=1024))
    rec = dict(id=c["id"], repeat_agree=agree(g1, g2), n=len(g1))
    for k in (64, 512):
        r1 = post(dict(prompt=pid + g1[:k], max_tokens=len(g1) - k)); r2 = post(dict(prompt=pid + g1[:k], max_tokens=len(g1) - k))
        rec[f"resub{k}_vs_run1"] = agree(r1, g1[k:]); rec[f"resub{k}_self"] = agree(r1, r2); rec[f"resub{k}_len"] = len(g1) - k
    out.append(rec); print(json.dumps(rec), flush=True)
json.dump(out, open(os.path.expanduser(f"~/c27_runs/pstack/resub_diag_{a.tag}.json"), "w"), indent=1)
