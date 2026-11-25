"""P-stack merge parity (pilot venv, GPU0): base+PEFT adapter vs merge_and_unload on the same teacher-forced sequences
(parity_vllm_base8 prompts+outputs, synthetic only). Saves the merged model for vLLM parity. Aggregates only."""
import json, os, sys, glob, shutil, argparse, numpy as np, torch
ap = argparse.ArgumentParser(); ap.add_argument("--adapter", required=True); ap.add_argument("--inp", required=True)
ap.add_argument("--out", required=True); ap.add_argument("--tag", required=True); a = ap.parse_args()
from transformers import AutoModelForCausalLM
from peft import PeftModel
mp = os.environ["C27_MODEL_PATH"]
m = AutoModelForCausalLM.from_pretrained(mp, dtype=torch.bfloat16, device_map={"": 0}).eval()
m = PeftModel.from_pretrained(m, a.adapter).eval()
data = json.load(open(a.inp))
def lps(model):
    out = []
    for d in data:
        ids = torch.tensor([d["prompt_ids"] + d["out_ids"]], device="cuda:0"); P = len(d["prompt_ids"]); T = len(d["out_ids"])
        with torch.no_grad(): lo = model(input_ids=ids).logits[0, P - 1:P - 1 + T].float()
        out.append((torch.log_softmax(lo, -1).cpu(), lo.argmax(-1).cpu()))
    return out
peft_out = lps(m)
m = m.merge_and_unload().eval()
merged_out = lps(m)
rows = []; allabs = []
for d, (lp1, a1), (lp2, a2) in zip(data, peft_out, merged_out):
    diff = (lp1 - lp2).abs(); allabs.append(diff.max(-1).values.numpy())
    rows.append(dict(id=d["id"], argmax_match=round(float((a1 == a2).float().mean()), 4), max_abs_dlogprob_fullvocab=round(float(diff.max()), 5)))
z = np.concatenate(allabs)
res = dict(tag=a.tag, n_cases=len(rows), n_positions=int(z.size), argmax_match=round(float(np.mean([r["argmax_match"] for r in rows])), 4),
           per_pos_max_abs_dlogprob_mean=round(float(z.mean()), 5), p99=round(float(np.percentile(z, 99)), 4), max=round(float(z.max()), 4),
           cases=rows, note="HF base+PEFT (unmerged) vs HF merge_and_unload, bf16, same GPU, teacher-forced on vLLM base greedy outputs")
json.dump(res, open(os.path.expanduser(f"~/c27_runs/pstack/merge_parity_{a.tag}.json"), "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if k != "cases"}), flush=True)
m.save_pretrained(a.out, safe_serialization=True)
for f in glob.glob(os.path.join(mp, "*")):
    b = os.path.basename(f)
    if (b.startswith("tokenizer") or b in ("vocab.json", "merges.txt", "chat_template.jinja", "generation_config.json", "special_tokens_map.json", "preprocessor_config.json", "video_preprocessor_config.json")) and not os.path.exists(os.path.join(a.out, b)):
        shutil.copy(f, a.out)
print("saved", a.out, sorted(os.listdir(a.out)), flush=True)
