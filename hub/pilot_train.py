"""C27 PROVISIONAL pilot — 50-step LoRA smoke on synthetic c27gen ONLY.
PROVISIONAL — shared card, not a gated P3 measurement. No real data. No uploads. No tokens."""
import os, sys, json, time, math, re, threading, subprocess, argparse, random
ap = argparse.ArgumentParser()
ap.add_argument("--gpu_uuid", required=True); ap.add_argument("--cap_gb", type=float, required=True)
ap.add_argument("--quant", choices=["bf16", "nf4"], default="bf16"); ap.add_argument("--max_len", type=int, default=4096)
ap.add_argument("--steps", type=int, default=50); ap.add_argument("--accum", type=int, default=8)
ap.add_argument("--probe_lens", default="4096,8192"); ap.add_argument("--out", required=True)
ap.add_argument("--foreign_growth_mib", type=int, default=2048)
ap.add_argument("--save_adapter", action="store_true", help="save the LoRA adapter to <out>/adapter after training (status ok only)")
a = ap.parse_args()
os.environ["CUDA_VISIBLE_DEVICES"] = a.gpu_uuid
os.makedirs(a.out, exist_ok=True)
LOG = open(os.path.join(a.out, "metrics.jsonl"), "a")
LABEL = "PROVISIONAL — shared card, not a gated P3 measurement"
def log(**k):
    k["label"] = LABEL; k["t"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    LOG.write(json.dumps(k) + "\n"); LOG.flush(); print(json.dumps(k), flush=True)
import torch
MYPID = os.getpid()
def foreign_mib():
    q = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,gpu_uuid,used_memory", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
    tot = 0
    for ln in q.strip().splitlines():
        p, u, m = [x.strip() for x in ln.split(",")]
        if u == a.gpu_uuid and int(p) != MYPID:
            tot += int(m)
    return tot
def gpu_free_mib():
    q = subprocess.run(["nvidia-smi", "--query-gpu=uuid,memory.free,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
    for ln in q.strip().splitlines():
        u, f, t = [x.strip() for x in ln.split(",")]
        if u == a.gpu_uuid: return int(f), int(t)
base_foreign = foreign_mib(); free0, total = gpu_free_mib()
log(event="start", gpu_uuid=a.gpu_uuid, foreign_mib=base_foreign, free_mib=free0, total_mib=total, args=vars(a))
ABORT = {"why": None}
def watchdog():
    while not ABORT.get("done"):
        try:
            f = foreign_mib()
            if f > base_foreign + a.foreign_growth_mib and ABORT["why"] is None:
                ABORT["why"] = f"foreign process grew {base_foreign}->{f} MiB"
                log(event="watchdog_abort", foreign_mib=f)
        except Exception as e:
            pass
        time.sleep(5)
threading.Thread(target=watchdog, daemon=True).start()
frac = min(0.98, a.cap_gb * 1024 / total)
torch.cuda.set_per_process_memory_fraction(frac, 0)
log(event="mem_cap", cap_gb=a.cap_gb, fraction=frac)
import transformers, peft
from transformers import AutoTokenizer, AutoModelForCausalLM, AutoConfig
from peft import LoraConfig, get_peft_model
MP = sys.argv and os.environ["C27_MODEL_PATH"]
tok = AutoTokenizer.from_pretrained(MP)
cfg = AutoConfig.from_pretrained(MP)
kw = dict(dtype=torch.bfloat16, device_map={"": 0}, attn_implementation="sdpa")
if a.quant == "nf4":
    from transformers import BitsAndBytesConfig
    kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)
t0 = time.time()
model = AutoModelForCausalLM.from_pretrained(MP, **kw)
log(event="loaded", cls=type(model).__name__, secs=round(time.time() - t0, 1), alloc_gb=round(torch.cuda.memory_allocated() / 2**30, 2),
    versions=dict(torch=torch.__version__, transformers=transformers.__version__, peft=peft.__version__))
# fast-path report (GDN)
try:
    import fla; fla_ok = fla.__version__
except Exception: fla_ok = None
try:
    import causal_conv1d; cc_ok = True
except Exception: cc_ok = False
log(event="fastpath", fla=fla_ok, causal_conv1d=cc_ok)
names = [n for n, m in model.named_modules() if isinstance(m, torch.nn.Linear) or "Linear" in type(m).__name__]
lin = sorted({n.split(".")[-1] for n in names if not re.search(r"visual|vision|lm_head|embed|mtp", n)})
log(event="linear_leaf_names", names=lin)
TARGET = r".*(?<!visual)\.(?:layers)\.\d+\.(?:self_attn\.(?:q_proj|k_proj|v_proj|o_proj)|linear_attn\.(?:in_proj\w*|out_proj)|mlp\.(?:gate_proj|up_proj|down_proj))$"
model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
model.config.use_cache = False
if a.quant == "nf4":
    from peft import prepare_model_for_kbit_training
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False})
model.enable_input_require_grads()
lcfg = LoraConfig(r=32, lora_alpha=32, lora_dropout=0.05, target_modules=TARGET, bias="none", task_type="CAUSAL_LM")
model = get_peft_model(model, lcfg)
lora_params = {n: p for n, p in model.named_parameters() if "lora_" in n}
tgt = sorted({re.sub(r"\.\d+\.", ".N.", n.split(".lora_")[0]).split("layers.N.")[-1] for n in lora_params})
ntrain = sum(p.numel() for p in lora_params.values())
log(event="lora", n_tensors=len(lora_params), n_params=ntrain, targeted=tgt, vision_targeted=any(re.search("visual|vision", n) for n in lora_params))
# ---------- data ----------
rows = [json.loads(l) for l in open(os.environ["C27_DATA"])]
random.Random(0).shuffle(rows)
def encode(msgs):
    p = tok.apply_chat_template(msgs[:1], add_generation_prompt=True, tokenize=False)
    comp = msgs[1]["content"]
    if p.endswith("<think>\n") and comp.startswith("<think>\n"):
        comp = comp[len("<think>\n"):]
    pi = tok(p, add_special_tokens=False)["input_ids"]; ci = tok(comp + "<|im_end|>\n", add_special_tokens=False)["input_ids"]
    return pi + ci, [-100] * len(pi) + ci
enc, skipped = [], 0
for r in rows:
    ids, lab = encode(r["messages"])
    if len(ids) > a.max_len: skipped += 1; continue
    enc.append((ids, lab))
lens = sorted(len(x[0]) for x in enc)
log(event="data", n=len(enc), skipped_over_len=skipped, len_p50=lens[len(lens)//2], len_max=lens[-1], template_tail=repr(tok.apply_chat_template([{"role":"user","content":"x"}], add_generation_prompt=True, tokenize=False)[-30:]))
dev = torch.device("cuda:0")
from torch.utils.checkpoint import checkpoint
BASE = model.get_base_model()
def _chunk_ce(h, w, t):
    return torch.nn.functional.cross_entropy((h @ w.t()).float(), t, reduction="sum")
def fwd_loss(ids, lab, chunk=1024):
    """Chunked CE: final hidden states -> lm_head per 1024-token chunk under checkpoint (no full fp32 logits)."""
    x = torch.tensor([ids], device=dev); y = torch.tensor(lab, device=dev)
    keep = (y[1:] != -100).nonzero().squeeze(-1)
    h = BASE.model(input_ids=x).last_hidden_state[0][keep]
    tgt = y[1:][keep]; w = BASE.lm_head.weight
    tot = h.new_zeros((), dtype=torch.float32)
    for s0 in range(0, h.shape[0], chunk):
        tot = tot + checkpoint(_chunk_ce, h[s0:s0+chunk], w, tgt[s0:s0+chunk], use_reentrant=False)
    return tot, int(keep.numel())
opt = torch.optim.AdamW([p for p in lora_params.values()], lr=1e-4, weight_decay=0.0)
warm = max(1, math.ceil(0.03 * a.steps))
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: (s + 1) / warm if s < warm else 0.5 * (1 + math.cos(math.pi * (s - warm) / max(1, a.steps - warm))))
ever = {n: False for n in lora_params}
model.train(); torch.cuda.reset_peak_memory_stats()
i = 0; status = "ok"
try:
    for step in range(1, a.steps + 1):
        if ABORT["why"]: status = "aborted: " + ABORT["why"]; break
        ts = time.time(); batch = enc[i:i + a.accum]; i += a.accum
        ntok = sum(sum(1 for t in lab[1:] if t != -100) for _, lab in batch); seq_tok = sum(len(ids) for ids, _ in batch)
        tot = 0.0
        for ids, lab in batch:
            l, n = fwd_loss(ids, lab)
            (l / ntok).backward(); tot += l.item()
        for n_, p in lora_params.items():
            if p.grad is not None and float(p.grad.detach().abs().sum()) > 0: ever[n_] = True
        gn = torch.nn.utils.clip_grad_norm_(list(lora_params.values()), 1.0)
        opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
        torch.cuda.synchronize(); dt = time.time() - ts
        log(event="step", step=step, loss=tot / ntok, sup_tokens=ntok, seq_tokens=seq_tok, step_s=round(dt, 2), tok_per_s=round(seq_tok / dt, 1),
            grad_norm=float(gn), lr=sched.get_last_lr()[0], peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2),
            reserved_gb=round(torch.cuda.max_memory_reserved() / 2**30, 2))
except torch.cuda.OutOfMemoryError as e:
    status = "OOM in training: " + str(e)[:300]
cov = sum(ever.values())
if a.save_adapter and status == "ok":
    ad = os.path.join(a.out, "adapter"); model.save_pretrained(ad)
    log(event="adapter_saved", path=ad, files=sorted(os.listdir(ad)))
log(event="adapter_coverage", tensors_with_grad=cov, total=len(ever), missing=[n for n, v in ever.items() if not v][:20], status=status)
# ---------- memory probe at exact lengths (worst case: every position supervised) ----------
for L in [int(x) for x in a.probe_lens.split(",") if x]:
    if status != "ok" or ABORT["why"]: break
    torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
    try:
        ids = enc[0][0] * (L // len(enc[0][0]) + 1); ids = ids[:L]; lab = ids[:]
        ts = time.time(); l, n = fwd_loss(ids, lab); (l / n).backward(); torch.cuda.synchronize()
        opt.zero_grad(set_to_none=True)
        log(event="mem_probe", seq_len=L, peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2), reserved_gb=round(torch.cuda.max_memory_reserved() / 2**30, 2), fwd_bwd_s=round(time.time() - ts, 2), tok_per_s=round(L / (time.time() - ts), 1))
        if torch.cuda.max_memory_allocated() / 2**30 > 0.8 * a.cap_gb: log(event="mem_probe_stop", reason="peak > 80% of cap; not trying longer"); break
    except torch.cuda.OutOfMemoryError as e:
        log(event="mem_probe_oom", seq_len=L, err=str(e)[:200]); opt.zero_grad(set_to_none=True); break
ABORT["done"] = True
log(event="end", status=status, foreign_mib_end=foreign_mib())
