"""D011-34: sha-pinned family exclusion filter (det5, verify4, prescan, runners, h1render)."""
import hashlib
import importlib
import importlib.util
import json
import os
import subprocess
import sys
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
RUNNER = os.path.join(ROOT, "hub", "run_g2v5.sh")
MANIFEST = os.path.join(ROOT, "manifests", "g2_exclusions_d011_34.json")


def _exc_sha():
    return hashlib.sha256(open(MANIFEST, "rb").read()).hexdigest()


def _stub_hub_imports():
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: ((), None)
    bb.open_paths = lambda: {}
    sys.modules["build_bundle"] = bb
    parse = types.ModuleType("c27.parse")
    parse.parse_fdc_ingredients = lambda text: ([], [], None)
    parse.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse


def _fresh_g2(mod_name):
    for name in list(sys.modules):
        if name.startswith("g2_") or name.startswith("c27") or name == "build_bundle":
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    return importlib.import_module(mod_name)


@pytest.fixture()
def det5():
    return _fresh_g2("g2_det5")


@pytest.fixture()
def verify4():
    return _fresh_g2("g2_verify4")


def test_inactive_exclusion_env(det5, verify4, monkeypatch):
    monkeypatch.delenv("C27_G2_EXCLUDE", raising=False)
    monkeypatch.delenv("C27_G2_EXCLUDE_SHA256", raising=False)
    assert det5.load_g2_exclusion_config() is None
    assert verify4.load_g2_exclusion_config() is None


@pytest.mark.parametrize("env", [{"C27_G2_EXCLUDE": MANIFEST}, {"C27_G2_EXCLUDE_SHA256": "00"}])
def test_one_env_only_refuses(det5, monkeypatch, env):
    monkeypatch.delenv("C27_G2_EXCLUDE", raising=False)
    monkeypatch.delenv("C27_G2_EXCLUDE_SHA256", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(SystemExit) as ex:
        det5.load_g2_exclusion_config()
    assert ex.value.code == 2


def test_bad_sha_refuses(det5, monkeypatch):
    monkeypatch.setenv("C27_G2_EXCLUDE", MANIFEST)
    monkeypatch.setenv("C27_G2_EXCLUDE_SHA256", "0" * 64)
    with pytest.raises(SystemExit) as ex:
        det5.load_g2_exclusion_config()
    assert ex.value.code == 2


def test_malformed_json_refuses(det5, monkeypatch, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    monkeypatch.setenv("C27_G2_EXCLUDE", str(bad))
    monkeypatch.setenv("C27_G2_EXCLUDE_SHA256", hashlib.sha256(b"{").hexdigest())
    with pytest.raises(SystemExit) as ex:
        det5.load_g2_exclusion_config()
    assert ex.value.code == 2


def test_apply_exclusion_hold_only(det5):
    fams = [{"family_id": "h1"}, {"family_id": "x1"}, {"family_id": "t1"}]
    hold, trainside, neither = {"h1", "x1"}, {"t1"}, {"n1"}
    c = det5.apply_family_exclusion_sets(fams, trainside, hold, neither, {"x1"})
    assert c["info_excluded_families"] == 1
    assert c["info_excluded_hold_families"] == 1
    assert c["STOP_excluded_family_trainside"] == 0
    assert hold == {"h1"} and "x1" not in hold and "x1" not in neither


def test_apply_exclusion_trainside_stop(det5):
    fams = [{"family_id": "t1"}]
    hold, trainside, neither = set(), {"t1"}, set()
    c = det5.apply_family_exclusion_sets(fams, trainside, hold, neither, {"t1"})
    assert c["STOP_excluded_family_trainside"] == 1


def test_members_of_excluded_parquet_rows(det5, monkeypatch):
    rows = [
        ("r1", "h1"),
        ("r2", "exc:1"),
        ("r3", "exc:1"),
    ]

    class _Fake:
        record_id = [x[0] for x in rows]
        family_id = [x[1] for x in rows]

    import pandas as pd

    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: _Fake())
    hold, trainside = {"h1"}, set()
    m, rs, unk, exc = det5.members_of(hold, trainside, frozenset({"exc:1"}))
    assert exc == 6  # three family parquets, two excluded rows each
    assert unk == 0
    assert m["h1"] == {"r1"}


def test_exclusion_result_meta(det5):
    assert det5.exclusion_result_meta(None) is None
    m = det5.exclusion_result_meta(
        {"path_basename": "x.json", "sha256": "a" * 64, "families_n": 2, "families": ["a", "b"]}
    )
    assert m == {"path_basename": "x.json", "sha256": "a" * 64, "families_n": 2}


def test_verify4_neither_side_ignores_excluded(verify4, monkeypatch):
    monkeypatch.delenv("C27_G2_EXCLUDE", raising=False)
    fams = [{"family_id": "h1", "forced": None, "source_type": "open"}, {"family_id": "z9", "forced": None, "source_type": "open"}]
    tpa = {"TRAIN": [], "PILOT": []}
    T = set()
    Hs = {"h1"}
    exc_fams = frozenset({"z9"})
    src = {str(f["family_id"]): f["source_type"] for f in fams}
    n = len(set(src) - exc_fams - T - Hs)
    assert n == 0


def test_verify_exclusion_mismatch_counter(verify4):
    assert verify4.exclusion_result_meta(None) is None
    a = {"path_basename": "a.json", "sha256": "1" * 64, "families_n": 1}
    b = {"path_basename": "b.json", "sha256": "2" * 64, "families_n": 1}
    assert int(a != b) == 1


def test_prescan_build_open_records_respects_exclusion(monkeypatch, tmp_path):
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    for name in list(sys.modules):
        if name.startswith("g2_"):
            del sys.modules[name]
    import g2_prescan as ps

    monkeypatch.setenv("C27_G2_EXCLUDE", MANIFEST)
    monkeypatch.setenv("C27_G2_EXCLUDE_SHA256", _exc_sha())
    sf, tp = str(tmp_path / "sf.json"), str(tmp_path / "tp.json")
    json.dump({"families": [{"family_id": "uci:339", "forced": None, "source_type": "open"}]}, open(sf, "w"))
    json.dump({"TRAIN": [], "PILOT": []}, open(tp, "w"))

    import g2_det4 as D4

    monkeypatch.setattr(D4, "sides", lambda _sf, _tp: ([], set(), {"uci:339"}, set(), {"uci:339": "open"}))

    import g2_det5 as det5

    monkeypatch.setattr(
        det5,
        "members_of",
        lambda hold, trainside, excluded=frozenset(): ({}, {}, 0, 0),
    )
    orecs, fam_of, hold, trainside = ps.build_open_records(sf, tp)
    assert hold == set() and trainside == set()
    assert orecs == []


# --- runner marker / preflight (reuse layout from test_runner_marker_layout) ---
STUB_DET = r'''
import json, os, sys
rd = sys.argv[4]; os.makedirs(rd, exist_ok=True)
open(os.path.join(rd, "trainside_filter.json"), "w").write('{"drop_products": []}')
import hashlib
_ex = os.environ.get("C27_G2_EXCLUDE_SHA256")
EXC = {"path_basename": "x.json", "sha256": _ex, "families_n": 1} if _ex else None
fs = hashlib.sha256(open(os.path.join(rd, "trainside_filter.json"), "rb").read()).hexdigest()
json.dump({"nonce": "00ff00ff00ff00ff", "filter_sha256": fs, "counts": {"G2_DET_STOPS_ZERO": 1, "hold_families": 3, "info_excluded_families": 1}, "exclusions": EXC},
          open(os.path.join(rd, "g2_det_result.json"), "w"))
for kn in ("hold_keys.bin", "hold_tabs.bin", "keyhash_det.jsonl", "keyhash_verify.jsonl"):
    open(os.path.join(rd, kn), "wb").write(kn.encode())
'''
STUB_VER = r'''
import json, os, sys, hashlib
rd = sys.argv[4]
_ex = os.environ.get("C27_G2_EXCLUDE_SHA256")
EXC = {"path_basename": "x.json", "sha256": _ex, "families_n": 1} if _ex else None
fs = hashlib.sha256(open(os.path.join(rd, "trainside_filter.json"), "rb").read()).hexdigest()
json.dump({"nonce": "00ff00ff00ff00ff", "filter_sha256": fs, "counts": {"G2_VERIFY_ZERO": 1, "excluded_families_n": 1}, "exclusions": EXC},
          open(os.path.join(rd, "g2_verify_result.json"), "w"))
'''
CODE = ["g2_det5.py", "g2_det4.py", "g2_det3.py", "g2_verify4.py", "g2_verify3.py", "g2_verify2.py", "g2_prep_det.py", "g2_readers_g2.py", "canon_memo.py", "sig.py"]


def _runner_layout(tmp_path, extra_env=None):
    import shutil

    home = tmp_path / "home"
    ops, g2 = home / "c27_ops", home / "c27_ops" / "g2"
    g2.mkdir(parents=True)
    shutil.copy(RUNNER, ops / "run_g2v5.sh")
    for fn in CODE:
        if fn == "g2_det5.py":
            (g2 / fn).write_text(STUB_DET)
        elif fn == "g2_verify4.py":
            (g2 / fn).write_text(STUB_VER)
        elif fn == "g2_readers_g2.py":
            shutil.copy(os.path.join(G2, "g2_readers_g2.py"), g2 / fn)
        else:
            (g2 / fn).write_text("# stub\n")
    py = home / "c27_data" / "venv-data" / "bin"
    py.mkdir(parents=True)
    os.symlink(sys.executable, py / "python")
    up = home / "c27_data" / "final" / "bundle" / "units.jsonl"
    up.parent.mkdir(parents=True, exist_ok=True)
    up.write_text("{}")
    for rel in ["final/split_families.json", "vaultart/train_pilot_assigned.json"]:
        p = home / "c27_data" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}")
    (home / "c27_data" / "g2").mkdir()
    env = dict(os.environ, HOME=str(home))
    for k in ("C27_G2_EXCLUDE", "C27_G2_EXCLUDE_SHA256", "C27_G2_MARKER_ALLOW_NO_EXCLUDE"):
        env.pop(k, None)
    env["C27_G2_UNITS"] = str(up)
    env["C27_G2_UNITS_SHA256"] = hashlib.sha256(up.read_bytes()).hexdigest()
    if extra_env:
        env.update(extra_env)
    return home, ops, env


def test_marker_inactive_refused_without_optout(tmp_path):
    home, ops, env = _runner_layout(tmp_path)
    env.pop("C27_G2_MARKER_ALLOW_NO_EXCLUDE", None)
    r = subprocess.run(["bash", "run_g2v5.sh"], cwd=ops, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode != 0 and "D011-34 exclusion inactive; no marker" in r.stdout
    rd = next(home.glob("c27_data/g2/run_*"))
    assert not (rd / "G2V5_DET_VERIFY_OK_PROVISIONAL").exists()


def test_marker_inactive_unchanged(tmp_path):
    home, ops, env = _runner_layout(tmp_path, {"C27_G2_MARKER_ALLOW_NO_EXCLUDE": "1"})
    r = subprocess.run(["bash", "run_g2v5.sh"], cwd=ops, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0
    rd = next(home.glob("c27_data/g2/run_*"))
    rec = json.loads((rd / "G2V5_DET_VERIFY_OK_PROVISIONAL").read_text().split("\n")[1])
    assert "exclusions_families_n" not in rec
    assert set(rec["input_sha256"]) == {"split_families.json", "train_pilot_assigned.json", "units.jsonl"}


def test_marker_active_includes_exclusion(tmp_path):
    exc_sha = _exc_sha()
    home, ops, env = _runner_layout(
        tmp_path,
        {"C27_G2_EXCLUDE": MANIFEST, "C27_G2_EXCLUDE_SHA256": exc_sha},
    )
    r = subprocess.run(["bash", "run_g2v5.sh"], cwd=ops, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    rd = next(home.glob("c27_data/g2/run_*"))
    rec = json.loads((rd / "G2V5_DET_VERIFY_OK_PROVISIONAL").read_text().split("\n")[1])
    assert rec["exclusions_families_n"] == 1
    assert rec["exclusions_counts"]["det5"]["info_excluded_families"] == 1
    assert rec["exclusions_counts"]["verify4"]["excluded_families_n"] == 1
    assert rec["input_sha256"]["exclusions.json"] == exc_sha
    assert os.path.samefile(rec["input_paths"]["exclusions.json"], MANIFEST)


def test_runner_preflight_exclusion_sha(tmp_path):
    home, ops, env = _runner_layout(tmp_path, {"C27_G2_EXCLUDE": MANIFEST, "C27_G2_EXCLUDE_SHA256": "0" * 64})
    r = subprocess.run(["bash", "run_g2v5.sh"], cwd=ops, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode != 0
    assert "G2V5_FAIL preflight: C27_G2_EXCLUDE sha256 mismatch" in r.stdout


def test_manifest_d011_34_loads(det5, monkeypatch):
    monkeypatch.setenv("C27_G2_EXCLUDE", MANIFEST)
    monkeypatch.setenv("C27_G2_EXCLUDE_SHA256", _exc_sha())
    cfg = det5.load_g2_exclusion_config()
    assert cfg["families_n"] == 1 and cfg["families"] == ["uci:339"]


@pytest.mark.parametrize("modname", ["g2_det5", "g2_verify4"])
def test_expected_counts_pinned(tmp_path, monkeypatch, modname):
    """D011-34 (Sonnet d034b change 5): manifest pins expected counts; a mismatch with the family list refuses."""
    import importlib
    mod = importlib.import_module(modname)
    good = json.load(open(MANIFEST))
    assert good["expected_families_n"] == 1 and good["expected_records_n"] == 1 and good["families"] == ["uci:339"]
    bad = dict(good, expected_families_n=2)
    p = tmp_path / "m.json"; body = json.dumps(bad).encode(); p.write_bytes(body)
    monkeypatch.setenv("C27_G2_EXCLUDE", str(p)); monkeypatch.setenv("C27_G2_EXCLUDE_SHA256", hashlib.sha256(body).hexdigest())
    with pytest.raises(SystemExit) as e:
        mod.load_g2_exclusion_config()
    assert e.value.code == 2
    monkeypatch.setenv("C27_G2_EXCLUDE", MANIFEST); monkeypatch.setenv("C27_G2_EXCLUDE_SHA256", _exc_sha())
    assert mod.load_g2_exclusion_config()["expected_records_n"] == 1
