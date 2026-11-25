"""C27-G2-16 preventive check: run hub/run_g2v5.sh from the DEPLOYED layout (HOME/c27_ops/run_g2v5.sh, code in HOME/c27_ops/g2,
invoked as `bash run_g2v5.sh` from ~/c27_ops exactly like the Hub launch) with stub det5/verify4, and require the
OK_PROVISIONAL marker to be written with the real runner's sha. Also: a missing code file fails the preflight before det5 runs."""
import hashlib, json, os, shutil, subprocess, sys
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNNER = os.path.join(ROOT, "hub", "run_g2v5.sh")
G2_READERS = os.path.join(ROOT, "src", "g2", "g2_readers_g2.py")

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
CODE = ["g2_det5.py", "g2_det4.py", "g2_det3.py", "g2_verify4.py", "g2_verify3.py", "g2_verify2.py", "g2_prep_det.py", "g2_readers_g2.py", "canon_memo.py", "sig.py"]


def _layout(tmp_path, drop=None):
    home = tmp_path / "home"
    ops, g2 = home / "c27_ops", home / "c27_ops" / "g2"
    g2.mkdir(parents=True)
    shutil.copy(RUNNER, ops / "run_g2v5.sh")
    for fn in CODE:
        if fn == drop:
            continue
        if fn == "g2_readers_g2.py" and os.path.isfile(G2_READERS):
            shutil.copy(G2_READERS, g2 / fn)
        elif fn == "g2_det5.py":
            (g2 / fn).write_text(STUB_DET)
        elif fn == "g2_verify4.py":
            (g2 / fn).write_text(STUB_VER)
        else:
            (g2 / fn).write_text("# stub\n")
    py = home / "c27_data" / "venv-data" / "bin"
    py.mkdir(parents=True)
    os.symlink(sys.executable, py / "python")
    for rel in ["final/split_families.json", "vaultart/train_pilot_assigned.json", "final/bundle/units.jsonl"]:
        p = home / "c27_data" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}")
    (home / "c27_data" / "g2").mkdir()
    return home, ops


def _units_env(home, sha=None):
    up = home / "c27_data" / "final" / "bundle" / "units.jsonl"
    return {"C27_G2_UNITS": str(up), "C27_G2_UNITS_SHA256": sha or hashlib.sha256(up.read_bytes()).hexdigest()}


def _run(home, ops, how, extra=None):
    env = dict(os.environ, HOME=str(home))
    env.pop("C27_G2_UNITS", None); env.pop("C27_G2_UNITS_SHA256", None)
    env.update(_units_env(home) if extra is None else extra)
    env.pop("C27_G2_EXCLUDE", None); env.pop("C27_G2_EXCLUDE_SHA256", None)
    env["C27_G2_MARKER_ALLOW_NO_EXCLUDE"] = "1"  # D011-34: test-only opt-out (inactive-exclusion layout tests)
    if how == "relative":
        cmd, cwd = ["bash", "run_g2v5.sh"], ops
    else:
        cmd, cwd = ["bash", str(ops / "run_g2v5.sh")], home
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("how", ["relative", "absolute"])
def test_marker_written_from_deployed_layout(tmp_path, how):
    home, ops = _layout(tmp_path)
    r = _run(home, ops, how)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "G2V5_FLAGS OK_PROVISIONAL" in r.stdout and "G2V5_DONE_OK_PROVISIONAL" in r.stdout
    assert "PASS" not in r.stdout.replace("OK_PROVISIONAL", "")
    rds = [d for d in (home / "c27_data" / "g2").iterdir() if d.name.startswith("run_")]
    assert len(rds) == 1
    m = (rds[0] / "G2V5_DET_VERIFY_OK_PROVISIONAL").read_text().split("\n")
    assert m[0] == "00ff00ff00ff00ff"
    rec = json.loads(m[1])
    want = hashlib.sha256(open(ops / "run_g2v5.sh", "rb").read()).hexdigest()
    assert rec["code_sha256"]["run_g2v5.sh"] == want
    assert set(rec["code_sha256"]) == set(CODE) | {"run_g2v5.sh"}
    assert rec.get("python_version")
    assert rec.get("pythonhashseed") == "0"
    assert set(rec.get("input_paths", {})) == {
        "split_families.json",
        "train_pilot_assigned.json",
        "units.jsonl",
    }
    assert set(rec.get("key_sha256", {})) == {
        "hold_keys.bin",
        "hold_tabs.bin",
        "keyhash_det.jsonl",
        "keyhash_verify.jsonl",
    }
    assert rec.get("run_script_path")


def test_preflight_fails_before_det5(tmp_path):
    home, ops = _layout(tmp_path, drop="sig.py")
    r = _run(home, ops, "relative")
    assert r.returncode != 0 and "G2V5_FAIL preflight: missing sig.py" in r.stdout
    assert not (home / "c27_data" / "g2" / "det_ran").exists()


@pytest.mark.parametrize("extra", ["unset", "sha_unset", "sha_wrong"])
def test_units_binding_refused_before_det5(tmp_path, extra):
    """D011-29: run 13 is bound to the rebuilt units hash; no env / wrong sha -> no rundir, no det5."""
    home, ops = _layout(tmp_path)
    e = {"unset": {}, "sha_unset": {"C27_G2_UNITS": _units_env(home)["C27_G2_UNITS"]},
         "sha_wrong": _units_env(home, sha="0" * 64)}[extra]
    r = _run(home, ops, "relative", extra=e)
    assert r.returncode != 0
    assert not [d for d in (home / "c27_data" / "g2").iterdir() if d.name.startswith("run_")]
    assert "G2V5_DONE" not in r.stdout
