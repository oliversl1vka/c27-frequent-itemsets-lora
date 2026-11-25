"""Tests for devtest_ledger (synthetic; no real case data)."""
import hashlib
import importlib.util
import json
import multiprocessing
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LEDGER_PATH = ROOT / "src" / "ledger" / "devtest_ledger.py"


def _load_ledger():
    spec = importlib.util.spec_from_file_location("devtest_ledger", LEDGER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "ledger" / "devtest_usage.jsonl"
    monkeypatch.setenv("C27_DEVTEST_LEDGER", str(path))
    return _load_ledger(), path


def test_record_verify_chain(ledger):
    mod, path = ledger
    e0 = mod.record("DEV", "h1render_prep", "D011-8", 30, "a" * 64, "b" * 64)
    assert e0["seq"] == 0
    assert e0["prev_sha256"] == "0" * 64
    e1 = mod.record("DEV2", "other", "X", 1, "c" * 64, "d" * 64)
    assert e1["seq"] == 1
    assert e1["prev_sha256"] == hashlib.sha256(
        (json.dumps(e0, sort_keys=True, separators=(",", ":")) + "\n").encode()
    ).hexdigest()
    ok, n, problem = mod.verify(path)
    assert ok and n == 2 and problem is None


def test_tamper_middle_line_verify_fails(ledger):
    mod, path = ledger
    mod.record("DEV", "p1", "D1", 1, "1" * 64, "2" * 64)
    mod.record("DEV", "p2", "D2", 2, "3" * 64, "4" * 64)
    mod.record("DEV", "p3", "D3", 3, "5" * 64, "6" * 64)
    lines = path.read_text().splitlines()
    mid = json.loads(lines[1])
    mid["n_cases"] = 999
    lines[1] = json.dumps(mid, sort_keys=True, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n")
    ok, _, problem = mod.verify(path)
    assert not ok
    assert problem


def test_test_duplicate_question_id_refused(ledger):
    mod, path = ledger
    mod.record("TEST", "q", "D", 1, "a" * 64, "b" * 64, question_id="Q1")
    with pytest.raises(mod.LedgerRefusal):
        mod.record("TEST", "q", "D", 1, "a" * 64, "b" * 64, question_id="Q1")
    mod.record("TEST", "q", "D", 1, "c" * 64, "d" * 64, question_id="Q2")
    ok, n, _ = mod.verify(path)
    assert ok and n == 2


def test_invalid_split_raises(ledger):
    mod, _path = ledger
    with pytest.raises(ValueError):
        mod.record("TRAIN", "p", "D", 1, "a" * 64, "b" * 64)


def test_count_and_uses(ledger):
    mod, path = ledger
    mod.record("DEV", "h1render_prep", "D", 1, "a" * 64, "b" * 64)
    mod.record("DEV", "other", "D", 1, "c" * 64, "d" * 64)
    mod.record("DEV2", "other", "D", 1, "e" * 64, "f" * 64)
    assert mod.count("DEV", path) == 2
    assert mod.uses("DEV", purpose="h1render_prep", path=path) == 1


def _append_worker(path, split, purpose, qid):
    mod = _load_ledger()
    os.environ["C27_DEVTEST_LEDGER"] = path
    kwargs = {}
    if qid:
        kwargs["question_id"] = qid
    mod.record(split, purpose, "D", 1, hashlib.sha256(str(qid).encode()).hexdigest(), "c" * 64, **kwargs)


def test_concurrent_appends_valid_chain(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    path = str(tmp_path / "ledger" / "devtest_usage.jsonl")
    monkeypatch.setenv("C27_DEVTEST_LEDGER", path)
    mod = _load_ledger()
    mod.record("DEV", "seed", "D", 0, "0" * 64, "0" * 64)
    procs = [
        multiprocessing.Process(target=_append_worker, args=(path, "DEV", "w1", None)),
        multiprocessing.Process(target=_append_worker, args=(path, "DEV", "w2", None)),
    ]
    for p in procs:
        p.start()
    for p in procs:
        p.join()
        assert p.exitcode == 0
    ok, n, problem = mod.verify(path)
    assert ok, problem
    assert n == 3
