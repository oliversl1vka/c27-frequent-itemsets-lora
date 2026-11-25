"""Tests for plan_g2_gate (synthetic fixtures only)."""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GATE_PATH = ROOT / "src" / "h1render" / "plan_g2_gate.py"
LAUNCH_SH = ROOT / "hub" / "launch_train_real.sh"
PCAD_V4 = ROOT / "hub" / "run_pcad_v4.sh"
PCAD_V5 = ROOT / "hub" / "run_pcad_v5.sh"
TRAIN_REAL = ROOT / "hub" / "train_real.py"
BASE_EVAL = ROOT / "src" / "pstack" / "base_eval.py"

C27_SHA = "a" * 40
CASE_RS = "b" * 64
CASE_RS2 = "c" * 64
UNITS_PIN = "c" * 64
BUNDLE_FORMAT = 2
CANON_VERSION = "c27-g2g3-canon-3"
CANARY_PINS = {
    "plant_run_id": "40182582903",
    "detector_ref": (
        "303edf9d53b1e15ca5778e7f69d3ef6da922a886 blind_score "
        "dcbf581f03b42bc34be3dc9b88f1d73071630d973e8b0bc30b504debc3173292 "
        "det ff788d5f8c586b7179d4784e7296be6bc8e8d2674cbe89ce3d820322b274582a"
    ),
}
C26_NOT_RUN = ["c26_row_matches", "c26_minhash_near_matches"]
REQUIRED_CHECKS = [
    "shared_family_keys",
    "shared_case_hashes",
    "shared_value_case_hashes",
    "shared_render_sha256",
    "shared_row_keys",
    "shared_universe_tx_keys",
    "shared_det5_tx_keys",
    "near_dup_cases",
    "c26_canon_matches_test",
    "c26_canon_matches_train",
    "shared_dsld_labels",
    "shared_fdc_labels",
    "shared_gtin_keys",
    "purged_dsld_labels_train",
    "purged_dsld_labels_test",
    "c26_value_matches_test",
]

GOOD_HOLD_CHECK = {"d": 0, "f": 0, "g": 0, "dtx": 0, "utx": 0, "utx_case": 0}
GOOD_COUNTS = {"raw_products_missing": 0, "canon_ab_disagree": 0, "c26_tables_n": 3}


def _repo_code_sha256() -> dict[str, str]:
    sys.path.insert(0, str(ROOT / "src" / "g2"))
    import g2g3_canon as canon  # noqa: E402

    out = {}
    for rel in canon.CODE_FILES:
        path = ROOT / rel
        if path.is_file():
            out[rel] = _sha256_file(path)
    return out


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _load_gate():
    spec = importlib.util.spec_from_file_location("plan_g2_gate", GATE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_g2_rundir(rundir: Path, *, marker_body: bytes | None = None, xcanary_body: bytes | None = None):
    rundir.mkdir(parents=True, exist_ok=True)
    marker_body = marker_body or b"n1\n{}\n"
    xcanary_body = xcanary_body or b'{"ok":true}\n'
    (rundir / "G2V5_DET_VERIFY_OK_PROVISIONAL").write_bytes(marker_body)
    (rundir / "XCANARY_RESULT.json").write_bytes(xcanary_body)
    (rundir / "G2_CONSENSUS_PASS").write_text("pass\n")
    (rundir / "g2_det_result.json").write_text('{"nonce":"n"}\n')
    (rundir / "g2_verify_result.json").write_text('{"nonce":"n"}\n')
    (rundir / "trainside_filter.json").write_text("{}\n")


def _write_consensus_code(code_dir: Path):
    code_dir.mkdir(parents=True, exist_ok=True)
    (code_dir / "g2_consensus.py").write_text(
        "def check_consensus(*a, **k):\n    return True\n"
    )


def _write_rehash(plan_dir: Path) -> None:
    bundle_path = plan_dir / "train_hashes.jsonl.gz"
    rehash = {
        "kind": "C27_G2G3_REHASH",
        "pass": True,
        "bundle_plain_sha256": _sha256_file(bundle_path),
    }
    (plan_dir / "rehash.json").write_text(json.dumps(rehash, sort_keys=True) + "\n")


def _write_report(
    plan_dir: Path,
    *,
    pass_ok=True,
    mode="pretrain",
    checks=None,
    train_hash_sha=None,
    bundle_marker=None,
    producer_sha=C27_SHA,
    units_sha=None,
    code_sha=None,
    canon_version=CANON_VERSION,
    bundle_format=BUNDLE_FORMAT,
    self_canary=None,
    not_run=None,
):
    plan_dir.mkdir(parents=True, exist_ok=True)
    if checks is None:
        checks = {name: {"count": 0, "must_be_zero": True} for name in REQUIRED_CHECKS}
    if self_canary is None:
        self_canary = {"planted": 7, "detected": 7,
                       "kinds": ["c26", "c26v", "exact", "gtin", "near_dup", "renamed", "utx"]}
    if not_run is None:
        not_run = list(C26_NOT_RUN)
    if code_sha is None:
        code_sha = _repo_code_sha256()
    bundle_path = plan_dir / "train_hashes.jsonl.gz"
    g2run = plan_dir.parent / "g2run"
    filt_sha = _sha256_file(g2run / "trainside_filter.json") if (g2run / "trainside_filter.json").is_file() else _sha256_file(plan_dir.parent / "g2run" / "trainside_filter.json")
    marker_sha = bundle_marker or _sha256_file(g2run / "G2V5_DET_VERIFY_OK_PROVISIONAL")
    if train_hash_sha is None:
        hdr = {
            "kind": "C27_TRAIN_HASHES",
            "canon_version": canon_version,
            "c27_sha": C27_SHA,
            "code_sha256": code_sha,
            "marker_sha256": marker_sha,
            "units_sha256": units_sha or UNITS_PIN,
            "filter_sha256": filt_sha,
        }
        lines = [
            json.dumps(hdr, sort_keys=True),
            json.dumps({"t": "case", "rs": CASE_RS}),
            json.dumps({"t": "footer", "n_lines": 2, "n_case": 1, "hold_check": dict(GOOD_HOLD_CHECK),
                        "counts": dict(GOOD_COUNTS)}),
        ]
        body = "\n".join(lines) + "\n"
        with gzip.open(bundle_path, "wt", encoding="utf-8") as gz:
            gz.write(body)
        train_hash_sha = _sha256_file(bundle_path)
        _write_rehash(plan_dir)
    report = {
        "kind": "C27_G2G3_REPORT",
        "mode": mode,
        "pass": pass_ok,
        "bundle_format": bundle_format,
        "canon_version": canon_version,
        "self_canary": self_canary,
        "not_run": not_run,
        "c27_sha": C27_SHA,
        "producer_c27_sha": producer_sha,
        "checks": checks,
        "pins_sha256": "f" * 64,
        "inputs_sha256": {"train_hashes": train_hash_sha},
    }
    (plan_dir / "g2g3_report.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    return train_hash_sha


def _write_receipt(plan_dir: Path, rundir: Path, report_path: Path, pins: dict, pins_path: Path):
    marker_sha = pins["hub_marker_sha256"]
    xcanary_sha = pins["xcanary_sha256"]
    rep_sha = _sha256_file(report_path)
    rehash_path = plan_dir / "rehash.json"
    receipt = {
        "kind": "C27_G2_RECEIPT",
        "scope": "G2",
        "c27_sha": C27_SHA,
        "g2g3_report_sha256": rep_sha,
        "hub_marker_sha256": marker_sha,
        "xcanary_sha256": xcanary_sha,
        "plan_pins_sha256": _sha256_bytes(pins_path.read_bytes()),
        "pins_sha256": "f" * 64,
        "canary_verify_run_id": "999001",
        "canary": {
            "verify_run_id": "999001",
            "plant_run_id": pins["canary"]["plant_run_id"],
            "detector_ref": pins["canary"]["detector_ref"],
            "verdict_sha256": "a" * 64,
        },
        "rehash_sha256": _sha256_file(rehash_path),
    }
    (plan_dir / "receipt.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
    (plan_dir / "receipt.sig").write_bytes(b"sig-bytes\n")
    pub = plan_dir / "cosign.pub"
    pub.write_bytes(b"pub-key\n")


def _write_cosign_bin(tmp_path: Path) -> Path:
    cosign = tmp_path / "cosign"
    cosign.write_bytes(b"#!/bin/sh\nexit 0\n")
    cosign.chmod(0o755)
    return cosign


def _write_pins(tmp_path: Path, rundir: Path, code_dir: Path, cosign_bin: Path, pub_path: Path) -> Path:
    pins = {
        "kind": "C27_PLAN_G2_PINS",
        "g2_consensus_sha256": _sha256_file(code_dir / "g2_consensus.py"),
        "hub_marker_sha256": _sha256_file(rundir / "G2V5_DET_VERIFY_OK_PROVISIONAL"),
        "xcanary_sha256": _sha256_file(rundir / "XCANARY_RESULT.json"),
        "cosign_pub_sha256": _sha256_file(pub_path),
        "cosign_bin_sha256": _sha256_file(cosign_bin),
        "cosign_path": str(cosign_bin),
        "units_sha256": UNITS_PIN,
        "required_zero_checks": REQUIRED_CHECKS,
        "canary": dict(CANARY_PINS),
        "bundle_format": BUNDLE_FORMAT,
        "canon_version": CANON_VERSION,
        "c26_waiver": "D011-39",
    }
    pins_path = tmp_path / "pins.json"
    pins_path.write_text(json.dumps(pins, sort_keys=True) + "\n")
    return pins_path


@pytest.fixture
def gate():
    return _load_gate()


@pytest.fixture
def pass_env(tmp_path, gate, monkeypatch):
    rundir = tmp_path / "g2run"
    _write_g2_rundir(rundir)
    code_dir = tmp_path / "g2code"
    _write_consensus_code(code_dir)
    plan_dir = tmp_path / "plan"
    train_hash_sha = _write_report(plan_dir)
    pub = plan_dir / "cosign.pub"
    pub.write_bytes(b"pub-key\n")
    cosign_bin = _write_cosign_bin(tmp_path)
    pins_path = _write_pins(tmp_path, rundir, code_dir, cosign_bin, pub)
    _write_receipt(plan_dir, rundir, plan_dir / "g2g3_report.json", json.loads(pins_path.read_text()), pins_path)
    monkeypatch.setattr(gate, "consensus_check", lambda _r, _c: True)
    monkeypatch.setattr(gate, "cosign_verify", lambda *a: True)
    data = tmp_path / "train.jsonl"
    data.write_text(json.dumps({"case_sha256": CASE_RS}) + "\n")
    g3 = {
        "kind": "C27_G3_REPORT",
        "data_sha256": _sha256_file(data),
        "n_cases": 1,
        "fails": {},
        "not_run": [],
        "pass": True,
    }
    Path(str(data) + ".g3.json").write_text(json.dumps(g3, sort_keys=True) + "\n")
    _cs = _repo_code_sha256()
    Path(str(data) + ".manifest.json").write_text(json.dumps({
        "train_render_code_sha256": _cs["src/h1render/train_render.py"],
        "sampler_code_sha256": _cs["src/sampler/sampler.py"],
        "train_hashes_sha256": _sha256_file(plan_dir / "train_hashes.jsonl.gz"),
    }) + "\n")
    return {
        "rundir": rundir,
        "plan_dir": plan_dir,
        "code_dir": code_dir,
        "pins_path": pins_path,
        "data": data,
    }


def test_pass(pass_env, gate):
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
        data_path=str(pass_env["data"]),
    )
    assert ok and msg == "PLAN_G2 PASS"


@pytest.mark.parametrize(
    "field,value",
    [
        ("g2_consensus_sha256", "REPLACE_WITH_X"),
        ("hub_marker_sha256", "short"),
        ("cosign_pub_sha256", "REPLACE_WITH_ESCROW_COSIGN_PUB_SHA256"),
    ],
)
def test_pin_placeholder_refuse(pass_env, gate, field, value):
    pins = json.loads(pass_env["pins_path"].read_text())
    pins[field] = value
    bad_pins = pass_env["pins_path"].with_name("bad_pins.json")
    bad_pins.write_text(json.dumps(pins) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(bad_pins),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok
    assert "pins not set" in msg or "mismatch" in msg


def test_consensus_hook_false(pass_env, gate, monkeypatch):
    monkeypatch.setattr(gate, "consensus_check", lambda _r, _c: False)
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "consensus" in msg


def test_missing_consensus_pass(pass_env, gate):
    (pass_env["rundir"] / "G2_CONSENSUS_PASS").unlink()
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok


def test_marker_sha_mismatch(pass_env, gate):
    (pass_env["rundir"] / "G2V5_DET_VERIFY_OK_PROVISIONAL").write_bytes(b"tamper\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "marker" in msg


def test_xcanary_sha_mismatch(pass_env, gate):
    (pass_env["rundir"] / "XCANARY_RESULT.json").write_bytes(b"{}\n")
    ok, _ = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok


def test_consensus_code_sha_mismatch(pass_env, gate):
    (pass_env["code_dir"] / "g2_consensus.py").write_text("# changed\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "g2_consensus" in msg


def test_report_missing(pass_env, gate):
    (pass_env["plan_dir"] / "g2g3_report.json").unlink()
    ok, _ = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok


def test_report_check_bool_count(pass_env, gate):
    report = json.loads((pass_env["plan_dir"] / "g2g3_report.json").read_text())
    report["checks"]["near_dup_cases"] = {"count": True, "must_be_zero": True}
    (pass_env["plan_dir"] / "g2g3_report.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "count" in msg


def test_report_missing_required_check(pass_env, gate):
    report = json.loads((pass_env["plan_dir"] / "g2g3_report.json").read_text())
    report["checks"].pop("near_dup_cases")
    (pass_env["plan_dir"] / "g2g3_report.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "missing check" in msg


def test_report_not_pass(pass_env, gate):
    report = json.loads((pass_env["plan_dir"] / "g2g3_report.json").read_text())
    report["pass"] = False
    (pass_env["plan_dir"] / "g2g3_report.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "not pass" in msg


def test_receipt_kind_bad(pass_env, gate):
    rep = json.loads((pass_env["plan_dir"] / "receipt.json").read_text())
    rep["kind"] = "WRONG"
    (pass_env["plan_dir"] / "receipt.json").write_text(json.dumps(rep, sort_keys=True) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "receipt" in msg


def test_cosign_verify_false(pass_env, gate, monkeypatch):
    monkeypatch.setattr(gate, "cosign_verify", lambda *a: False)
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "cosign" in msg


def test_bundle_sha_mismatch(pass_env, gate):
    report = json.loads((pass_env["plan_dir"] / "g2g3_report.json").read_text())
    report["inputs_sha256"]["train_hashes"] = "d" * 64
    (pass_env["plan_dir"] / "g2g3_report.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and ("bundle" in msg or "report sha" in msg)


def test_bundle_truncated(pass_env, gate):
    path = pass_env["plan_dir"] / "train_hashes.jsonl.gz"
    with gzip.open(path, "wt", encoding="utf-8") as gz:
        gz.write(json.dumps({"kind": "C27_TRAIN_HASHES"}) + "\n")
    report = json.loads((pass_env["plan_dir"] / "g2g3_report.json").read_text())
    report["inputs_sha256"]["train_hashes"] = _sha256_file(path)
    (pass_env["plan_dir"] / "g2g3_report.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok


def test_gate_dir_require_gate_false(pass_env, gate, monkeypatch):
    class FakeGate:
        @staticmethod
        def require_gate(_d):
            return False

    monkeypatch.setattr(gate, "_import_h1render_gate", lambda: FakeGate())
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
        gate_dir=str(pass_env["plan_dir"]),
    )
    assert not ok and "H1-render" in msg


def test_data_case_not_in_bundle(pass_env, gate):
    data = pass_env["data"]
    data.write_text(json.dumps({"case_sha256": "e" * 64}) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
        data_path=str(data),
    )
    assert not ok and "TRAIN data case" in msg


def test_data_empty(pass_env, gate):
    data = pass_env["data"]
    data.write_text("")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
        data_path=str(data),
    )
    assert not ok and "empty" in msg


def test_cli_pass_and_refuse(pass_env, gate):
    rc = gate.main(
        [
            "--g2-rundir",
            str(pass_env["rundir"]),
            "--plan-dir",
            str(pass_env["plan_dir"]),
            "--pins",
            str(pass_env["pins_path"]),
            "--g2-code-dir",
            str(pass_env["code_dir"]),
        ]
    )
    assert rc == 0
    rc2 = gate.main(
        [
            "--g2-rundir",
            str(pass_env["rundir"]),
            "--plan-dir",
            str(pass_env["plan_dir"]),
            "--pins",
            str(pass_env["pins_path"]),
            "--g2-code-dir",
            str(pass_env["code_dir"]),
            "--data",
            str(pass_env["data"].with_name("missing.jsonl")),
        ]
    )
    assert rc2 == 2


def _rebind(pass_env, **kw):
    plan = pass_env["plan_dir"]
    _write_report(plan, **kw)
    _write_receipt(
        plan,
        pass_env["rundir"],
        plan / "g2g3_report.json",
        json.loads(pass_env["pins_path"].read_text()),
        pass_env["pins_path"],
    )


def _call(pass_env, gate):
    return gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]), plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]), g2_code_dir=str(pass_env["code_dir"]),
        data_path=str(pass_env["data"]),
    )


def test_bundle_marker_mismatch(pass_env, gate):
    _rebind(pass_env, bundle_marker="0" * 64)
    ok, reason = _call(pass_env, gate)
    assert not ok and reason == "train bundle marker sha"


def test_bundle_producer_sha_mismatch(pass_env, gate):
    _rebind(pass_env, producer_sha="b" * 40)
    ok, reason = _call(pass_env, gate)
    assert not ok and reason == "train bundle producer sha"


def test_bundle_units_mismatch(pass_env, gate):
    _rebind(pass_env, units_sha="d" * 64)
    ok, reason = _call(pass_env, gate)
    assert not ok and reason == "train bundle units sha"


def test_bundle_filter_mismatch(pass_env, gate):
    _rebind(pass_env)
    (pass_env["rundir"] / "trainside_filter.json").write_text('{"x":1}\n')
    ok, reason = _call(pass_env, gate)
    assert not ok and reason == "train bundle filter sha"


def test_real_producer_bundle_footer_accepted(pass_env, gate, tmp_path):
    """Sonnet d038b #1: a bundle from the real producer's write_bundle must pass the gate's footer check."""
    import importlib.util as iu
    import sys as _s
    root = Path(__file__).resolve().parents[2]
    m = _s.modules.get("c27")
    if m is not None and not hasattr(m, "__path__"):
        for k in [k for k in _s.modules if k == "c27" or k.startswith("c27.")]:
            del _s.modules[k]
    _s.path.insert(0, str(root / "src")); _s.path.insert(0, str(root / "src" / "g2"))
    spec = iu.spec_from_file_location("g2g3_train_hashes_gate_it", root / "src" / "g2" / "g2g3_train_hashes.py")
    prod = iu.module_from_spec(spec); spec.loader.exec_module(prod)
    plan = pass_env["plan_dir"]
    hdr = {
        "kind": "C27_TRAIN_HASHES",
        "canon_version": CANON_VERSION,
        "c27_sha": C27_SHA,
        "code_sha256": _repo_code_sha256(),
        "units_sha256": UNITS_PIN,
        "marker_sha256": _sha256_file(pass_env["rundir"] / "G2V5_DET_VERIFY_OK_PROVISIONAL"),
        "filter_sha256": _sha256_file(pass_env["rundir"] / "trainside_filter.json"),
    }
    rec = {"fk": "1" * 32, "src": "open", "sf": "attribute", "ch": "2" * 64, "sh": "3" * 64, "rs": CASE_RS,
           "mh": "", "c26": "4" * 64, "rk": [], "vk": [], "vch": "5" * 64, "nv": 0}
    bundle = plan / "train_hashes.jsonl.gz"
    prod.write_bundle(
        str(bundle),
        hdr,
        [{"fk": "6" * 32, "h": ["7" * 16]}],
        [{"k": "dsld_train", "h": ["8" * 16]}],
        [rec],
        dict(GOOD_COUNTS, n_case=1, hold_check=dict(GOOD_HOLD_CHECK)),
    )
    _write_rehash(plan)
    _write_report(plan, train_hash_sha=_sha256_file(bundle))
    _write_receipt(
        plan,
        pass_env["rundir"],
        plan / "g2g3_report.json",
        json.loads(pass_env["pins_path"].read_text()),
        pass_env["pins_path"],
    )
    _mp = Path(str(pass_env["data"]) + ".manifest.json")
    _m = json.loads(_mp.read_text()); _m["train_hashes_sha256"] = _sha256_file(bundle); _mp.write_text(json.dumps(_m))
    assert _call(pass_env, gate) == (True, "PLAN_G2 PASS")


def test_rebind_still_passes(pass_env, gate):
    _rebind(pass_env)
    assert _call(pass_env, gate) == (True, "PLAN_G2 PASS")


def test_shell_scripts_plan_g2_before_gpu():
    for sh, gpu_pat in (
        (LAUNCH_SH, 'mkdir -p "$OUT"'),
        (PCAD_V4, "pgrep"),
        (PCAD_V5, "pgrep"),
    ):
        text = sh.read_text(encoding="utf-8")
        assert "~/c27_ops/h1render/plan_g2_gate.py" not in text
        gate_i = next(i for i, ln in enumerate(text.splitlines()) if "plan_g2_gate.py" in ln)
        gpu_i = next(i for i, ln in enumerate(text.splitlines()) if gpu_pat in ln)
        assert gate_i < gpu_i, sh.name
        subprocess.run(["bash", "-n", str(sh)], check=True)


def test_env_overrides_ignored(pass_env, gate, monkeypatch):
    monkeypatch.setenv("C27_PLAN_G2_PINS", "/bogus/pins.json")
    monkeypatch.setenv("C27_G2_RUNDIR", "/bogus/rundir")
    monkeypatch.setenv("C27_PLAN_G2_DIR", "/bogus/plan")
    monkeypatch.setenv("C27_G2_CODE_DIR", "/bogus/code")
    assert _call(pass_env, gate) == (True, "PLAN_G2 PASS")


def test_receipt_plan_pins_sha_mismatch(pass_env, gate):
    rep = json.loads((pass_env["plan_dir"] / "receipt.json").read_text())
    rep["plan_pins_sha256"] = "0" * 64
    (pass_env["plan_dir"] / "receipt.json").write_text(json.dumps(rep, sort_keys=True) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "plan_pins" in msg


def test_rehash_missing(pass_env, gate):
    (pass_env["plan_dir"] / "rehash.json").unlink()
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "rehash" in msg


def test_deployed_code_sha_mismatch(pass_env, gate):
    bad = _repo_code_sha256()
    rel = next(iter(bad))
    bad[rel] = "0" * 64
    _rebind(pass_env, code_sha=bad)
    ok, reason = _call(pass_env, gate)
    assert not ok and "deployed code" in reason


def test_report_bundle_format_mismatch(pass_env, gate):
    _rebind(pass_env, bundle_format=1)
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "bundle_format" in msg


def test_report_self_canary_zero(pass_env, gate):
    _rebind(pass_env, self_canary={"planted": 0, "detected": 0})
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "self_canary" in msg


def test_c26_not_run_without_waiver(pass_env, gate):
    pins = json.loads(pass_env["pins_path"].read_text())
    pins["c26_waiver"] = None
    bad_pins = pass_env["pins_path"].with_name("no_waiver.json")
    bad_pins.write_text(json.dumps(pins, sort_keys=True) + "\n")
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(bad_pins),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and "waiver" in msg


def test_g3_report_missing(pass_env, gate):
    data = pass_env["data"]
    Path(str(data) + ".g3.json").unlink()
    ok, msg = _call(pass_env, gate)
    assert not ok and "G3" in msg


def test_g3_report_fail(pass_env, gate):
    g3_path = Path(str(pass_env["data"]) + ".g3.json")
    g3 = json.loads(g3_path.read_text())
    g3["pass"] = False
    g3_path.write_text(json.dumps(g3, sort_keys=True) + "\n")
    ok, msg = _call(pass_env, gate)
    assert not ok and "G3" in msg


def test_data_manifest_missing_refused(pass_env, gate):
    Path(str(pass_env["data"]) + ".manifest.json").unlink()
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
        data_path=str(pass_env["data"]),
    )
    assert not ok and msg == "TRAIN data manifest missing"



def _rewrite_bundle_footer(pass_env, gate, **footer_over):
    plan = pass_env["plan_dir"]
    bundle = plan / "train_hashes.jsonl.gz"
    with gzip.open(bundle, "rt", encoding="utf-8") as gz:
        lines = gz.read().splitlines()
    foot = json.loads(lines[-1])
    for k, v in footer_over.items():
        if k == "counts":
            foot["counts"] = dict(foot["counts"], **v)
        else:
            foot[k] = v
    lines[-1] = json.dumps(foot, sort_keys=True)
    with gzip.open(bundle, "wt", encoding="utf-8") as gz:
        gz.write("\n".join(lines) + "\n")
    return _sha256_file(bundle)


@pytest.mark.parametrize("over,reason", [
    ({"counts": {"raw_products_missing": 2}}, "train bundle raw_products_missing"),
    ({"counts": {"canon_ab_disagree": 1}}, "train bundle canon_ab_disagree"),
    ({"hold_check": {"d": 0, "g": 1}}, "train bundle hold_check"),
    ({"counts": {"c26_value_check": "not_run"}}, "train bundle c26_value_check not run"),
    ({"counts": {"c26_tables_n": 0}}, "train bundle c26_tables_n"),
])
def test_footer_coverage_counts_refused(pass_env, gate, over, reason):
    """D011-39 N3: footer coverage counters are enforced (bundle sha re-bound so only the footer differs)."""
    plan = pass_env["plan_dir"]
    new_sha = _rewrite_bundle_footer(pass_env, gate, **over)
    rep = json.loads((plan / "g2g3_report.json").read_text())
    rep["inputs_sha256"]["train_hashes"] = new_sha
    (plan / "g2g3_report.json").write_text(json.dumps(rep, sort_keys=True) + "\n")
    _write_rehash(plan)
    _write_receipt(plan, pass_env["rundir"], plan / "g2g3_report.json",
                   json.loads(pass_env["pins_path"].read_text()), pass_env["pins_path"])
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]), plan_dir=str(plan), pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]), data_path=str(pass_env["data"]),
    )
    assert not ok and msg == reason


def test_real_shaped_waived_c26_checks_pass(pass_env, gate):
    """D011-39 N1: the vault emits waived C26 checks with count null + must_be_zero; with the pinned waiver they pass."""
    plan = pass_env["plan_dir"]
    rep = json.loads((plan / "g2g3_report.json").read_text())
    rep["not_run"] = ["c26_minhash_near_matches", "c26_row_matches"]
    rep["checks"]["c26_row_matches"] = {"count": None, "must_be_zero": True}
    rep["checks"]["c26_minhash_near_matches"] = {"count": None, "must_be_zero": True}
    (plan / "g2g3_report.json").write_text(json.dumps(rep, sort_keys=True) + "\n")
    _write_receipt(plan, pass_env["rundir"], plan / "g2g3_report.json",
                   json.loads(pass_env["pins_path"].read_text()), pass_env["pins_path"])
    kw = dict(g2_rundir=str(pass_env["rundir"]), plan_dir=str(plan), pins_path=str(pass_env["pins_path"]),
              g2_code_dir=str(pass_env["code_dir"]), data_path=str(pass_env["data"]))
    assert gate.require_plan_g2(**kw) == (True, "PLAN_G2 PASS")
    rep["not_run"].append("near_dup_cases")
    (plan / "g2g3_report.json").write_text(json.dumps(rep, sort_keys=True) + "\n")
    _write_receipt(plan, pass_env["rundir"], plan / "g2g3_report.json",
                   json.loads(pass_env["pins_path"].read_text()), pass_env["pins_path"])
    ok, msg = gate.require_plan_g2(**kw)
    assert not ok and "not_run" in msg


def test_report_self_canary_missing_kind(pass_env, gate):
    """D011-39 N9: a self-canary that skipped a pinned kind is refused even if planted == detected."""
    _rebind(pass_env, self_canary={"planted": 6, "detected": 6,
                                   "kinds": ["c26", "c26v", "exact", "gtin", "near_dup", "renamed"]})
    ok, msg = gate.require_plan_g2(
        g2_rundir=str(pass_env["rundir"]),
        plan_dir=str(pass_env["plan_dir"]),
        pins_path=str(pass_env["pins_path"]),
        g2_code_dir=str(pass_env["code_dir"]),
    )
    assert not ok and msg == "self_canary kinds"
