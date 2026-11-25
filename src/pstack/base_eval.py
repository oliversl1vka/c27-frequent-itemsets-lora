"""Untrained base-model DEV inference eval (independent per-rung ladder per D003 R-2; PLAN v4 §4.2 token-id answer path).

Real data requires H1-render gate PASS. Synthetic mode uses c27gen only."""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import importlib.util
import json
import os
import re
import statistics
import sys
import time
import urllib.request
from typing import Any, Callable

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, os.path.join(_REPO_ROOT, "src"))

from c27.gen import KMAX, MINSUP, PROMPT_TMPL, conforms, make_case  # noqa: E402

MODEL = "qwen3.5-9b"
SAMP = dict(
    temperature=0.6,
    top_p=0.95,
    top_k=20,
    presence_penalty=0.0,
    repetition_penalty=1.0,
)
CLOSER_STR = "\n</think>\n\n"
REFUSE_MSG = "REFUSE: H1-render gate not PASS"


# D011-68: opt-in reasoning-text capture (off by default; scoring unaffected). Set by --save-think-dir.
SAVE_THINK_DIR = None


def _save_think(case_id: str, draw: int, rung, text: str) -> None:
    if not SAVE_THINK_DIR:
        return
    try:  # never let capture I/O affect the eval record (Sonnet d068 #8)
        os.makedirs(SAVE_THINK_DIR, exist_ok=True)
        path = os.path.join(SAVE_THINK_DIR, f"{sha16(case_id)}_{draw}_{rung}.txt")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception as e:  # noqa: BLE001 — capture must never affect the eval record
        print(f"save_think failed: {type(e).__name__}", file=sys.stderr, flush=True)


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def derive_seed(*parts: str) -> int:
    h = hashlib.sha256("".join(parts).encode()).digest()
    return int.from_bytes(h[:8], "big") % (2**31)


def looped(text: str, win: int = 200, reps: int = 4) -> bool:
    t = text[-win * (reps + 1) * 3 :]
    if len(t) < win * reps:
        return False
    tail = t[-win:]
    return t.count(tail) >= reps


def parse_answer(ans: str):
    m = re.search(r"\{.*\}", ans, re.S)
    if not m:
        return None
    s = m.group(0)
    for end in range(len(s), 0, -1):
        if s[end - 1] != "}":
            continue
        try:
            d = json.loads(s[:end])
            break
        except Exception:
            continue
    else:
        return None
    try:
        return {(tuple(sorted(x["items"])), int(x["support"])) for x in d["itemsets"]}
    except Exception:
        return None


def _import_h1render_gate():
    env_base = os.environ.get("C27_H1RENDER_DIR")
    candidates = []
    if env_base:
        candidates.append(os.path.abspath(env_base))
    candidates.append(os.path.expanduser("~/c27_ops/h1render"))
    candidates.append(os.path.join(os.path.dirname(__file__), "..", "h1render"))
    for base in candidates:
        mod_path = os.path.join(os.path.abspath(base), "h1render_gate.py")
        if os.path.isfile(mod_path):
            spec = importlib.util.spec_from_file_location("h1render_gate", mod_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("h1render_gate not found")


def _load_plan_g2():
    mod_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "h1render", "plan_g2_gate.py")
    )
    spec = importlib.util.spec_from_file_location("plan_g2_gate", mod_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.require_plan_g2


def default_gate_dir() -> str:
    return os.path.expanduser(os.environ.get("C27_H1RENDER_DIR", "~/c27_ops/h1render"))


def prompt_text(case: dict, tokenizer) -> str:
    item_desc = "column=value" if case["surface"] == "attribute" else "one listed ingredient"
    user = PROMPT_TMPL.format(
        kmax=KMAX,
        minsup=MINSUP,
        surface=case["surface"],
        item_desc=item_desc,
        table=case["rendered"],
    )
    return tokenizer.apply_chat_template(
        [{"role": "user", "content": user}],
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=True,
    )


def thinking_stop_id(tokenizer) -> int:
    ids = tokenizer.encode("</think>", add_special_tokens=False)
    if not ids:
        raise ValueError("tokenizer cannot encode </think>")
    return ids[-1]


def closer_ids(tokenizer) -> list[int]:
    return list(tokenizer.encode(CLOSER_STR, add_special_tokens=False))


def normalize_case(raw: dict) -> dict:
    cid = raw.get("case_id") or raw.get("id")
    if not cid or raw.get("surface") not in ("attribute", "transaction") or "rendered" not in raw:
        raise ValueError("invalid case line")
    return {"case_id": str(cid), "surface": raw["surface"], "rendered": raw["rendered"]}


def load_cases_jsonl(path: str) -> list[dict]:
    cases = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            cases.append(normalize_case(json.loads(line)))
    return cases


def synthetic_cases(n: int) -> list[dict]:
    out = []
    seed = 0
    while len(out) < n:
        c = make_case(seed, surface=["attribute", "transaction"][len(out) % 2])
        seed += 1
        if not conforms(c):
            continue
        out.append(
            {
                "case_id": c["id"],
                "surface": c["surface"],
                "rendered": c["rendered"],
            }
        )
    return out


def item_path(outdir: str, case_id: str, draw: int) -> str:
    return os.path.join(outdir, "raw", f"{sha16(case_id)}_{draw}.json")


def item_complete(rec: dict, rungs: list[int]) -> bool:
    if not isinstance(rec, dict):
        return False
    rg = rec.get("rungs")
    if not isinstance(rg, dict):
        return False
    return all(str(r) in rg for r in rungs)


def atomic_write_json(path: str, payload: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=0)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def run_ladder(
    *,
    case_id: str,
    draw: int,
    prompt_ids: list[int],
    tokenizer,
    post: Callable[[str, dict], dict],
    rungs: list[int],
    answer_cap: int,
    stop_id: int,
    closer: list[int],
) -> dict:
    """D003 R-2 (supersedes plan §4.2 nesting): resubmission is not bit-exact on vLLM 0.32.0 + Qwen3.5-9B, so every
    rung is an independent trace from the original prompt (max_tokens = rung, stop on the </think> id), with its own
    derived seed. The §4.2 single answer path is kept: each rung's answer comes from resubmitting that rung's own
    thinking token ids plus the closer ids (the closer replaces the model's </think>), with answer cap A."""
    rung_out: dict[str, dict] = {}
    n_req = 0
    for r in rungs:
        tr = post(
            "/completions",
            dict(
                model=MODEL,
                prompt=prompt_ids,
                max_tokens=r,
                seed=derive_seed(f"c27-base:{case_id}|{draw}|trace|{r}"),
                stop_token_ids=[stop_id],
                return_token_ids=True,
                **SAMP,
            ),
        )
        n_req += 1
        ch = tr["choices"][0]
        if ch.get("token_ids") is None:
            # never re-encode text (not token-exact); the server must return token ids
            raise RuntimeError("server did not return token_ids (needs vLLM return_token_ids support)")
        think_ids = list(ch["token_ids"])
        if think_ids and think_ids[-1] == stop_id:
            think_ids = think_ids[:-1]
        natural = ch.get("finish_reason") == "stop"
        think_text = tokenizer.decode(think_ids)
        trace_loop = looped(think_text)
        _save_think(case_id, draw, r, think_text)
        a = post(
            "/completions",
            dict(
                model=MODEL,
                prompt=prompt_ids + think_ids + closer,
                max_tokens=answer_cap,
                seed=derive_seed(f"c27-base:{case_id}|{draw}|ans|{r}"),
                **SAMP,
            ),
        )
        n_req += 1
        ach = a["choices"][0]
        ans_text = ach.get("text") or ""
        rung_out[str(r)] = {
            "n_think_tokens": len(think_ids),
            "natural_finish": natural,
            "trace_cap_hit": ch.get("finish_reason") == "length",
            "parse_ok": parse_answer(ans_text) is not None,
            "looped": trace_loop,
            "cap_hit": ach.get("finish_reason") == "length",
            "answer": ans_text,
            "answer_tokens": a.get("usage", {}).get("completion_tokens"),
        }
    return {
        "case_id": case_id,
        "draw": draw,
        "surface": None,
        "ladder": "independent_per_rung_D003_R2",
        "answer_requests": len(rungs),
        "requests": n_req,
        "rungs": rung_out,
    }


def build_summary(records: list[dict], rungs: list[int], wall_s: float) -> dict:
    ok = [r for r in records if "error" not in r]
    by_rung = {}
    for r in rungs:
        rs = [rec["rungs"][str(r)] for rec in ok if str(r) in rec.get("rungs", {})]
        n = len(rs)
        by_rung[str(r)] = {
            "n": n,
            "parse_ok_rate": round(sum(1 for x in rs if x.get("parse_ok")) / max(1, n), 4),
            "loop_rate": round(sum(1 for x in rs if x.get("looped")) / max(1, n), 4),
            "cap_hit_rate": round(sum(1 for x in rs if x.get("cap_hit")) / max(1, n), 4),
            "mean_think_tokens": round(statistics.mean(x.get("n_think_tokens", 0) for x in rs), 2)
            if rs
            else None,
            "natural_finish_rate": round(
                sum(1 for x in rs if x.get("natural_finish")) / max(1, n), 4
            ),
        }
    total_ans_tok = sum(
        rec.get("rungs", {}).get(str(max(rungs)), {}).get("answer_tokens") or 0 for rec in ok
    )
    return {
        "stage": "base-eval",
        "model": MODEL,
        "n_items": len(records),
        "n_ok": len(ok),
        "n_errors": len(records) - len(ok),
        "rungs": rungs,
        "by_rung": by_rung,
        "wall_s": round(wall_s, 2),
        "throughput_items_per_h": round(len(ok) / max(wall_s, 1e-6) * 3600, 2) if ok else None,
        "mean_answer_requests": round(
            statistics.mean(rec.get("answer_requests", 0) for rec in ok), 3
        )
        if ok
        else None,
    }


def make_http_poster(port: int):
    url = f"http://127.0.0.1:{port}/v1"

    def post(path: str, body: dict, timeout: int = 7200) -> dict:
        req = urllib.request.Request(
            url + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())

    return post


def load_tokenizer(model_path: str):
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(model_path)


def run_eval(
    *,
    cases: list[dict],
    outdir: str,
    port: int,
    rungs: list[int],
    draws: int,
    answer_cap: int,
    conc: int,
    tokenizer,
    post: Callable[[str, dict], dict],
    draw_indices: list[int] | None = None,
) -> int:
    os.makedirs(os.path.join(outdir, "raw"), exist_ok=True)
    dlist = list(range(draws)) if draw_indices is None else list(draw_indices)
    stop_id = thinking_stop_id(tokenizer)
    closer = closer_ids(tokenizer)
    work: list[tuple[dict, int]] = []
    for case in cases:
        for draw in dlist:
            path = item_path(outdir, case["case_id"], draw)
            if os.path.isfile(path):
                try:
                    with open(path, encoding="utf-8") as f:
                        if item_complete(json.load(f), rungs):
                            continue
                except (json.JSONDecodeError, OSError):
                    pass
            work.append((case, draw))

    print(
        f"cases={len(cases)} draws={draws} pending={len(work)} rungs={rungs} conc={conc}",
        flush=True,
    )
    t0 = time.time()
    records: list[dict] = []

    def one(case: dict, draw: int) -> dict:
        pstr = prompt_text(case, tokenizer)
        prompt_ids = list(tokenizer.encode(pstr, add_special_tokens=False))
        rec = run_ladder(
            case_id=case["case_id"],
            draw=draw,
            prompt_ids=prompt_ids,
            tokenizer=tokenizer,
            post=post,
            rungs=rungs,
            answer_cap=answer_cap,
            stop_id=stop_id,
            closer=closer,
        )
        rec["surface"] = case["surface"]
        path = item_path(outdir, case["case_id"], draw)
        atomic_write_json(path, rec)
        return rec

    run_errors: list[dict] = []  # this invocation only; errors.jsonl keeps history; n_missing is authoritative
    with cf.ThreadPoolExecutor(conc) as ex:
        futs = {ex.submit(one, c, d): (c, d) for c, d in work}
        for fut in cf.as_completed(futs):
            c, d = futs[fut]
            try:
                records.append(fut.result())
            except Exception as e:
                err = {"case_id": c["case_id"], "draw": d, "error": repr(e)[:300],
                       "t": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
                records.append(err)
                run_errors.append(err)
                # D011-58: never discard per-item failures — log line + append-only errors.jsonl
                print("ITEM_ERROR " + json.dumps(err), flush=True)
                try:
                    with open(os.path.join(outdir, "errors.jsonl"), "a", encoding="utf-8") as ef:
                        ef.write(json.dumps(err) + "\n")
                except OSError as we:
                    print(f"ITEM_ERROR_LOG_WRITE_FAILED {we!r}", flush=True)

    all_records: list[dict] = []
    for case in cases:
        for draw in dlist:
            path = item_path(outdir, case["case_id"], draw)
            if not os.path.isfile(path):
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    rec = json.load(f)
                if item_complete(rec, rungs):
                    all_records.append(rec)
            except (json.JSONDecodeError, OSError):
                pass

    wall = time.time() - t0
    records = all_records
    summary = build_summary(records, rungs, wall)
    n_expected = len(cases) * len(dlist)
    summary.update(n_expected=n_expected, n_missing=n_expected - len(records), run_errors=len(run_errors))
    atomic_write_json(os.path.join(outdir, "summary.json"), summary)
    print("SUMMARY " + json.dumps({k: v for k, v in summary.items() if k != "by_rung"}), flush=True)
    return 3 if summary["n_missing"] else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Base model nested-ladder DEV eval")
    ap.add_argument("--cases", help="JSONL cases (real DEV)")
    ap.add_argument("--gate-dir", default=None, help="H1-render outdir for require_gate")
    ap.add_argument("--out", required=True)
    ap.add_argument("--port", type=int, default=8129)
    ap.add_argument("--rungs", default="8192,16384,32768,65536,131072")
    ap.add_argument("--draws", type=int, default=3)  # plan §4.2: base 3 draws
    ap.add_argument("--draw-index", type=int, default=None,
                    help="D011-62: run ONLY this draw index (adapter k paired with seed/draw k-1, PLAN L590); must be < --draws")
    ap.add_argument("--answer-cap", type=int, default=4096)
    ap.add_argument("--conc", type=int, default=32)
    ap.add_argument("--tokenizer", default=os.environ.get("C27_MODEL_PATH"))
    ap.add_argument("--save-think-dir", default=None, help="D011-68: write decoded reasoning text per case/draw/rung")
    ap.add_argument("--synthetic", type=int, default=0, metavar="N")
    args = ap.parse_args(argv)
    global SAVE_THINK_DIR
    SAVE_THINK_DIR = os.path.expanduser(args.save_think_dir) if args.save_think_dir else None

    if args.synthetic and args.cases:
        print("REFUSE: --synthetic and --cases are mutually exclusive", file=sys.stderr)
        return 2
    if not args.synthetic and not args.cases:
        print("REFUSE: --cases required unless --synthetic N", file=sys.stderr)
        return 2

    gate_dir = args.gate_dir
    if not args.synthetic:
        if not gate_dir:
            print("REFUSE: --gate-dir (H1-render outdir) required for real cases", file=sys.stderr)
            return 2
        gate_mod = _import_h1render_gate()
        if not gate_mod.require_gate(gate_dir):
            print(REFUSE_MSG, file=sys.stderr)
            return 2
        require_plan_g2 = _load_plan_g2()
        ok, reason = require_plan_g2(gate_dir=gate_dir)
        if not ok:
            print(f"REFUSE: plan-G2 not PASS: {reason}", file=sys.stderr)
            return 2
        cases = load_cases_jsonl(args.cases)
    else:
        cases = synthetic_cases(args.synthetic)

    if not args.tokenizer:
        print("REFUSE: --tokenizer or C27_MODEL_PATH required", file=sys.stderr)
        return 2

    if args.draw_index is not None and not (0 <= args.draw_index < args.draws):
        print("REFUSE: --draw-index must be in [0, --draws)", file=sys.stderr)
        return 2
    tok = load_tokenizer(args.tokenizer)
    post = make_http_poster(args.port)
    rungs = [int(x.strip()) for x in args.rungs.split(",") if x.strip()]
    return run_eval(
        cases=cases,
        outdir=args.out,
        port=args.port,
        rungs=rungs,
        draws=args.draws,
        answer_cap=args.answer_cap,
        conc=args.conc,
        tokenizer=tok,
        post=post,
        draw_indices=None if args.draw_index is None else [args.draw_index],
    )


if __name__ == "__main__":
    sys.exit(main())
