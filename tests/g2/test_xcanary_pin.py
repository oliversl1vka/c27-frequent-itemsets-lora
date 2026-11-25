"""D011-36 x-canary over-flag pin manifest, eval --pin, and consensus _xcanary_ok."""
import hashlib
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "g2"))
import g2_consensus as C

_stub = types.ModuleType("g2_canary")
_stub.keys = lambda it: set()
sys.modules["g2_canary"] = _stub
import g2_xcanary_eval as E

from test_g226_gate import _build_run

PIN_MANIFEST = ROOT / "manifests" / "g2_xcanary_overflag_pin.json"


def test_pin_manifest_matches_constant():
    raw = PIN_MANIFEST.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == C.XCANARY_PIN["sha256"]
    doc = json.loads(raw.decode())
    assert doc["items_sha256"] == C.XCANARY_PIN["items_sha256"]
    assert sorted(doc["expected_clean_flagged"]) == C.XCANARY_PIN["expected_clean_flagged"]


def _synthetic_canary(path, n=3):
    items = [{"idx": i, "kind": "open_row", "cells": []} for i in range(n)]
    doc = {
        "hold_add": [],
        "train_add": items,
        "expected": [
            {"label": "leak", "reason": "miss_or_hit"},
            {"label": "clean", "reason": "overflag"},
            {"label": "clean", "reason": "ok"},
        ],
    }
    path.write_text(json.dumps(doc) + "\n")
    return doc


def _fake_keys_factory(flag_indices):
    overlap = {b"\x00" * 16}

    def fake_keys(it):
        i = it["idx"]
        if i in flag_indices:
            return overlap
        return set()

    return fake_keys, overlap


def test_eval_pin_match(tmp_path, monkeypatch):
    canary = tmp_path / "canary.json"
    _synthetic_canary(canary)
    items_sha = hashlib.sha256(canary.read_bytes()).hexdigest()
    pin_path = tmp_path / "pin.json"
    pin_path.write_text(
        json.dumps(
            {
                "kind": "G2_XCANARY_OVERFLAG_PIN",
                "items_sha256": items_sha,
                "expected_clean_flagged": [1],
            },
            sort_keys=True,
        )
        + "\n"
    )
    fake_keys, overlap = _fake_keys_factory({0, 1})
    monkeypatch.setattr(E.K, "keys", fake_keys, raising=False)
    hold = tmp_path / "hold_keys.bin"
    hold.write_bytes(b"\x00" * 16)
    out = tmp_path / "out.json"
    argv = [
        "g2_xcanary_eval.py",
        "--out",
        str(out),
        "--pin",
        str(pin_path),
        str(canary),
        str(hold),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    E.main()
    payload = json.loads(out.read_text())
    assert payload["n_disagree"] == 1
    assert payload["n_missed_leaks"] == 0
    assert payload["missed_leak_items"] == []
    assert payload["clean_flagged_items"] == [1]
    assert payload["pin_items_sha_match"] is True
    assert payload["n_unexpected_overflags"] == 0
    assert payload["n_missing_expected_overflags"] == 0
    assert payload["n_disagree_unpinned"] == 0
    assert payload["pin"]["sha256"] == hashlib.sha256(pin_path.read_bytes()).hexdigest()
    assert payload["pin"]["expected_clean_flagged"] == [1]


def test_eval_pin_sha_mismatch(tmp_path, monkeypatch):
    canary = tmp_path / "canary.json"
    _synthetic_canary(canary)
    pin_path = tmp_path / "pin.json"
    pin_path.write_text(
        json.dumps(
            {
                "items_sha256": "f" * 64,
                "expected_clean_flagged": [1],
            }
        )
        + "\n"
    )
    fake_keys, _ = _fake_keys_factory({1})
    monkeypatch.setattr(E.K, "keys", fake_keys, raising=False)
    hold = tmp_path / "hold_keys.bin"
    hold.write_bytes(b"\x00" * 16)
    out = tmp_path / "out.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "g2_xcanary_eval.py",
            "--out",
            str(out),
            "--pin",
            str(pin_path),
            str(canary),
            str(hold),
        ],
    )
    E.main()
    payload = json.loads(out.read_text())
    assert payload["pin_items_sha_match"] is False
    assert payload["n_unexpected_overflags"] == 1
    assert payload["n_missing_expected_overflags"] == 1
    assert payload["n_disagree_unpinned"] == 3


def test_eval_missed_leak(tmp_path, monkeypatch):
    canary = tmp_path / "canary.json"
    _synthetic_canary(canary)
    fake_keys, _ = _fake_keys_factory({1})
    monkeypatch.setattr(E.K, "keys", fake_keys, raising=False)
    hold = tmp_path / "hold_keys.bin"
    hold.write_bytes(b"\x00" * 16)
    out = tmp_path / "out.json"
    monkeypatch.setattr(
        sys,
        "argv",
        ["g2_xcanary_eval.py", "--out", str(out), str(canary), str(hold)],
    )
    E.main()
    payload = json.loads(out.read_text())
    assert payload["n_missed_leaks"] == 1
    assert payload["missed_leak_items"] == [0]
    assert payload["pin"] is None
    assert payload["n_disagree_unpinned"] == payload["n_missed_leaks"] + payload["n_unexpected_overflags"]


def _pinned_xcanary_extra():
    return {
        "items_sha256": C.XCANARY_PIN["items_sha256"],
        "n_disagree": len(C.XCANARY_PIN["expected_clean_flagged"]),
        "n_missed_leaks": 0,
        "missed_leak_items": [],
        "confusion": {"clean|flagged": 5, "leak|not_flagged": 0},
        "pin": {
            "sha256": C.XCANARY_PIN["sha256"],
            "items_sha256": C.XCANARY_PIN["items_sha256"],
            "expected_clean_flagged": C.XCANARY_PIN["expected_clean_flagged"],
        },
        "pin_items_sha_match": True,
        "clean_flagged_items": list(C.XCANARY_PIN["expected_clean_flagged"]),
        "n_unexpected_overflags": 0,
        "n_missing_expected_overflags": 0,
        "n_disagree_unpinned": 0,
    }


def test_consensus_pinned_pass(tmp_path):
    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(
        tmp_path / "pin_ok", xcanary_extra=_pinned_xcanary_extra()
    )
    C.write_consensus(str(g2))
    assert C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)


@pytest.mark.parametrize(
    "patch",
    [
        {"n_missed_leaks": 1},
        {"confusion": {"leak|not_flagged": 1}},
        {"clean_flagged_items": [52, 55, 56, 57, 58, 53]},
        {"clean_flagged_items": [52, 55, 56, 57]},
        {"items_sha256": "a" * 64},
        {"pin": {"sha256": "b" * 64, "items_sha256": C.XCANARY_PIN["items_sha256"]}},
        {"pin_items_sha_match": False},
        {"n_disagree": 6},
    ],
)
def test_consensus_pinned_rejects(tmp_path, patch):
    extra = _pinned_xcanary_extra()
    extra.update(patch)
    if "pin" in patch and len(patch) == 1:
        extra["pin"] = patch["pin"]
    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(
        tmp_path / f"rej_{list(patch.keys())[0]}", xcanary_extra=extra
    )
    C.write_consensus(str(g2))
    assert not C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)


def test_consensus_rejects_missing_n_missed_leaks(tmp_path):
    extra = _pinned_xcanary_extra()
    del extra["n_missed_leaks"]
    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(
        tmp_path / "no_n_missed", xcanary_extra=extra
    )
    C.write_consensus(str(g2))
    assert not C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)
