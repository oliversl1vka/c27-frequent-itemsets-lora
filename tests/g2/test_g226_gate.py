"""D011-26 gate tests: load_provisional, check_provisional, check_consensus, run_g2v5 marker fields."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "g2"))
import g2_consensus as C

RUNNER = ROOT / "hub" / "run_g2v5.sh"
G2_SRC = ROOT / "src" / "g2"
CODE = [
    "g2_det5.py",
    "g2_det4.py",
    "g2_det3.py",
    "g2_verify4.py",
    "g2_verify3.py",
    "g2_verify2.py",
    "g2_prep_det.py",
    "g2_readers_g2.py",
    "canon_memo.py",
    "sig.py",
]
KEY_NAMES = list(C._KEY_SHA_KEYS)
INPUT_NAMES = ("split_families.json", "train_pilot_assigned.json", "units.jsonl")


def _write_marker(g2dir, record, nonce=None):
    nonce = nonce or record["nonce"]
    body = nonce + "\n" + json.dumps(record, sort_keys=True) + "\n"
    (g2dir / C.PROV).write_text(body)


def _build_run(base, *, tamper=None, skip_xcanary=False, xcanary_extra=None):
    """Return (g2dir Path, det, ver, fsha, code_dir, run_script, inputs dict)."""
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    code_dir = base / "code"
    code_dir.mkdir()
    run_script = base / "run_g2v5.sh"
    run_script.write_text("# runner\n")
    for fn in CODE:
        (code_dir / fn).write_text(f"# {fn}\n")
    inputs = {}
    for name in INPUT_NAMES:
        p = base / name
        p.write_text(json.dumps({"n": name}) + "\n")
        inputs[name] = str(p)
    g2 = base / "run_fixture"
    g2.mkdir()
    nonce = "aa" * 8
    filt = {"nonce": nonce, "key_version": "g2v5", "drop_products": [], "drop_open_families": []}
    fp = g2 / "trainside_filter.json"
    fp.write_text(json.dumps(filt))
    fsha = hashlib.sha256(fp.read_bytes()).hexdigest()
    det = {"nonce": nonce, "filter_sha256": fsha, "counts": {"G2_DET_STOPS_ZERO": 1}}
    ver = {"nonce": nonce, "filter_sha256": fsha, "counts": {"G2_VERIFY_ZERO": 1}}
    (g2 / "g2_det_result.json").write_text(json.dumps(det))
    (g2 / "g2_verify_result.json").write_text(json.dumps(ver))
    key_sha = {}
    for kn in KEY_NAMES:
        kp = g2 / kn
        kp.write_bytes(kn.encode() + b"\n")
        key_sha[kn] = hashlib.sha256(kp.read_bytes()).hexdigest()
    code_sha = {}
    for fn in CODE:
        code_sha[fn] = hashlib.sha256((code_dir / fn).read_bytes()).hexdigest()
    code_sha["run_g2v5.sh"] = hashlib.sha256(run_script.read_bytes()).hexdigest()
    record = {
        "kind": C.PROV,
        "nonce": nonce,
        "rundir": g2.name,
        "filter_sha256": fsha,
        "code_sha256": code_sha,
        "input_sha256": {n: hashlib.sha256(open(inputs[n], "rb").read()).hexdigest() for n in INPUT_NAMES},
        "input_paths": dict(inputs),
        "run_script_path": str(run_script),
        "python_version": sys.version.split()[0],
        "pythonhashseed": "0",
        "key_sha256": key_sha,
        "det_counts_sha256": hashlib.sha256(json.dumps(det["counts"], sort_keys=True).encode()).hexdigest(),
        "verify_counts_sha256": hashlib.sha256(json.dumps(ver["counts"], sort_keys=True).encode()).hexdigest(),
    }
    if tamper == "code":
        (code_dir / "g2_det5.py").write_text("# tampered\n")
    elif tamper == "input":
        open(inputs["units.jsonl"], "w").write("{}\n")
    elif tamper == "key":
        (g2 / "hold_keys.bin").write_bytes(b"tamper")
    elif tamper == "nonce":
        record["nonce"] = "bb" * 8
    elif tamper == "no_python_version":
        del record["python_version"]
    _write_marker(g2, record, nonce if tamper != "nonce" else record["nonce"])
    if not skip_xcanary:
        xc = {
            "kind": "G2_XCANARY_RESULT",
            "nonce": nonce,
            "hold_keys_sha256": key_sha["hold_keys.bin"],
            "items_sha256": "c" * 64,
            "confusion": {"ok|ok": 1},
            "n_items": 3,
            "n_disagree": 0,
        }
        if xcanary_extra:
            xc.update(xcanary_extra)
        (g2 / C._XCANARY).write_text(json.dumps(xc, sort_keys=True))
    return g2, det, ver, fsha, str(code_dir), str(g2), inputs, record


@pytest.mark.parametrize(
    "body",
    [
        "[]",
        '"x"',
        "1",
        json.dumps({"kind": C.PROV, "nonce": "n"}),
    ],
)
def test_load_provisional_bad_json(tmp_path, body):
    g2 = tmp_path / "g2"
    g2.mkdir()
    (g2 / C.PROV).write_text("n\n" + body + "\n")
    assert C.load_provisional(str(g2)) is None


def test_check_provisional_tampers(tmp_path):
    for tamper in ("code", "input", "key", "nonce"):
        g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(tmp_path / tamper, tamper=tamper)
        assert not C.check_provisional(str(g2), det, ver, fsha, code_dir, rundir)
    g2, det, ver, fsha, code_dir, rundir, _, rec = _build_run(tmp_path / "nopy")
    rec2 = dict(rec)
    del rec2["python_version"]
    _write_marker(g2, rec2)
    assert C.load_provisional(str(g2)) is None


def test_check_consensus_requires_provisional(tmp_path):
    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(tmp_path / "ok")
    C.write_consensus(str(g2))
    (Path(code_dir) / "g2_det5.py").write_text("# break\n")
    assert not C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)


def test_check_consensus_xcanary_failures(tmp_path):
    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(tmp_path / "nox", skip_xcanary=True)
    C.write_consensus(str(g2))
    assert not C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)

    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(
        tmp_path / "dis", xcanary_extra={"n_disagree": 1}
    )
    C.write_consensus(str(g2))
    assert not C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)

    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(
        tmp_path / "hold", xcanary_extra={"hold_keys_sha256": "f" * 64}
    )
    C.write_consensus(str(g2))
    assert not C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)


def test_check_consensus_pass(tmp_path):
    g2, det, ver, fsha, code_dir, rundir, _, _ = _build_run(tmp_path / "pass")
    C.write_consensus(str(g2))
    assert C.check_provisional(str(g2), det, ver, fsha, code_dir, rundir)
    assert C.check_consensus(str(g2), det, ver, fsha, code_dir, rundir)


STUB_DET = r'''
import json, os, sys
rd = sys.argv[4]; os.makedirs(rd, exist_ok=True)
open(os.path.join(rd, "trainside_filter.json"), "w").write('{"drop_products": []}')
import hashlib
fs = hashlib.sha256(open(os.path.join(rd, "trainside_filter.json"), "rb").read()).hexdigest()
json.dump({"nonce": "00ff00ff00ff00ff", "filter_sha256": fs, "counts": {"G2_DET_STOPS_ZERO": 1}}, open(os.path.join(rd, "g2_det_result.json"), "w"))
for kn in ("hold_keys.bin", "hold_tabs.bin", "keyhash_det.jsonl", "keyhash_verify.jsonl"):
    open(os.path.join(rd, kn), "wb").write(kn.encode())
open(os.path.join(os.path.dirname(rd), "det_ran"), "w").write("1")
'''
STUB_VER = r'''
import json, os, sys, hashlib
rd = sys.argv[4]
fs = hashlib.sha256(open(os.path.join(rd, "trainside_filter.json"), "rb").read()).hexdigest()
json.dump({"nonce": "00ff00ff00ff00ff", "filter_sha256": fs, "counts": {"G2_VERIFY_ZERO": 1}}, open(os.path.join(rd, "g2_verify_result.json"), "w"))
'''


def _runner_layout(tmp_path):
    home = tmp_path / "home"
    ops, g2 = home / "c27_ops", home / "c27_ops" / "g2"
    g2.mkdir(parents=True)
    shutil.copy(RUNNER, ops / "run_g2v5.sh")
    readers = G2_SRC / "g2_readers_g2.py"
    for fn in CODE:
        if fn == "g2_readers_g2.py" and readers.is_file():
            shutil.copy(readers, g2 / fn)
        elif fn == "g2_det5.py":
            (g2 / fn).write_text(STUB_DET)
        elif fn == "g2_verify4.py":
            (g2 / fn).write_text(STUB_VER)
        else:
            (g2 / fn).write_text("# stub\n")
    py = home / "c27_data" / "venv-data" / "bin"
    py.mkdir(parents=True)
    os.symlink(sys.executable, py / "python")
    for rel in (
        "final/split_families.json",
        "vaultart/train_pilot_assigned.json",
        "final/bundle/units.jsonl",
    ):
        p = home / "c27_data" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}")
    (home / "c27_data" / "g2").mkdir()
    return home, ops


def test_run_g2v5_marker_new_fields(tmp_path):
    home, ops = _runner_layout(tmp_path)
    env = dict(os.environ, HOME=str(home))
    env.pop("C27_G2_EXCLUDE", None); env.pop("C27_G2_EXCLUDE_SHA256", None)
    env["C27_G2_MARKER_ALLOW_NO_EXCLUDE"] = "1"  # D011-34 test-only opt-out
    up = home / "c27_data" / "final" / "bundle" / "units.jsonl"
    env["C27_G2_UNITS"] = str(up)  # D011-29 units binding
    env["C27_G2_UNITS_SHA256"] = hashlib.sha256(up.read_bytes()).hexdigest()
    r = subprocess.run(
        ["bash", "run_g2v5.sh"],
        cwd=ops,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    rds = [d for d in (home / "c27_data" / "g2").iterdir() if d.name.startswith("run_")]
    assert len(rds) == 1
    rec = json.loads((rds[0] / C.PROV).read_text().split("\n")[1])
    assert rec["python_version"]
    assert rec["pythonhashseed"] == "0"
    assert set(rec["input_paths"]) == set(INPUT_NAMES)
    assert set(rec["key_sha256"]) == set(KEY_NAMES)
    assert rec["run_script_path"] == str(ops / "run_g2v5.sh")
    assert "g2_readers_g2.py" in rec["code_sha256"]
    assert set(rec["code_sha256"]) == set(CODE) | {"run_g2v5.sh"}
