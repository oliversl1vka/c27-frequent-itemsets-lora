"""P-stack parity phase B (pilot venv, GPU0 by UUID): teacher-force vLLM greedy outputs through HF (bf16, same revision),
optionally with a PEFT adapter, and compare. Aggregates only -> ~/c27_runs/pstack/parity_hf_<tag>.json."""
import json, os, argparse, numpy as np, torch
ap = argparse.ArgumentParser(); ap.add_argument("--inp", required=True); ap.add_argument("--tag", required=True)
ap.add_argument("--adapter", default=None); a = ap.parse_args()
from transformers import AutoModelForCausalLM
mp = os.environ["C27_MODEL_PATH"]
m = AutoModelForCausalLM.from_pretrained(mp, dtype=torch.bfloat16, device_map={"": 0}).eval()
if a.adapter:
    from peft import PeftModel; m = PeftModel.from_pretrained(m, a.adapter).eval()
data = json.load(open(a.inp)); rows = []; allabs = []; first_div = []
for d in data:
    ids = torch.tensor([d["prompt_ids"] + d["out_ids"]], device="cuda:0"); P = len(d["prompt_ids"]); T = len(d["out_ids"])
    with torch.no_grad(): lo = m(input_ids=ids).logits[0, P - 1:P - 1 + T].float()
    lsm = torch.log_softmax(lo, -1); tgt = torch.tensor(d["out_ids"], device="cuda:0")
    hf_lp = lsm.gather(1, tgt[:, None])[:, 0].cpu().numpy(); hf_arg = lo.argmax(-1).cpu().numpy()
    v_lp = np.array([x if x is not None else np.nan for x in d["lp"]], dtype=np.float64)
    diff = np.abs(hf_lp - v_lp); allabs.append(diff)
    match = (hf_arg == np.array(d["out_ids"])); fd = int(np.argmin(match)) if not match.all() else T
    first_div.append(fd)
    rows.append(dict(id=d["id"], T=T, argmax_match=round(float(match.mean()), 4), first_mismatch=fd,
                     mean_abs_dlp=round(float(np.nanmean(diff)), 5), max_abs_dlp=round(float(np.nanmax(diff)), 4)))
    print(json.dumps(rows[-1]), flush=True)
z = np.concatenate(allabs)
res = dict(tag=a.tag, adapter=bool(a.adapter), n_cases=len(rows), n_tokens=int(z.size),
           argmax_match=round(float(np.mean([r["argmax_match"] for r in rows])), 4),
           abs_dlp_mean=round(float(np.nanmean(z)), 5), abs_dlp_p50=round(float(np.nanpercentile(z, 50)), 5),
           abs_dlp_p99=round(float(np.nanpercentile(z, 99)), 4), abs_dlp_max=round(float(np.nanmax(z)), 4),
           first_mismatch_min=int(min(first_div)), cases=rows, versions=dict(torch=torch.__version__))
json.dump(res, open(os.path.expanduser(f"~/c27_runs/pstack/parity_hf_{a.tag}.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "cases"}))
