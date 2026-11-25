"""Tests for g3_check on synthetic train_render rows."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
G3_PATH = ROOT / "src" / "h1render" / "g3_check.py"


def _load_g3():
    spec = importlib.util.spec_from_file_location("g3_check", G3_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_tr():
    spec = importlib.util.spec_from_file_location("train_render", ROOT / "src" / "h1render" / "train_render.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "src"))
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def g3():
    return _load_g3()


def _synthetic_row(tr_mod):
    sys.path.insert(0, str(ROOT / "src"))
    from c27.gen import make_case

    case = make_case(91, surface="attribute")
    msgs = tr_mod.build_messages(case)
    return {
        "messages": msgs,
        "source": "open",
        "surface": case["surface"],
        "gold_bin": case["gold_bin"],
        "gold_size": case["gold_size"],
        "n_rows": case["n_rows"],
        "case_sha256": case["sha256"],
        "family_hash": hashlib.sha256(b"f").hexdigest()[:16],
    }


def test_g3_synthetic_passes_without_tokenizer(g3, tmp_path):
    tr = _load_tr()
    row = _synthetic_row(tr)
    data = tmp_path / "train_render.jsonl"
    data.write_text(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    report, _ = g3.check_file(str(data))
    assert report["fails"] == {}
    assert report["not_run"]
    assert report["pass"] is False


def test_g3_tampered_gold_fails(g3, tmp_path):
    tr = _load_tr()
    row = _synthetic_row(tr)
    row["messages"][1]["content"] = row["messages"][1]["content"].replace('"support":', '"support":999, "x":')
    data = tmp_path / "train_render.jsonl"
    data.write_text(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    report, _ = g3.check_file(str(data))
    assert report["fails"]


def test_g3_n_rows_mismatch_fails(g3, tmp_path):
    tr = _load_tr()
    row = _synthetic_row(tr)
    row["n_rows"] = 999
    data = tmp_path / "train_render.jsonl"
    data.write_text(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    report, _ = g3.check_file(str(data))
    assert report["fails"].get("n_rows_mismatch")


def test_g3_cli_writes_report(g3, tmp_path):
    tr = _load_tr()
    row = _synthetic_row(tr)
    data = tmp_path / "train_render.jsonl"
    data.write_text(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    rc = g3.main([str(data)])
    assert rc == 1
    out = Path(str(data) + ".g3.json")
    assert out.exists()
    rep = json.loads(out.read_text())
    assert rep["kind"] == "C27_G3_REPORT"
