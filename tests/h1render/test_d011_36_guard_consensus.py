"""D011-36: h1render_prep g2_guard real mode uses check_consensus with det5 code dir."""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

from test_d011_36_inactive_identity import G2, ROOT
from test_units_rebuild_det import _install_hub_stubs

sys.path.insert(0, str(ROOT / "tests" / "pcad_h1"))
import test_guards as tg  # noqa: E402

INPUT_NAMES = ("split_families.json", "train_pilot_assigned.json", "units.jsonl")
_REFUSE_PROV = "REFUSE: G2 not PASS (PROVISIONAL)"


def _import_g2_consensus(home: Path):
    ops_g2 = home / "c27_ops" / "g2"
    if str(ops_g2) not in sys.path:
        sys.path.insert(0, str(ops_g2))
    for name in list(sys.modules):
        if name == "g2_consensus":
            del sys.modules[name]
    return importlib.import_module("g2_consensus")


def _stub_g2_det5_module(det5_file: Path):
    mod = types.ModuleType("g2_det5")
    mod.__file__ = str(det5_file.resolve())
    mod.rowkeys = lambda rows: (set(), {})
    mod.txkeys = lambda cap, full: set()
    mod.cnorm5 = lambda v, eu=False: str(v)
    return mod


def _load_h1render_prep_guard(monkeypatch, home: Path, det5_file: Path):
    monkeypatch.setenv("HOME", str(home))
    tg._ensure_g2_ops(home)
    for name in list(sys.modules):
        if name in ("h1render_prep", "g2_consensus", "g2_prep_det", "build_bundle", "g2_det5"):
            sys.modules.pop(name, None)
    sampler_path = str(ROOT / "src" / "sampler")
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    if sampler_path not in sys.path:
        sys.path.insert(0, sampler_path)
    _install_hub_stubs()
    monkeypatch.setitem(sys.modules, "sampler", tg._stub_sampler())
    monkeypatch.setitem(sys.modules, "g2_det5", _stub_g2_det5_module(det5_file))
    bb = types.ModuleType("build_bundle")
    bb.open_paths = lambda: {}
    bb.nfc = lambda x: x
    monkeypatch.setitem(sys.modules, "build_bundle", bb)
    ijson = types.ModuleType("ijson")
    ijson.items = lambda fh, path: iter([])
    monkeypatch.setitem(sys.modules, "ijson", ijson)
    path = ROOT / "src" / "h1render" / "h1render_prep.py"
    spec = importlib.util.spec_from_file_location("h1render_prep_guard_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_provisional_marker(g2dir: Path, nonce: str, record: dict) -> bytes:
    body = nonce + "\n" + json.dumps(record, sort_keys=True) + "\n"
    g2dir.joinpath("G2V5_DET_VERIFY_OK_PROVISIONAL").write_text(body)
    return body.encode()


def _xcanary_record(C, nonce: str, hold_keys_sha: str, *, clean_flagged=None, n_missed_leaks: int = 0) -> dict:
    clean = (
        list(clean_flagged)
        if clean_flagged is not None
        else list(C.XCANARY_PIN["expected_clean_flagged"])
    )
    return {
        "kind": "G2_XCANARY_RESULT",
        "nonce": nonce,
        "hold_keys_sha256": hold_keys_sha,
        "items_sha256": C.XCANARY_PIN["items_sha256"],
        "confusion": {"ok|ok": 1},
        "n_items": 68,
        "n_disagree": 5,
        "clean_flagged_items": clean,
        "n_missed_leaks": n_missed_leaks,
        "pin": {
            "sha256": C.XCANARY_PIN["sha256"],
            "items_sha256": C.XCANARY_PIN["items_sha256"],
            "expected": list(C.XCANARY_PIN["expected_clean_flagged"]),
        },
        "pin_items_sha_match": True,
        "n_unexpected_overflags": 0,
        "n_missing_expected_overflags": 0,
        "n_disagree_unpinned": 0,
    }


def build_g2_rundir(
    base: Path,
    home: Path,
    det5_file: Path,
    C,
    *,
    write_pass: bool = True,
    xcanary_extra: dict | None = None,
    clean_flagged=None,
    n_missed_leaks: int = 0,
):
    """Synthetic G2 v5 rundir satisfying check_provisional + pinned xcanary."""
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    inputs_dir = base.parent / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    input_paths = {}
    input_sha = {}
    for name in INPUT_NAMES:
        p = inputs_dir / name
        p.write_text(json.dumps({"fixture": name}) + "\n")
        input_paths[name] = str(p)
        input_sha[name] = hashlib.sha256(p.read_bytes()).hexdigest()

    run_script = home / "c27_ops" / "run_g2v5.sh"
    run_script.parent.mkdir(parents=True, exist_ok=True)
    run_script.write_text("#!/bin/bash\n# fixture\n")

    nonce = "n1"
    filt = {
        "nonce": nonce,
        "key_version": "g2v5",
        "drop_products": [],
        "drop_open_families": [],
    }
    fp = base / "trainside_filter.json"
    fp.write_text(json.dumps(filt))
    fsha = hashlib.sha256(fp.read_bytes()).hexdigest()
    det = {
        "nonce": nonce,
        "filter_sha256": fsha,
        "counts": {"G2_DET_STOPS_ZERO": 1},
    }
    ver = {
        "nonce": nonce,
        "filter_sha256": fsha,
        "counts": {"G2_VERIFY_ZERO": 1},
    }
    (base / "g2_det_result.json").write_text(json.dumps(det))
    (base / "g2_verify_result.json").write_text(json.dumps(ver))

    key_sha = {}
    for kn in C._KEY_SHA_KEYS:
        kp = base / kn
        kp.write_bytes(kn.encode() + b"\n")
        key_sha[kn] = hashlib.sha256(kp.read_bytes()).hexdigest()

    det5_sha = hashlib.sha256(det5_file.read_bytes()).hexdigest()
    record = {
        "kind": C.PROV,
        "nonce": nonce,
        "rundir": base.name,
        "filter_sha256": fsha,
        "code_sha256": {"g2_det5.py": det5_sha},
        "input_sha256": input_sha,
        "input_paths": input_paths,
        "run_script_path": str(run_script),
        "python_version": sys.version.split()[0],
        "key_sha256": key_sha,
        "det_counts_sha256": hashlib.sha256(
            json.dumps(det["counts"], sort_keys=True).encode()
        ).hexdigest(),
        "verify_counts_sha256": hashlib.sha256(
            json.dumps(ver["counts"], sort_keys=True).encode()
        ).hexdigest(),
    }
    _write_provisional_marker(base, nonce, record)

    xc = _xcanary_record(
        C,
        nonce,
        key_sha["hold_keys.bin"],
        clean_flagged=clean_flagged,
        n_missed_leaks=n_missed_leaks,
    )
    if xcanary_extra:
        xc.update(xcanary_extra)
    (base / C._XCANARY).write_text(json.dumps(xc, sort_keys=True))

    if write_pass:
        C.write_consensus(str(base))

    return det, ver, filt, fsha


@pytest.fixture
def guard_fixture(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    tg._ensure_g2_ops(home)
    code_dir = home / "code"
    code_dir.mkdir()
    det5_file = code_dir / "g2_det5.py"
    det5_file.write_text("# stub g2_det5 for D011-36 guard consensus\n")
    C = _import_g2_consensus(home)
    g2 = tmp_path / "g2run"
    det, ver, filt, fsha = build_g2_rundir(g2, home, det5_file, C)
    mod = _load_h1render_prep_guard(monkeypatch, home, det5_file)
    return {
        "home": home,
        "g2": g2,
        "det5_file": det5_file,
        "C": C,
        "mod": mod,
        "det": det,
        "ver": ver,
        "filt": filt,
        "fsha": fsha,
    }


def test_g2_guard_real_mode_passes_with_consensus(guard_fixture):
    mod = guard_fixture["mod"]
    g2 = str(guard_fixture["g2"])
    want = (
        guard_fixture["det"],
        guard_fixture["ver"],
        guard_fixture["filt"],
        guard_fixture["fsha"],
    )
    got = mod.g2_guard(g2, provisional_dryrun=False)
    assert got == want


def test_g2_guard_real_mode_refuses_without_consensus_pass(guard_fixture, capsys):
    mod = guard_fixture["mod"]
    g2dir = guard_fixture["g2"]
    (g2dir / "G2_CONSENSUS_PASS").unlink()
    with pytest.raises(SystemExit) as exc:
        mod.g2_guard(str(g2dir), provisional_dryrun=False)
    assert exc.value.code == 2
    assert _REFUSE_PROV in capsys.readouterr().out


def test_g2_guard_real_mode_refuses_xcanary_missed_leak(guard_fixture, capsys):
    mod = guard_fixture["mod"]
    C = guard_fixture["C"]
    g2dir = guard_fixture["g2"].parent / "g2_missed"
    build_g2_rundir(
        g2dir,
        guard_fixture["home"],
        guard_fixture["det5_file"],
        C,
        n_missed_leaks=1,
    )
    with pytest.raises(SystemExit) as exc:
        mod.g2_guard(str(g2dir), provisional_dryrun=False)
    assert exc.value.code == 2
    assert _REFUSE_PROV in capsys.readouterr().out


def test_g2_guard_real_mode_refuses_extra_clean_flagged_item(guard_fixture, capsys):
    mod = guard_fixture["mod"]
    C = guard_fixture["C"]
    g2dir = guard_fixture["g2"].parent / "g2_extra_clean"
    build_g2_rundir(
        g2dir,
        guard_fixture["home"],
        guard_fixture["det5_file"],
        C,
        clean_flagged=[52, 53, 55, 56, 57, 58],
    )
    with pytest.raises(SystemExit) as exc:
        mod.g2_guard(str(g2dir), provisional_dryrun=False)
    assert exc.value.code == 2
    assert _REFUSE_PROV in capsys.readouterr().out
