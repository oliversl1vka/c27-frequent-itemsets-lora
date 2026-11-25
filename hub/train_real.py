"""C27 real-data fine-tune on TRAIN render — LoRA on M (Qwen3.5-9B). H1-render gate required. One train slot."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import math
import os
import random
import re
import subprocess
import sys
import time

ARMS = {
    "R0": {"n_examples": 4000, "lr": 1e-4, "synthetic_frac": 0.0, "epochs": 2},
    "S3": {"n_examples": 8000, "lr": 1e-4, "synthetic_frac": 0.0, "epochs": 2},
    "S5": {"n_examples": 4000, "lr": 2e-4, "synthetic_frac": 0.0, "epochs": 2},
    "S6": {"n_examples": 4000, "lr": 1e-4, "synthetic_frac": 0.20, "epochs": 2},
    # D011-76 exploratory (post-plan): same S6 mix/n/epochs, only lr 2e-4.
    "E1": {"n_examples": 4000, "lr": 2e-4, "synthetic_frac": 0.20, "epochs": 2},
    # D011-77 exploratory: E1 baseline (lr 2e-4, 20% c27gen) with n=8000 (one factor: data size).
    "E2": {"n_examples": 8000, "lr": 2e-4, "synthetic_frac": 0.20, "epochs": 2},
    # D011-78 exploratory: E2 baseline (lr 2e-4, 20% c27gen) with n=16000 (one factor: data size).
    "E6": {"n_examples": 16000, "lr": 2e-4, "synthetic_frac": 0.20, "epochs": 2},
    # D011-80 exploratory: E6 baseline (lr 2e-4, 20% c27gen) with n=32000 (one factor: data size).
    "E7": {"n_examples": 32000, "lr": 2e-4, "synthetic_frac": 0.20, "epochs": 2},
    # D011-82 exploratory steps-matched control: identical E6 16k/20% mix pin, only epochs 2→4
    # (expected ~924 steps vs E6's 462 / E7's 928). Not 4 epochs on E7, and not a new mix.
    "E4": {"n_examples": 16000, "lr": 2e-4, "synthetic_frac": 0.20, "epochs": 4},
    # D011-84 exploratory: identical E6/E4 16k/20% mix pin, only epochs 4→6
    # (expected ~1387 steps vs E4's 925 / E6's 462). Not 6 epochs on E7, and not a new mix.
    "E8": {"n_examples": 16000, "lr": 2e-4, "synthetic_frac": 0.20, "epochs": 6},
    # D011-86 exploratory: identical E4 16k/20% mix/epochs/lr, only LoRA r 32→64
    # with pre-declared alpha=r=64 (scaling alpha/r stays 1). Seed 1 only. Not a new mix.
    "E5": {"n_examples": 16000, "lr": 2e-4, "synthetic_frac": 0.20, "epochs": 4, "lora_r": 64, "lora_alpha": 64},
    # D011-87 exploratory: identical E7 32k/20% mix pin, only epochs 2→4
    # (expected ~1856 steps vs E7's 928 / E4's 925). Not 4 epochs on the 16k mix, and not a new mix.
    # D011-88 registers seed 2 of the same pin; seed 3 remains refused.
    "E9": {"n_examples": 32000, "lr": 2e-4, "synthetic_frac": 0.20, "epochs": 4},
    # D011-67 owner-approved trace-format PILOT (Oliver t147u): R0 recipe exactly; data must be the derived trace_v1 render
    # of R0-s1's selection. Not a registered star arm; never replaces R0/S3 results.
    "RT": {"n_examples": 4000, "lr": 1e-4, "synthetic_frac": 0.0, "epochs": 2},
    # D011-68 owner-approved (t148s1317) matched-OPTIMIZER-STEP control: R0 data+recipe, per-step supervised-token target
    # 26700 -> exactly 104 steps (= RT_s1) at 2 epochs (audit/d050/trace/d68_step_match.py). NOT token/compute matched.
    "R0M": {"n_examples": 4000, "lr": 1e-4, "synthetic_frac": 0.0, "epochs": 2, "batch_tokens": 26700},
}  # D011-50: plan §"Training unit" R0 = 4k examples x 2 epochs (was a single pass); S-arms also 2 epochs (Oliver ruling t119u, one-factor-at-a-time)


def epoch_order(n, seed, epoch):
    """Epoch 1 keeps the order_examples() order; later epochs use a seed+epoch-derived permutation."""
    idx = list(range(n))
    if epoch > 1:
        random.Random(f"c27-epoch:{seed}:{epoch}").shuffle(idx)
    return idx

TARGET = (
    r".*(?<!visual)\.(?:layers)\.\d+\.(?:self_attn\.(?:q_proj|k_proj|v_proj|o_proj)|"
    r"linear_attn\.(?:in_proj\w*|out_proj)|mlp\.(?:gate_proj|up_proj|down_proj))$"
)
EFFECTIVE_BATCH_TOKENS = 64000
CKPT_INTERVAL_S = 30 * 60


def _this_file_sha256():
    path = os.path.abspath(__file__)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_require_gate():
    base = os.path.expanduser(os.environ.get("C27_H1RENDER_DIR", "~/c27_ops/h1render"))
    gate_py = os.path.join(base, "h1render_gate.py")
    if not os.path.isfile(gate_py):
        gate_py = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "src", "h1render", "h1render_gate.py")
        )
    spec = importlib.util.spec_from_file_location("h1render_gate", gate_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.require_gate


def _load_plan_g2():
    gate_py = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "src", "h1render", "plan_g2_gate.py")
    )
    spec = importlib.util.spec_from_file_location("plan_g2_gate", gate_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.require_plan_g2


def _lock_path():
    return os.path.expanduser(
        os.environ.get("C27_TRAIN_SLOT_LOCK", "~/c27_runs/train_slot.lock")
    )


def _peer_train_running():
    me = os.getpid()
    pat = r"python.*(pilot_train|train_real)\.py"
    try:
        r = subprocess.run(
            ["pgrep", "-u", str(os.getuid()), "-f", pat],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return False
    for ln in r.stdout.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            pid = int(ln)
        except ValueError:
            continue
        if pid != me:
            return True
    return False


def _refuse_slot_busy():
    print("REFUSE: train slot busy", flush=True)
    sys.exit(3)


def acquire_train_slot(arm, seed):
    if _peer_train_running():
        _refuse_slot_busy()
    lock_dir = os.path.dirname(_lock_path())
    os.makedirs(lock_dir, exist_ok=True)
    fd = os.open(_lock_path(), os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        _refuse_slot_busy()
    payload = json.dumps({"pid": os.getpid(), "arm": arm, "seed": seed}, sort_keys=True) + "\n"
    os.ftruncate(fd, 0)
    os.lseek(fd, 0, os.SEEK_SET)
    os.write(fd, payload.encode())
    return fd


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--gate-dir", required=True)
    ap.add_argument("--gpu_uuid", required=True)
    ap.add_argument("--cap_gb", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max_len", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-extra-seed", action="store_true")
    # D011-50 §12: pre-R0 2-epoch smoke (Sonnet N5 condition). Trains on the first N kept examples only; never an arm result.
    ap.add_argument("--smoke", type=int, default=0, metavar="N")
    return ap.parse_args(argv)


def validate_arm_seed(arm, seed, allow_extra_seed):
    if arm == "RT" and seed not in (1, 2):
        print("REFUSE: RT pilot seeds are 1 (D011-67) and 2 (D011-68 repeat)", flush=True)
        sys.exit(1)
    if arm == "R0M" and seed not in (1, 2):
        print("REFUSE: R0M seeds are 1 (D011-68) and 2 (D011-69)", flush=True)
        sys.exit(1)
    if arm not in ARMS:
        print(f"REFUSE: unknown arm {arm!r}", flush=True)
        sys.exit(1)
    if arm == "R0":
        if seed not in (1, 2, 3) and not allow_extra_seed:
            print("REFUSE: R0 seed must be 1..3", flush=True)
            sys.exit(1)
    elif arm == "E6":
        if seed not in (1, 2):
            print("REFUSE: E6 seed must be 1 (D011-78) or 2 (D011-79)", flush=True)
            sys.exit(1)
    elif arm == "E7":
        if seed not in (1, 2):
            print("REFUSE: E7 seed must be 1 (D011-80) or 2 (D011-81)", flush=True)
            sys.exit(1)
    elif arm == "E4":
        if seed not in (1, 2):
            print("REFUSE: E4 seed must be 1 (D011-82) or 2 (D011-83)", flush=True)
            sys.exit(1)
    elif arm == "E8":
        if seed != 1:
            print("REFUSE: E8 seed must be 1 (D011-84); seed 2 is not registered", flush=True)
            sys.exit(1)
    elif arm == "E5":
        if seed != 1:
            print("REFUSE: E5 seed must be 1 (D011-86); seed 2 is not registered", flush=True)
            sys.exit(1)
    elif arm == "E9":
        if seed not in (1, 2):
            print("REFUSE: E9 seed must be 1 (D011-87) or 2 (D011-88)", flush=True)
            sys.exit(1)
    elif arm not in ("RT", "R0M") and seed != 1 and not allow_extra_seed:
        print(f"REFUSE: {arm} seed must be 1 (use --allow-extra-seed)", flush=True)
        sys.exit(1)


def rank_key(row, data_sha):
    row_id = json.dumps(row, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(f"c27-train:{data_sha}:{row_id}".encode()).hexdigest()


def select_examples(all_rows, n, data_sha):
    ranked = sorted(all_rows, key=lambda r: rank_key(r, data_sha))
    return ranked[:n]


def order_examples(examples, seed):
    out = list(examples)
    random.Random(seed).shuffle(out)
    return out


def _s6_replace_indices(n_real, n_replace, data_sha):
    slots = list(range(n_real))
    slots.sort(
        key=lambda i: hashlib.sha256(f"c27-s6-slot:{data_sha}:{i}".encode()).hexdigest()
    )
    return set(slots[:n_replace])


def apply_s6_synthetic(real_selected, data_sha, synthetic_rows, n=None, synthetic_frac=None):
    """Swap in synthetic_frac of n rows. Defaults preserve the S6 4k/0.20 path exactly."""
    spec = ARMS["S6"]
    n = spec["n_examples"] if n is None else n
    frac = spec["synthetic_frac"] if synthetic_frac is None else synthetic_frac
    if len(real_selected) != n:
        print(f"REFUSE: apply_s6_synthetic expected {n} real rows, got {len(real_selected)}", flush=True)
        sys.exit(1)
    n_rep = int(round(n * frac))
    syn_pool = select_examples(synthetic_rows, n_rep, data_sha + ":synthetic")
    if len(syn_pool) != n_rep:
        print(f"REFUSE: apply_s6_synthetic needed {n_rep} synth rows, pool yielded {len(syn_pool)}", flush=True)
        sys.exit(1)
    replace_at = _s6_replace_indices(len(real_selected), n_rep, data_sha)
    out = []
    si = 0
    for i, row in enumerate(real_selected):
        if i in replace_at and si < len(syn_pool):
            out.append(syn_pool[si])
            si += 1
        else:
            out.append(row)
    return out


MIX_ROW_KEYS = ("case_sha256", "family_hash", "gold_bin", "gold_size", "messages", "n_rows", "source", "surface")


def _s6_src_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")


def rewrite_row_trace_v1(row):
    """Replace only <think> with trace_v1 compact; gold and non-message fields unchanged. Fail closed."""
    import sys
    src = _s6_src_dir()
    if src not in sys.path:
        sys.path.insert(0, src)
    from c27 import gen
    import c27.trace_v1 as T
    u = row["messages"][0]["content"]
    gold = row["messages"][1]["content"].split("</think>\n\n", 1)[1]
    trs = gen.parse_render(u.split("\n\n", 1)[1], row["surface"])
    ok, why = T.verify(trs, gold, variant="compact")
    if not ok:
        raise ValueError(f"trace_v1.verify failed for {row.get('case_sha256')}: {why}")
    think, _ = T.trace(trs, variant="compact")
    out = {k: row[k] for k in MIX_ROW_KEYS if k in row}
    out["messages"] = [
        {"role": "user", "content": u},
        {"role": "assistant", "content": f"<think>\n{think}\n</think>\n\n{gold}"},
    ]
    return out


def canonical_mix_sha256(rows):
    h = hashlib.sha256()
    for r in rows:
        rec = {k: r[k] for k in MIX_ROW_KEYS}
        h.update((json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n").encode())
    return h.hexdigest()


def finalize_s6_mix(selected):
    """Rewrite thinks and require C27_S6_MIX_SHA256 to match the arm's expected mix sha
    (historical env name; S6/E1 use the 4k mix, E2 the 8k mix, E6/E4/E8/E5 the 16k mix, E7/E9 the 32k mix). Used after apply_s6_synthetic."""
    expected = os.environ.get("C27_S6_MIX_SHA256")
    if not expected:
        print("REFUSE: S6 requires C27_S6_MIX_SHA256", flush=True)
        sys.exit(1)
    out = []
    for r in selected:
        out.append(rewrite_row_trace_v1(r))
    got = canonical_mix_sha256(out)
    if got != expected:
        print(f"REFUSE: S6 mix sha {got} != C27_S6_MIX_SHA256 {expected}", flush=True)
        sys.exit(1)
    return out



def load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def get_tokenizer():
    hook = os.environ.get("C27_TRAIN_TOKENIZER_MODULE")
    if hook:
        spec = importlib.util.spec_from_file_location("c27_train_tok", hook)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.make_tokenizer()
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    import torch  # noqa: F401 — real tokenizer path only used with training

    from transformers import AutoTokenizer

    mp = os.environ["C27_MODEL_PATH"]
    return AutoTokenizer.from_pretrained(mp)


def example_seq_len(row, tok, max_len_hint=None):
    if hasattr(tok, "sequence_length"):
        return tok.sequence_length(row)
    msgs = row["messages"]
    if hasattr(tok, "apply_chat_template"):
        p = tok.apply_chat_template(msgs[:1], add_generation_prompt=True, tokenize=False)
        comp = msgs[1]["content"]
        if p.endswith("<think>\n") and comp.startswith("<think>\n"):
            comp = comp[len("<think>\n") :]
        pi = tok(p, add_special_tokens=False)["input_ids"]
        ci = tok(comp + "<|im_end|>\n", add_special_tokens=False)["input_ids"]
        return len(pi) + len(ci)
    raise TypeError("tokenizer must implement sequence_length or apply_chat_template")


def length_filter(examples, tok, max_len):
    kept = []
    dropped_by_source = {}
    for row in examples:
        n = example_seq_len(row, tok, max_len)
        if n > max_len:
            src = row.get("source") or "unknown"
            dropped_by_source[src] = dropped_by_source.get(src, 0) + 1
            continue
        kept.append(row)
    return kept, dropped_by_source


def infer_max_len(examples, tok):
    if not examples:
        return 4096
    return max(example_seq_len(row, tok) for row in examples)


def lora_hparams(arm, arm_spec):
    """Default LoRA is r=32, alpha=32, dropout=0.05 for every arm except E5.
    E5 is the one registered rank change: r=64, alpha=64, dropout=0.05 (alpha=r so scaling stays 1)."""
    r = int(arm_spec.get("lora_r", 32))
    alpha = int(arm_spec.get("lora_alpha", 32))
    dropout = float(arm_spec.get("lora_dropout", 0.05))
    if arm == "E5":
        if r != 64 or alpha != 64 or abs(dropout - 0.05) > 1e-15:
            print("REFUSE: E5 must use LoRA r=64, alpha=64, dropout=0.05 (alpha=r so scaling stays 1)", flush=True)
            sys.exit(1)
    else:
        if r != 32 or alpha != 32 or abs(dropout - 0.05) > 1e-15:
            print("REFUSE: non-E5 arms must use LoRA r=32, alpha=32, dropout=0.05", flush=True)
            sys.exit(1)
    return r, alpha, dropout


def build_run_spec(args, arm_spec, data_sha, gate_dir, max_len, n_kept, n_selected):
    pass_path = os.path.join(args.gate_dir, "H1RENDER_GATE_PASS")
    gate_pass_sha = _file_sha256(pass_path) if os.path.isfile(pass_path) else None
    return {
        "arm": args.arm,
        "seed": args.seed,
        "hyperparameters": {
            "lora_r": lora_hparams(args.arm, arm_spec)[0],
            "lora_alpha": lora_hparams(args.arm, arm_spec)[1],
            "lora_dropout": lora_hparams(args.arm, arm_spec)[2],
            "target_modules_regex": TARGET,
            "lr": arm_spec["lr"],
            "warmup_frac": 0.03,
            "effective_batch_tokens": arm_spec.get("batch_tokens", EFFECTIVE_BATCH_TOKENS),
            "grad_clip": 1.0,
            "max_len": max_len,
            "n_examples_target": arm_spec["n_examples"],
            "epochs": arm_spec["epochs"],
            "synthetic_frac": arm_spec["synthetic_frac"],
        },
        "data_sha256": data_sha,
        "gate_pass_sha256": gate_pass_sha,
        "train_real_code_sha256": _this_file_sha256(),
        "n_selected": n_selected,
        "n_after_length_filter": n_kept,
        "dry_run": args.dry_run,
        "smoke_n": getattr(args, "smoke", 0),
    }


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def _setup_hf_offline():
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
    os.environ.pop("HF_TOKEN", None)
    os.environ.pop("HUGGING_FACE_HUB_TOKEN", None)


def run_training(args, arm_spec, encoded_batches_fn):
    import threading

    import peft
    import torch
    import transformers
    from peft import LoraConfig, get_peft_model
    from transformers import AutoConfig, AutoModelForCausalLM

    os.environ["CUDA_VISIBLE_DEVICES"] = args.gpu_uuid
    LOG = open(os.path.join(args.out, "metrics.jsonl"), "a", encoding="utf-8")

    def log(**k):
        k["t"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        LOG.write(json.dumps(k) + "\n")
        LOG.flush()

    MYPID = os.getpid()

    def foreign_mib():
        q = subprocess.run(
            [
                "nvidia-smi",
                "--query-compute-apps=pid,gpu_uuid,used_memory",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
        ).stdout
        tot = 0
        for ln in q.strip().splitlines():
            p, u, m = [x.strip() for x in ln.split(",")]
            if u == args.gpu_uuid and int(p) != MYPID:
                tot += int(m)
        return tot

    def gpu_free_mib():
        q = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=uuid,memory.free,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
        ).stdout
        for ln in q.strip().splitlines():
            u, f, t = [x.strip() for x in ln.split(",")]
            if u == args.gpu_uuid:
                return int(f), int(t)
        return 0, 1

    base_foreign = foreign_mib()
    free0, total = gpu_free_mib()
    log(event="start", gpu_uuid=args.gpu_uuid, foreign_mib=base_foreign, free_mib=free0, arm=args.arm, seed=args.seed)
    frac = min(0.98, args.cap_gb * 1024 / total)
    torch.cuda.set_per_process_memory_fraction(frac, 0)

    MP = os.environ["C27_MODEL_PATH"]
    tok = get_tokenizer()
    cfg = AutoConfig.from_pretrained(MP)
    kw = dict(dtype=torch.bfloat16, device_map={"": 0}, attn_implementation="sdpa")
    t0 = time.time()
    model = AutoModelForCausalLM.from_pretrained(MP, **kw)
    log(
        event="loaded",
        secs=round(time.time() - t0, 1),
        versions=dict(
            torch=torch.__version__,
            transformers=transformers.__version__,
            peft=peft.__version__,
        ),
    )
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.config.use_cache = False
    model.enable_input_require_grads()
    ckpt_dir = os.path.join(args.out, "ckpt")
    # executor review: no in-place resume (it restarted data at 0 with a fresh optimizer); ckpt is crash salvage only
    if os.path.isfile(os.path.join(ckpt_dir, "adapter_config.json")):
        log(event="end", status="REFUSE: existing ckpt in out dir; use a fresh out dir")
        return
    os.makedirs(ckpt_dir, exist_ok=True)
    if True:
        lora_r, lora_alpha, lora_dropout = lora_hparams(args.arm, arm_spec)
        lcfg = LoraConfig(
            r=lora_r,
            lora_alpha=lora_alpha,
            lora_dropout=lora_dropout,
            target_modules=TARGET,
            bias="none",
            task_type="CAUSAL_LM",
        )
        model = get_peft_model(model, lcfg)
    lora_params = {n: p for n, p in model.named_parameters() if "lora_" in n}
    random.seed(args.seed)
    torch.manual_seed(args.seed)

    enc = encoded_batches_fn(tok)
    if not enc:
        log(event="end", status="no_examples_after_filter")
        return

    dev = torch.device("cuda:0")
    from torch.utils.checkpoint import checkpoint

    BASE = model.get_base_model()

    def _chunk_ce(h, w, t):
        return torch.nn.functional.cross_entropy((h @ w.t()).float(), t, reduction="sum")

    def fwd_loss(ids, lab, chunk=1024):
        x = torch.tensor([ids], device=dev)
        y = torch.tensor(lab, device=dev)
        keep = (y[1:] != -100).nonzero().squeeze(-1)
        h = BASE.model(input_ids=x).last_hidden_state[0][keep]
        tgt = y[1:][keep]
        w = BASE.lm_head.weight
        tot = h.new_zeros((), dtype=torch.float32)
        for s0 in range(0, h.shape[0], chunk):
            tot = tot + checkpoint(
                _chunk_ce, h[s0 : s0 + chunk], w, tgt[s0 : s0 + chunk], use_reentrant=False
            )
        return tot, int(keep.numel())

    opt = torch.optim.AdamW([p for p in lora_params.values()], lr=arm_spec["lr"], weight_decay=0.0)
    epochs = arm_spec["epochs"]
    sup = [sum(1 for t in lab[1:] if t != -100) for _ids, lab in enc]
    plan = plan_batches(sup, [epoch_order(len(enc), args.seed, e) for e in range(1, epochs + 1)],
                        target=arm_spec.get("batch_tokens", EFFECTIVE_BATCH_TOKENS))
    total_steps = max(len(plan), 2)  # exact packed-batch count; packing restarts per epoch
    log(event="schedule", epochs=epochs, total_steps=total_steps, warmup_steps=max(1, math.ceil(0.03 * total_steps)))
    warm = max(1, math.ceil(0.03 * total_steps))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt,
        lambda s: (s + 1) / warm
        if s < warm
        else 0.5 * (1 + math.cos(math.pi * (s - warm) / max(1, total_steps - warm))),
    )

    ckpt_dir = os.path.join(args.out, "ckpt")
    last_ckpt = time.time()
    step = 0
    status = "ok"
    model.train()
    try:
        for epoch, idxs in plan:
            batch = [enc[k] for k in idxs]
            batch_sup = sum(sup[k] for k in idxs)
            step += 1
            ntok = batch_sup
            tot = 0.0
            for ids, lab in batch:
                l, n = fwd_loss(ids, lab)
                (l / ntok).backward()
                tot += l.item()
            gn = torch.nn.utils.clip_grad_norm_(list(lora_params.values()), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            log(event="step", step=step, epoch=epoch, loss=tot / ntok, sup_tokens=ntok, grad_norm=float(gn), lr=sched.get_last_lr()[0])
            if time.time() - last_ckpt >= CKPT_INTERVAL_S:
                model.save_pretrained(ckpt_dir)
                last_ckpt = time.time()
                log(event="checkpoint", path=ckpt_dir)
    except torch.cuda.OutOfMemoryError as e:
        status = "OOM: " + str(e)[:200]

    if status == "ok":
        ad = os.path.join(args.out, "adapter")
        model.save_pretrained(ad)
        log(event="adapter_saved", path=ad)
    log(event="end", status=status)


def plan_batches(sup, orders, target=EFFECTIVE_BATCH_TOKENS):
    """[(epoch, [example indices])...]: greedy packing to >= target supervised tokens, restarting at every epoch."""
    out = []
    for epoch, order in enumerate(orders, 1):
        cur, acc = [], 0
        for k in order:
            cur.append(k); acc += sup[k]
            if acc >= target:
                out.append((epoch, cur)); cur, acc = [], 0
        if cur:
            out.append((epoch, cur))
    return out


def count_steps(enc, target=EFFECTIVE_BATCH_TOKENS):
    """Number of optimizer steps the packing loop in run_training performs."""
    steps, sup = 0, 0
    for _ids, lab in enc:
        if sup == 0:
            steps += 1
        sup += sum(1 for t in lab[1:] if t != -100)
        if sup >= target:
            sup = 0
    return steps


def data_bound_to_gate(gate_dir, data_path, data_sha):
    """executor review: plan §8 orders H1-render PASS before TRAIN rendering, so the TRAIN file cannot sit in the
    gated packet. Instead the TRAIN render must ship <data>.manifest.json recording its own sha256 and the sha256
    of the H1RENDER_GATE_PASS it was rendered under; both must match now."""
    try:
        with open(data_path + ".manifest.json") as f:
            man = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False
    pass_path = os.path.join(gate_dir, "H1RENDER_GATE_PASS")
    if not os.path.isfile(pass_path):
        return False
    return man.get("data_sha256") == data_sha and man.get("gate_pass_sha256") == _file_sha256(pass_path)


RT_KIND = "C27_TRAIN_RENDER_DERIVED_TRACE_V1"


def arm_data_kind_ok(arm, data_path):
    """D011-67/70/72: RT, S3, and S5 must train on a derived trace_v1 render
    (RT_KIND + parent sha + own G3 PASS). S5 reuses the existing RT 4000-row render
    (arm_note must not be S3). S6 and exploratory E1/E2/E6/E7/E4/E8/E5/E9 are handled by the S6-family
    mix hook after plan-G2 (parent --data, not arm_data_kind_ok). Every other arm
    must NOT use the derived kind."""
    try:
        with open(data_path + ".manifest.json") as f:
            man = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False, "manifest unreadable"
    is_derived = man.get("kind") == RT_KIND
    if arm not in ("RT", "S3", "S5"):
        return (not is_derived), ("ok" if not is_derived else "trace render is RT/S3/S5-only")
    if not is_derived or not man.get("parent_data_sha256"):
        return False, f"{arm} requires the derived trace_v1 render"
    if arm == "S3" and man.get("arm_note") != "S3":
        return False, "S3 requires arm_note=S3 on the derived manifest"
    if arm in ("RT", "S5") and man.get("arm_note") == "S3":
        return False, f"{arm} must not use the S3 derived render"
    try:
        with open(data_path + ".g3.json") as f:
            g3 = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False, f"{arm} render has no G3 report"
    if not (g3.get("pass") is True and g3.get("data_sha256") == man.get("data_sha256")):
        return False, f"{arm} render G3 not PASS for this file"
    file_sha = _file_sha256(data_path)
    if man.get("data_sha256") != file_sha or g3.get("data_sha256") != file_sha:
        return False, f"{arm} manifest/G3 sha != file sha"
    n_want = ARMS[arm]["n_examples"]
    n_have = (man.get("counts") or {}).get("n_rows")
    if n_have != n_want:
        return False, f"{arm} expects {n_want} rows, manifest has {n_have}"
    return True, "ok"


def train_drop_ok(gate_dir, data_path, rows):
    """D011-50 §11: a REVIEWS.json verdict rendered against a TRAIN-side drop (entry field basis_train_drop_sha256)
    only holds if the TRAIN data really excludes those families. Require env C27_TRAIN_DROP = that file (sha match),
    manifest excluded_families_n == its family count, and no data row whose family_hash is in it."""
    rp = os.path.join(gate_dir, "REVIEWS.json")
    if not os.path.isfile(rp):
        return True, "no REVIEWS.json (require_gate already refuses this for real gates)"
    try:
        with open(rp) as f:
            revs = json.load(f).get("reviews") or []
    except (OSError, json.JSONDecodeError, AttributeError):
        return False, "REVIEWS.json unreadable"
    bases = {r.get("basis_train_drop_sha256") for r in revs if isinstance(r, dict) and r.get("basis_train_drop_sha256")}
    if not bases:
        return True, "no drop basis"
    if len(bases) != 1:
        return False, "multiple drop bases"
    path = os.environ.get("C27_TRAIN_DROP", "").strip()
    if not path or not os.path.isfile(path) or _file_sha256(path) not in bases:
        return False, "C27_TRAIN_DROP missing or sha mismatch"
    fams = json.load(open(path)).get("families") or []
    # D011-50 §16 option (b): optional amended exclude (giant kept; close units filtered).
    # Provenance drop (C27_TRAIN_DROP) must still match the REVIEWS basis sha; membership/count
    # checks use C27_TRAIN_DROP_AMENDED when set, which must be a strict subset of fams.
    path_eff = os.environ.get("C27_TRAIN_DROP_AMENDED", "").strip()
    if path_eff:
        if not os.path.isfile(path_eff):
            return False, "C27_TRAIN_DROP_AMENDED missing"
        fams_eff = json.load(open(path_eff)).get("families") or []
        if not set(map(str, fams_eff)).issubset(set(map(str, fams))):
            return False, "amended drop not a subset of basis drop"
        if len(fams_eff) >= len(fams):
            return False, "amended drop must remove at least one family"
        fams = fams_eff
    try:
        with open(data_path + ".manifest.json") as f:
            n = json.load(f).get("counts", {}).get("excluded_families_n")
    except (OSError, json.JSONDecodeError):
        return False, "manifest unreadable"
    if n != len(fams):
        return False, "manifest excluded_families_n != drop families"
    h16 = {hashlib.sha256(str(x).encode()).hexdigest()[:16] for x in fams}
    if any(r.get("family_hash") in h16 for r in rows):
        return False, "data contains a dropped family"
    return True, "ok"


def make_encode_fn(examples):
    def encoded_batches_fn(tok):
        enc = []
        for r in examples:
            msgs = r["messages"]
            p = tok.apply_chat_template(msgs[:1], add_generation_prompt=True, tokenize=False)
            comp = msgs[1]["content"]
            if p.endswith("<think>\n") and comp.startswith("<think>\n"):
                comp = comp[len("<think>\n") :]
            pi = tok(p, add_special_tokens=False)["input_ids"]
            ci = tok(comp + "<|im_end|>\n", add_special_tokens=False)["input_ids"]
            ids = pi + ci
            lab = [-100] * len(pi) + ci
            enc.append((ids, lab))
        return enc

    return encoded_batches_fn


def prepare_dataset(args, arm_spec, data_sha, all_rows):
    # E1 reuses the exact S6 mix; only lr may differ. Fail closed if the spec drifts.
    if args.arm == "E1":
        s6 = ARMS["S6"]
        if (arm_spec["n_examples"] != s6["n_examples"]
            or arm_spec["synthetic_frac"] != s6["synthetic_frac"]
            or arm_spec["epochs"] != s6["epochs"]):
            print("REFUSE: E1 must match S6 n/synth/epochs (only lr may differ)", flush=True)
            sys.exit(1)
    # E2 is the E1 baseline (lr 2e-4, 20% c27gen, 2 epochs) with n=8000 only.
    if args.arm == "E2":
        e1 = ARMS["E1"]
        if (arm_spec["lr"] != e1["lr"]
            or arm_spec["synthetic_frac"] != e1["synthetic_frac"]
            or arm_spec["epochs"] != e1["epochs"]
            or arm_spec["n_examples"] != 8000):
            print("REFUSE: E2 must match E1 lr/synth/epochs with n_examples=8000", flush=True)
            sys.exit(1)
        # Pin the 8k mix sha in-process (launcher also exports this). Historical env name.
        E2_MIX_SHA = "4a070e1b6264e2011f874b21e98944edf7c608300a168c23fff2e1648178a3f3"
        if os.environ.get("C27_S6_MIX_SHA256") != E2_MIX_SHA:
            print("REFUSE: E2 requires C27_S6_MIX_SHA256 to be the E2 8k mix sha", flush=True)
            sys.exit(1)
    # E6 is the E2 baseline (lr 2e-4, 20% c27gen, 2 epochs) with n=16000 only.
    if args.arm == "E6":
        e2 = ARMS["E2"]
        if (arm_spec["lr"] != e2["lr"]
            or arm_spec["synthetic_frac"] != e2["synthetic_frac"]
            or arm_spec["epochs"] != e2["epochs"]
            or arm_spec["n_examples"] != 16000):
            print("REFUSE: E6 must match E2 lr/synth/epochs with n_examples=16000", flush=True)
            sys.exit(1)
        E6_MIX_SHA = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"
        if os.environ.get("C27_S6_MIX_SHA256") != E6_MIX_SHA:
            print("REFUSE: E6 requires C27_S6_MIX_SHA256 to be the E6 16k mix sha", flush=True)
            sys.exit(1)
    # E7 is the E6 baseline (lr 2e-4, 20% c27gen, 2 epochs) with n=32000 only.
    if args.arm == "E7":
        e6 = ARMS["E6"]
        if (arm_spec["lr"] != e6["lr"]
            or arm_spec["synthetic_frac"] != e6["synthetic_frac"]
            or arm_spec["epochs"] != e6["epochs"]
            or arm_spec["n_examples"] != 32000):
            print("REFUSE: E7 must match E6 lr/synth/epochs with n_examples=32000", flush=True)
            sys.exit(1)
        E7_MIX_SHA = "37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927"
        if os.environ.get("C27_S6_MIX_SHA256") != E7_MIX_SHA:
            print("REFUSE: E7 requires C27_S6_MIX_SHA256 to be the E7 32k mix sha", flush=True)
            sys.exit(1)
    # E4 is the steps-matched control: identical E6 16k mix/lr/synth, epochs=4 only.
    if args.arm == "E4":
        e6 = ARMS["E6"]
        if (arm_spec["lr"] != e6["lr"]
            or arm_spec["synthetic_frac"] != e6["synthetic_frac"]
            or arm_spec["n_examples"] != 16000
            or arm_spec["epochs"] != 4):
            print("REFUSE: E4 must match E6 lr/synth/n=16000 with epochs=4", flush=True)
            sys.exit(1)
        E6_MIX_SHA = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"
        if os.environ.get("C27_S6_MIX_SHA256") != E6_MIX_SHA:
            print("REFUSE: E4 requires C27_S6_MIX_SHA256 to be the E6 16k mix sha", flush=True)
            sys.exit(1)
    # E8 continues the duration axis: identical E6/E4 16k mix/lr/synth, epochs=6 only.
    if args.arm == "E8":
        e6 = ARMS["E6"]
        if (arm_spec["lr"] != e6["lr"]
            or arm_spec["synthetic_frac"] != e6["synthetic_frac"]
            or arm_spec["n_examples"] != 16000
            or arm_spec["epochs"] != 6):
            print("REFUSE: E8 must match E6 lr/synth/n=16000 with epochs=6", flush=True)
            sys.exit(1)
        E6_MIX_SHA = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"
        if os.environ.get("C27_S6_MIX_SHA256") != E6_MIX_SHA:
            print("REFUSE: E8 requires C27_S6_MIX_SHA256 to be the E6 16k mix sha", flush=True)
            sys.exit(1)
    # E5 is the LoRA-rank contrast: identical E4 16k mix/lr/synth/epochs=4, r=64 and alpha=64 only.
    if args.arm == "E5":
        e4 = ARMS["E4"]
        if (arm_spec["lr"] != e4["lr"]
            or arm_spec["synthetic_frac"] != e4["synthetic_frac"]
            or arm_spec["n_examples"] != 16000
            or arm_spec["epochs"] != 4
            or int(arm_spec.get("lora_r", 0)) != 64
            or int(arm_spec.get("lora_alpha", 0)) != 64):
            print("REFUSE: E5 must match E4 lr/synth/n=16000/epochs=4 with LoRA r=64, alpha=64", flush=True)
            sys.exit(1)
        E6_MIX_SHA = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"
        if os.environ.get("C27_S6_MIX_SHA256") != E6_MIX_SHA:
            print("REFUSE: E5 requires C27_S6_MIX_SHA256 to be the E6 16k mix sha", flush=True)
            sys.exit(1)
        lora_hparams("E5", arm_spec)
    # E9 continues the duration axis on the 32k mix: identical E7 32k mix/lr/synth, epochs=4 only.
    if args.arm == "E9":
        e7 = ARMS["E7"]
        if (arm_spec["lr"] != e7["lr"]
            or arm_spec["synthetic_frac"] != e7["synthetic_frac"]
            or arm_spec["n_examples"] != 32000
            or arm_spec["epochs"] != 4):
            print("REFUSE: E9 must match E7 lr/synth/n=32000 with epochs=4", flush=True)
            sys.exit(1)
        E7_MIX_SHA = "37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927"
        if os.environ.get("C27_S6_MIX_SHA256") != E7_MIX_SHA:
            print("REFUSE: E9 requires C27_S6_MIX_SHA256 to be the E7 32k mix sha", flush=True)
            sys.exit(1)
        lora_hparams("E9", arm_spec)
    selected = select_examples(all_rows, arm_spec["n_examples"], data_sha)
    if arm_spec["synthetic_frac"] > 0:
        syn_path = os.environ.get("C27_SYNTHETIC_DATA")
        if not syn_path:
            print("REFUSE: S6-family mix requires C27_SYNTHETIC_DATA", flush=True)
            sys.exit(1)
        syn_rows = load_jsonl(syn_path)
        # Pass n/frac explicitly so a default (S6 4k/0.20) cannot silently apply to E2.
        selected = apply_s6_synthetic(
            selected, data_sha, syn_rows,
            n=arm_spec["n_examples"], synthetic_frac=arm_spec["synthetic_frac"],
        )
        # C27_S6_MIX_SHA256 is the arm's expected mix sha (S6/E1 4k, E2 8k, E6/E4/E8/E5 16k, or E7/E9 32k), not S6-only.
        selected = finalize_s6_mix(selected)
    ordered = order_examples(selected, args.seed)
    tok = get_tokenizer()
    max_len = args.max_len if args.max_len is not None else infer_max_len(ordered, tok)
    kept, dropped = length_filter(ordered, tok, max_len)
    if arm_spec["synthetic_frac"] > 0 and dropped:
        print(f"REFUSE: S6 length_filter dropped rows {dropped}", flush=True)
        sys.exit(1)
    return ordered, kept, dropped, max_len, len(selected)


def main(argv=None):
    args = parse_args(argv)
    _setup_hf_offline()
    require_gate = _load_require_gate()
    if not require_gate(args.gate_dir):
        print("REFUSE: H1-render gate not PASS", flush=True)
        sys.exit(2)
    data_sha = _file_sha256(args.data)
    if not data_bound_to_gate(args.gate_dir, args.data, data_sha):
        print("REFUSE: --data not bound to the current gate (data.manifest.json data_sha256/gate_pass_sha256)", flush=True)
        sys.exit(2)
    require_plan_g2 = _load_plan_g2()
    ok, reason = require_plan_g2(gate_dir=args.gate_dir, data_path=args.data)
    if not ok:
        print(f"REFUSE: plan-G2 not PASS: {reason}", flush=True)
        sys.exit(2)
    validate_arm_seed(args.arm, args.seed, args.allow_extra_seed)
    ok_kind, why_kind = arm_data_kind_ok(args.arm, args.data)
    if not ok_kind:
        print(f"REFUSE: {why_kind}", flush=True)
        sys.exit(2)
    arm_spec = ARMS[args.arm]
    slot_fd = acquire_train_slot(args.arm, args.seed)
    os.makedirs(args.out, exist_ok=True)
    all_rows = load_jsonl(args.data)
    ok, reason = train_drop_ok(args.gate_dir, args.data, all_rows)
    if not ok:
        print(f"REFUSE: TRAIN drop binding: {reason}", flush=True)
        sys.exit(2)
    ordered, kept, dropped, max_len, n_selected = prepare_dataset(
        args, arm_spec, data_sha, all_rows
    )
    write_json(os.path.join(args.out, "length_filter.json"), dropped)
    if args.smoke:
        if args.smoke < 2 or "/smoke" not in os.path.abspath(args.out):
            print("REFUSE: --smoke needs N>=2 and an --out path containing /smoke", flush=True)
            sys.exit(2)
        kept = kept[: args.smoke]
    spec = build_run_spec(args, arm_spec, data_sha, args.gate_dir, max_len, len(kept), n_selected)
    write_json(os.path.join(args.out, "run_spec.json"), spec)
    if args.dry_run:
        print(json.dumps({"event": "dry_run_ok", "n_kept": len(kept)}), flush=True)
        os.close(slot_fd)
        return
    run_training(args, arm_spec, make_encode_fn(kept))
    os.close(slot_fd)


if __name__ == "__main__":
    main()
