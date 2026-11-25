"""Tests for base_eval (no network, GPU, or transformers download)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BASE_EVAL_PATH = ROOT / "src" / "pstack" / "base_eval.py"


def load_base_eval():
    # other suites (tests/h1render) install a non-package stub "c27" module; drop it so c27.gen imports for real
    for name in [n for n in sys.modules if n == "c27" or n.startswith("c27.")]:
        if not hasattr(sys.modules[name], "__path__") or name != "c27":
            sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location("base_eval", BASE_EVAL_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["base_eval"] = mod
    spec.loader.exec_module(mod)
    return mod


class FakeTokenizer:
    STOP = 999
    CLOSER = [100, 101]

    def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=True, enable_thinking=True):
        return f"USER:{messages[0]['content']}"

    def encode(self, text, add_special_tokens=False):
        if text == "</think>":
            return [self.STOP]
        if text == "\n</think>\n\n":
            return list(self.CLOSER)
        return [1000 + (sum(ord(c) for c in text) % 500)]

    def decode(self, ids):
        return "".join(chr(65 + (i % 26)) for i in ids)


@pytest.fixture
def be():
    return load_base_eval()


def test_gate_refuse_before_cases(be, tmp_path, monkeypatch):
    cases = tmp_path / "cases.jsonl"
    cases.write_text('{"case_id":"secret","surface":"attribute","rendered":"t"}\n')
    opened = []

    real_open = open

    def track_open(path, *args, **kwargs):
        if Path(path) == cases:
            opened.append(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", track_open)

    class FakeGate:
        @staticmethod
        def require_gate(_outdir):
            return False

    monkeypatch.setattr(be, "_import_h1render_gate", lambda: FakeGate)
    rc = be.main(
        [
            "--cases",
            str(cases),
            "--gate-dir",
            str(tmp_path),
            "--out",
            str(tmp_path / "out"),
            "--tokenizer",
            "/fake",
        ]
    )
    assert rc == 2
    assert opened == []


def test_plan_g2_refuse_before_cases(be, tmp_path, monkeypatch):
    cases = tmp_path / "cases.jsonl"
    cases.write_text('{"case_id":"x","surface":"attribute","rendered":"t"}\n')
    opened = []
    real_open = open

    def track_open(path, *args, **kwargs):
        if Path(path) == cases:
            opened.append(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", track_open)

    class FakeGate:
        @staticmethod
        def require_gate(_outdir):
            return True

    monkeypatch.setattr(be, "_import_h1render_gate", lambda: FakeGate)
    monkeypatch.setattr(be, "_load_plan_g2", lambda: lambda **kw: (False, "stub"))
    rc = be.main(
        [
            "--cases",
            str(cases),
            "--gate-dir",
            str(tmp_path),
            "--out",
            str(tmp_path / "out"),
            "--tokenizer",
            "/fake",
        ]
    )
    assert rc == 2
    assert opened == []


def test_synthetic_cases_mutually_exclusive(be, tmp_path):
    rc = be.main(
        [
            "--cases",
            str(tmp_path / "c.jsonl"),
            "--synthetic",
            "2",
            "--out",
            str(tmp_path / "out"),
            "--tokenizer",
            "/fake",
        ]
    )
    assert rc == 2


def test_seed_derivation_deterministic(be):
    a = be.derive_seed("c27-base:cid|1")
    b = be.derive_seed("c27-base:cid|1")
    c = be.derive_seed("c27-base:cid|1|ans|8192")
    assert a == b
    assert a != c
    assert 0 <= a < 2**31


def test_each_rung_independent_trace_from_prompt(be):
    """D003 R-2: one trace request per rung from the original prompt, max_tokens = rung, distinct seeds."""
    tok = FakeTokenizer()
    calls = []

    def post(path, body):
        calls.append(body)
        if body.get("return_token_ids"):
            n = min(body["max_tokens"], 6)
            return {"choices": [{"token_ids": list(range(10, 10 + n)), "finish_reason": "length", "text": ""}], "usage": {}}
        return {"choices": [{"text": "{}", "finish_reason": "stop"}], "usage": {"completion_tokens": 1}}

    rungs = [2, 4, 8]
    rec = be.run_ladder(case_id="c1", draw=0, prompt_ids=[1, 2], tokenizer=tok, post=post, rungs=rungs,
                        answer_cap=100, stop_id=tok.STOP, closer=tok.CLOSER)
    tr = [c for c in calls if c.get("return_token_ids")]
    ans = [c for c in calls if not c.get("return_token_ids")]
    assert [c["max_tokens"] for c in tr] == rungs
    assert all(c["prompt"] == [1, 2] for c in tr)
    assert len({c["seed"] for c in tr}) == 3 and len({c["seed"] for c in ans}) == 3
    assert ans[0]["prompt"] == [1, 2, 10, 11, 100, 101]
    assert ans[2]["prompt"] == [1, 2] + list(range(10, 16)) + [100, 101]
    assert rec["rungs"]["8"]["n_think_tokens"] == 6 and rec["requests"] == 6


def test_natural_finish_flag(be):
    tok = FakeTokenizer()

    def post(path, body):
        if body.get("return_token_ids"):
            return {"choices": [{"token_ids": [10, tok.STOP], "finish_reason": "stop", "text": ""}], "usage": {}}
        return {"choices": [{"text": '{"itemsets":[{"items":["a"],"support":3}]}', "finish_reason": "stop"}], "usage": {}}

    rec = be.run_ladder(case_id="c1", draw=0, prompt_ids=[1], tokenizer=tok, post=post, rungs=[8192, 16384],
                        answer_cap=100, stop_id=tok.STOP, closer=tok.CLOSER)
    for r in ("8192", "16384"):
        assert rec["rungs"][r]["natural_finish"] is True and rec["rungs"][r]["parse_ok"] is True
        assert rec["rungs"][r]["n_think_tokens"] == 1


def test_resume_skips_completed(be, tmp_path, monkeypatch):
    out = tmp_path / "out"
    raw = out / "raw"
    raw.mkdir(parents=True)
    rungs = [8192, 16384]
    case_id = "c27gen-1"
    draw = 0
    path = be.item_path(str(out), case_id, draw)
    existing = {
        "case_id": case_id,
        "draw": draw,
        "rungs": {str(r): {"n_think_tokens": 1, "natural_finish": False, "parse_ok": True, "looped": False, "cap_hit": False, "answer": "{}"} for r in rungs},
    }
    be.atomic_write_json(path, existing)

    def boom(*args, **kwargs):
        raise AssertionError("HTTP should not run for completed item")

    monkeypatch.setattr(be, "load_tokenizer", lambda _p: FakeTokenizer())
    rc = be.run_eval(
        cases=[{"case_id": case_id, "surface": "attribute", "rendered": "tbl"}],
        outdir=str(out),
        port=8129,
        rungs=rungs,
        draws=1,
        answer_cap=10,
        conc=1,
        tokenizer=FakeTokenizer(),
        post=boom,
    )
    assert rc == 0
    summary = json.loads((out / "summary.json").read_text())
    assert summary["n_ok"] == 1


def test_summary_has_no_case_text(be):
    records = [
        {
            "rungs": {
                "8192": {
                    "n_think_tokens": 5,
                    "natural_finish": True,
                    "parse_ok": True,
                    "looped": False,
                    "cap_hit": False,
                    "answer": '{"itemsets":[{"items":["secret"],"support":9}]}',
                }
            },
            "answer_requests": 1,
        }
    ]
    summary = be.build_summary(records, [8192], wall_s=1.0)
    blob = json.dumps(summary)
    assert "secret" not in blob
    assert "itemsets" not in blob


def _ladder(be, tok, post, rungs=(8192,)):
    return be.run_ladder(case_id="c1", draw=0, prompt_ids=[1, 2], tokenizer=tok, post=post, rungs=list(rungs),
                         answer_cap=100, stop_id=tok.STOP, closer=tok.CLOSER)


def test_trailing_stop_token_replaced_by_closer(be):
    tok = FakeTokenizer()
    calls = []

    def post(path, body):
        calls.append(body)
        if body.get("return_token_ids"):
            return {"choices": [{"token_ids": [10, 11, tok.STOP], "finish_reason": "stop", "text": ""}], "usage": {}}
        return {"choices": [{"text": "{}", "finish_reason": "stop"}], "usage": {}}

    rec = _ladder(be, tok, post)
    ans = [c for c in calls if not c.get("return_token_ids")]
    assert ans[0]["prompt"] == [1, 2, 10, 11, 100, 101] and rec["rungs"]["8192"]["n_think_tokens"] == 2


def test_missing_token_ids_fails_loudly(be):
    tok = FakeTokenizer()

    def post(path, body):
        return {"choices": [{"text": "abc", "finish_reason": "stop"}], "usage": {}}

    with pytest.raises(RuntimeError):
        _ladder(be, tok, post)


def test_real_mode_requires_gate_dir(be, tmp_path):
    assert be.main(["--cases", str(tmp_path / "nope.jsonl"), "--out", str(tmp_path / "o")]) == 2


def test_item_errors_not_discarded(be, tmp_path, monkeypatch):
    """D011-58 regression: a failing item must be logged, written to errors.jsonl, counted as missing, rc != 0;
    successes are still written and not overwritten."""
    out = tmp_path / "out"
    tok = FakeTokenizer()
    cases = [{"case_id": "ok1", "surface": "attribute", "rendered": "a"},
             {"case_id": "bad1", "surface": "attribute", "rendered": "b"}]

    def post(path, body):
        if body["seed"] in bad_seeds:
            raise TimeoutError("injected")
        if body.get("return_token_ids"):
            return {"choices": [{"token_ids": [10, tok.STOP], "finish_reason": "stop", "text": ""}], "usage": {}}
        return {"choices": [{"text": "{}", "finish_reason": "stop"}], "usage": {}}

    bad_seeds = {be.derive_seed("c27-base:bad1|0|trace|8192")}
    rc = be.run_eval(cases=cases, outdir=str(out), port=1, rungs=[8192], draws=1, answer_cap=10, conc=2,
                     tokenizer=tok, post=post)
    assert rc == 3
    s = json.loads((out / "summary.json").read_text())
    assert s["n_expected"] == 2 and s["n_ok"] == 1 and s["n_missing"] == 1 and s["run_errors"] == 1
    errs = [json.loads(l) for l in (out / "errors.jsonl").read_text().splitlines()]
    assert len(errs) == 1 and errs[0]["case_id"] == "bad1" and "injected" in errs[0]["error"]
    assert (Path(be.item_path(str(out), "ok1", 0))).is_file()
    assert not Path(be.item_path(str(out), "bad1", 0)).exists()
    # resume: only the failed item re-runs; successful file untouched
    ok_mtime = Path(be.item_path(str(out), "ok1", 0)).stat().st_mtime_ns
    bad_seeds.clear()
    rc2 = be.run_eval(cases=cases, outdir=str(out), port=1, rungs=[8192], draws=1, answer_cap=10, conc=2,
                      tokenizer=tok, post=post)
    assert rc2 == 0
    assert Path(be.item_path(str(out), "ok1", 0)).stat().st_mtime_ns == ok_mtime
    s2 = json.loads((out / "summary.json").read_text())
    assert s2["n_ok"] == 2 and s2["n_missing"] == 0
    assert len((out / "errors.jsonl").read_text().splitlines()) == 1  # history preserved


def test_draw_index_runs_only_that_draw(be, tmp_path):
    """D011-62: adapter k is paired with draw k-1; only that draw's seeds are requested and written."""
    tok = FakeTokenizer(); seeds = []

    def post(path, body):
        seeds.append(body["seed"])
        if body.get("return_token_ids"):
            return {"choices": [{"token_ids": [10, tok.STOP], "finish_reason": "stop", "text": ""}], "usage": {}}
        return {"choices": [{"text": "{}", "finish_reason": "stop"}], "usage": {}}

    out = tmp_path / "o"
    rc = be.run_eval(cases=[{"case_id": "c1", "surface": "attribute", "rendered": "a"}], outdir=str(out), port=1,
                     rungs=[32768], draws=3, answer_cap=10, conc=1, tokenizer=tok, post=post, draw_indices=[1])
    assert rc == 0
    assert sorted(seeds) == sorted([be.derive_seed("c27-base:c1|1|trace|32768"), be.derive_seed("c27-base:c1|1|ans|32768")])
    assert Path(be.item_path(str(out), "c1", 1)).is_file()
    assert not Path(be.item_path(str(out), "c1", 0)).exists() and not Path(be.item_path(str(out), "c1", 2)).exists()
    s = json.loads((out / "summary.json").read_text()); assert s["n_expected"] == 1 and s["n_missing"] == 0


def test_draw_index_out_of_range_refused(be, tmp_path):
    rc = be.main(["--synthetic", "1", "--out", str(tmp_path / "o"), "--tokenizer", "/fake", "--draws", "3", "--draw-index", "3"])
    assert rc == 2


def test_save_think_opt_in(tmp_path):
    BE = load_base_eval()
    BE.SAVE_THINK_DIR = None; BE._save_think("c", 0, 32768, "x"); assert not any(tmp_path.iterdir())
    BE.SAVE_THINK_DIR = str(tmp_path); BE._save_think("c", 0, 32768, "hello")
    f = tmp_path / f"{BE.sha16('c')}_0_32768.txt"; assert f.read_text() == "hello"
    BE.SAVE_THINK_DIR = None
