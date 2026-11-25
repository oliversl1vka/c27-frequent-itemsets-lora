"""G3 quality gate on train_render.jsonl (PLAN §3.7): 100% case rules before real training."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "src"))
sys.path.insert(0, os.path.join(_REPO, "src", "sampler"))

from c27.gen import KMAX, MINSUP, PROMPT_TMPL, gold_json, parse_render, scratch  # noqa: E402
from c27.miners import mine_agreed  # noqa: E402
import sampler as S  # noqa: E402

SCRATCH_CAP = 24576
DEFAULT_ANSWER_CAP = 4096


def _file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write_json(path: str, obj: dict) -> None:
    tmp = path + ".tmp"
    body = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    with open(tmp, "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def _user_table(user: str) -> str:
    if "\n\n" not in user:
        return ""
    return user.rsplit("\n\n", 1)[-1]


def _assistant_gold(assistant: str) -> str:
    marker = "</think>\n\n"
    if marker not in assistant:
        return ""
    return assistant.split(marker, 1)[1]


def _load_base_eval_prompt():
    path = os.path.join(_REPO, "src", "pstack", "base_eval.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("base_eval_g3", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "prompt_text"):
        return None
    return mod


def _load_parse_answer():
    path = os.path.join(_REPO, "src", "pstack", "base_eval.py")
    spec = importlib.util.spec_from_file_location("base_eval_g3_parse", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, "parse_answer", None)


def _gold_support_ok(gold_str: str) -> bool:
    try:
        data = json.loads(gold_str)
    except json.JSONDecodeError:
        return False
    for item in data.get("itemsets") or []:
        if int(item.get("support", 0)) < MINSUP:
            return False
        if len(item.get("items") or []) > KMAX:
            return False
    return True


def _stress_ok(n_rows: int, row: dict) -> bool:
    if S.ROWS[0] <= n_rows <= S.ROWS[1]:
        return True
    if 16 <= n_rows <= 20 and row.get("stress"):
        return True
    return False


def check_file(
    data_path: str,
    *,
    tokenizer_path: str | None = None,
    answer_cap: int = DEFAULT_ANSWER_CAP,
    max_seq: int | None = None,
) -> tuple[dict, int]:
    fails: dict[str, int] = {}
    not_run: list[str] = []

    def bump(rule: str, n: int = 1) -> None:
        fails[rule] = fails.get(rule, 0) + n

    parse_answer_fn = _load_parse_answer()
    if parse_answer_fn is None:
        not_run.append("answer_schema")

    base_eval = _load_base_eval_prompt()
    if base_eval is None:
        not_run.append("template_train_vs_inference")

    tokenizer = None
    if tokenizer_path:
        from transformers import AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(tokenizer_path)
    else:
        not_run.extend(["gold_tokens_le_A_over_1_5", "scratch_tokens_le_cap", "total_tokens_le_max_seq"])

    if max_seq is None:
        if "total_tokens_le_max_seq" not in not_run:
            not_run.append("total_tokens_le_max_seq")

    n_cases = 0
    with open(data_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            n_cases += 1
            row = json.loads(line)
            msgs = row.get("messages") or []
            if len(msgs) < 2:
                bump("messages_shape")
                continue
            user = msgs[0].get("content") or ""
            assistant = msgs[1].get("content") or ""
            surface = row.get("surface")
            if surface not in ("attribute", "transaction"):
                bump("surface")
                continue
            rendered = _user_table(user)
            if not rendered:
                bump("user_table")
                continue
            try:
                parsed = parse_render(rendered, surface)
            except Exception:
                bump("parse_render")
                continue
            n_rows_field = row.get("n_rows")
            parsed_rows = len(parsed)
            if n_rows_field != parsed_rows:
                bump("n_rows_mismatch")
            if not _stress_ok(parsed_rows, row):
                bump("n_rows_range")
            item_desc = "column=value" if surface == "attribute" else "one listed ingredient"
            rebuilt = PROMPT_TMPL.format(
                kmax=KMAX,
                minsup=MINSUP,
                surface=surface,
                item_desc=item_desc,
                table=rendered,
            )
            if rebuilt != user:
                bump("template_rebuild")
            if base_eval is not None and tokenizer is not None:
                case = {"surface": surface, "rendered": rendered}
                try:
                    infer = base_eval.prompt_text(case, tokenizer)
                except Exception:
                    bump("template_train_vs_inference")
                else:
                    if user not in infer:
                        bump("template_train_vs_inference")
            gold_str = _assistant_gold(assistant)
            if not gold_str or not _gold_support_ok(gold_str):
                bump("gold_support")
            if parse_answer_fn is not None and parse_answer_fn(gold_str) is None:
                bump("answer_schema")
            rt_gold, agree, _ = mine_agreed(parsed, MINSUP, KMAX)
            if not agree or gold_json(rt_gold) != gold_str:
                bump("mine_agreed")
            if tokenizer is not None:
                gtok = len(tokenizer.encode(gold_str, add_special_tokens=False))
                if gtok > answer_cap / 1.5:
                    bump("gold_tokens_le_A_over_1_5")
                sc_case = {"rendered": rendered, "surface": surface, "gold": gold_str}
                stok = len(tokenizer.encode(scratch(sc_case), add_special_tokens=False))
                if stok > SCRATCH_CAP:
                    bump("scratch_tokens_le_cap")
                if max_seq is not None:
                    full = user + assistant
                    tot = len(tokenizer.encode(full, add_special_tokens=False))
                    if tot > max_seq:
                        bump("total_tokens_le_max_seq")

    report = {
        "kind": "C27_G3_REPORT",
        "data_sha256": _file_sha256(data_path),
        "n_cases": n_cases,
        "fails": fails,
        "not_run": sorted(set(not_run)),
        "answer_cap": answer_cap,
        "max_seq": max_seq,
        "pass": not fails and not not_run and n_cases > 0,
    }
    return report, n_cases


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="G3 check on train_render JSONL")
    ap.add_argument("data")
    ap.add_argument("--tokenizer")
    ap.add_argument("--answer-cap", type=int, default=DEFAULT_ANSWER_CAP)
    ap.add_argument("--max-seq", type=int, default=None)
    args = ap.parse_args(argv)
    if not os.path.isfile(args.data):
        print(f"REFUSE: missing {args.data}", flush=True)
        return 2
    report, _n = check_file(
        args.data,
        tokenizer_path=args.tokenizer,
        answer_cap=args.answer_cap,
        max_seq=args.max_seq,
    )
    out_path = args.data + ".g3.json"
    _atomic_write_json(out_path, report)
    if report["pass"]:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
