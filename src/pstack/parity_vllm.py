"""P-stack parity phase A (vLLM venv): greedy N tokens with chosen-token logprobs for n c27gen cases (synthetic only).
Writes ~/c27_runs/pstack/parity_vllm_<tag>.json: prompt ids, output ids, chosen-token logprobs."""
import json, os, sys, argparse, urllib.request
sys.path.insert(0, os.path.expanduser("~/c27_ops/src"))
from c27.gen import make_case, conforms, PROMPT_TMPL, KMAX, MINSUP
from transformers import AutoTokenizer
ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8127); ap.add_argument("--tag", required=True)
ap.add_argument("--n", type=int, default=8); ap.add_argument("--seed0", type=int, default=910000); ap.add_argument("--max_tokens", type=int, default=512); ap.add_argument("--model", default="qwen3.5-9b")
a = ap.parse_args()
tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-9B", revision="c202236235762e1c871ad0ccb60c8ee5ba337b9a")
def post(b):
    r = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/completions", data=json.dumps(dict(model=a.model, temperature=0.0, seed=7, return_token_ids=True, logprobs=1, **b)).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=3600) as f: return json.loads(f.read())["choices"][0]
cases, s = [], a.seed0
while len(cases) < a.n:
    c = make_case(s, surface=["attribute", "transaction"][len(cases) % 2]); s += 1
    if conforms(c): cases.append(c)
out = []
for c in cases:
    item = "column=value" if c["surface"] == "attribute" else "one listed ingredient"
    p = tok.apply_chat_template([{"role": "user", "content": PROMPT_TMPL.format(kmax=KMAX, minsup=MINSUP, surface=c["surface"], item_desc=item, table=c["rendered"])}], tokenize=False, add_generation_prompt=True, enable_thinking=True)
    pid = tok(p, add_special_tokens=False)["input_ids"]
    ch = post(dict(prompt=pid, max_tokens=a.max_tokens))
    out.append(dict(id=c["id"], prompt_ids=pid, out_ids=ch["token_ids"], lp=ch["logprobs"]["token_logprobs"]))
    print(c["id"], len(pid), len(ch["token_ids"]), flush=True)
json.dump(out, open(os.path.expanduser(f"~/c27_runs/pstack/parity_vllm_{a.tag}.json"), "w"))
