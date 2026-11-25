"""D011-15 guard tests: G2 v5 markers, consensus (real mode), provisional dry-run I/O."""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
DET5_SRC = ROOT / "src" / "g2" / "g2_det5.py"
_REFUSE_G2 = "REFUSE: G2 v5 det+verify results missing, failing, or not from the same run"
_REFUSE_PROV = "REFUSE: G2 not PASS (PROVISIONAL)"


def _ensure_g2_ops(home):
    g2_ops = Path(home) / "c27_ops" / "g2"
    g2_ops.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "src" / "g2" / "g2_consensus.py", g2_ops / "g2_consensus.py")
    return g2_ops


def _provisional_record(g2dir, nonce, fsha, det, ver, *, filter_override=None, det5_sha=None):
    det5_sha = det5_sha or hashlib.sha256(DET5_SRC.read_bytes()).hexdigest()
    record = {
        "kind": "G2V5_DET_VERIFY_OK_PROVISIONAL",
        "nonce": nonce,
        "rundir": Path(g2dir).name,
        "filter_sha256": filter_override if filter_override is not None else fsha,
        "code_sha256": {"g2_det5.py": det5_sha},
        "input_sha256": {"split_families.json": "0" * 64, "train_pilot_assigned.json": "0" * 64, "units.jsonl": "0" * 64},
        "det_counts_sha256": hashlib.sha256(json.dumps(det["counts"], sort_keys=True).encode()).hexdigest(),
        "verify_counts_sha256": hashlib.sha256(json.dumps(ver["counts"], sort_keys=True).encode()).hexdigest(),
    }
    return record


def _write_provisional_marker(g2dir, nonce, record):
    g2dir = Path(g2dir)
    body = nonce + "\n" + json.dumps(record, sort_keys=True) + "\n"
    (g2dir / "G2V5_DET_VERIFY_OK_PROVISIONAL").write_text(body)
    return body


def _write_consensus(g2dir, det, marker_body=None):
    g2dir = Path(g2dir)
    if marker_body is None:
        marker_body = (g2dir / "G2V5_DET_VERIFY_OK_PROVISIONAL").read_bytes()
    elif isinstance(marker_body, str):
        marker_body = marker_body.encode()
    sha = hashlib.sha256(marker_body).hexdigest()
    (g2dir / "G2_CONSENSUS_PASS").write_text(det["nonce"] + "\n" + sha + "\n")


def _write_g2(
    g2dir,
    nonce="n1",
    v5_marker=True,
    consensus=False,
    consensus_nonce=None,
    ver_nonce=None,
    *,
    old_pass_marker=False,
    filter_tamper=False,
    det5_sha_wrong=False,
    consensus_one_line=False,
    consensus_bad_sha=False,
):
    g2dir = Path(g2dir)
    g2dir.mkdir(parents=True, exist_ok=True)
    filt = {"nonce": nonce, "key_version": "g2v5", "drop_products": [], "drop_open_families": []}
    fp = g2dir / "trainside_filter.json"
    fp.write_text(json.dumps(filt))
    fsha = hashlib.sha256(fp.read_bytes()).hexdigest()
    det = {"nonce": nonce, "filter_sha256": fsha, "counts": {"G2_DET_STOPS_ZERO": 1}}
    ver = {"nonce": ver_nonce if ver_nonce is not None else nonce, "filter_sha256": fsha, "counts": {"G2_VERIFY_ZERO": 1}}
    (g2dir / "g2_det_result.json").write_text(json.dumps(det))
    (g2dir / "g2_verify_result.json").write_text(json.dumps(ver))
    (g2dir / "hold_keys.bin").write_bytes(b"\x01" * 16)
    marker_body = None
    if old_pass_marker:
        (g2dir / "G2V5_DET_VERIFY_PASS").write_text(nonce + "\n")
    elif v5_marker:
        wrong_sha = "f" * 64 if det5_sha_wrong else None
        fo = ("e" * 64) if filter_tamper else None
        record = _provisional_record(g2dir, nonce, fsha, det, ver, filter_override=fo, det5_sha=wrong_sha)
        marker_body = _write_provisional_marker(g2dir, nonce, record)
    if consensus:
        if consensus_one_line:
            (g2dir / "G2_CONSENSUS_PASS").write_text((consensus_nonce if consensus_nonce is not None else nonce) + "\n")
        elif consensus_bad_sha:
            (g2dir / "G2_CONSENSUS_PASS").write_text(det["nonce"] + "\n" + ("a" * 64) + "\n")
        else:
            _write_consensus(g2dir, det, marker_body)
    return det, ver, fsha


def _stub_sampler():
    mod = types.ModuleType("sampler")

    def draw(u, key, j, sf):
        return {
            "sha256": "deadbeef",
            "family_id": u["family_id"],
            "source_type": u["source_type"],
            "surface": sf,
            "n_rows": 1,
            "gold_size": 1,
            "gold_bin": 0,
            "gold": {},
            "rows": [],
            "rendered": "x",
            "table": [],
        }, None

    mod.draw = draw
    mod.mine_agreed = lambda *a, **k: ([], True)
    mod.parse_render = lambda *a, **k: []
    mod.gold_json = lambda *a, **k: {}
    mod.MINSUP = 1
    mod.KMAX = 1
    return mod


def _stub_g2_det5():
    mod = types.ModuleType("g2_det5")
    mod.__file__ = str(DET5_SRC)
    mod.rowkeys = lambda rows: (set(), {})
    mod.txkeys = lambda cap, full: set()
    mod.cnorm5 = lambda v, eu=False: str(v)
    return mod


def _load_render_pilot(monkeypatch, home):
    _ensure_g2_ops(home)
    monkeypatch.setitem(sys.modules, "sampler", _stub_sampler())
    monkeypatch.setitem(sys.modules, "g2_det5", _stub_g2_det5())
    for name in list(sys.modules):
        if name in ("render_pilot_v4", "g2_consensus"):
            del sys.modules[name]
    path = ROOT / "src" / "pcad" / "render_pilot_v4.py"
    spec = importlib.util.spec_from_file_location("render_pilot_v4", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_h1render(monkeypatch, home):
    _ensure_g2_ops(home)
    monkeypatch.setitem(sys.modules, "sampler", _stub_sampler())
    monkeypatch.setitem(sys.modules, "g2_det5", _stub_g2_det5())
    c27 = types.ModuleType("c27")
    c27.parse = types.ModuleType("c27.parse")
    c27.parse.parse_dsld_label = lambda d: ([], [], None)
    c27.parse.parse_fdc_ingredients = lambda x: ([], [], None)
    monkeypatch.setitem(sys.modules, "c27", c27)
    monkeypatch.setitem(sys.modules, "c27.parse", c27.parse)
    bb = types.ModuleType("build_bundle")
    bb.open_paths = lambda: {}
    bb.nfc = lambda x: x
    monkeypatch.setitem(sys.modules, "build_bundle", bb)
    for name in list(sys.modules):
        if name in ("h1render_prep", "g2_consensus"):
            del sys.modules[name]
    path = ROOT / "src" / "h1render" / "h1render_prep.py"
    spec = importlib.util.spec_from_file_location("h1render_prep", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _assert_refuse_g2(fn):
    with pytest.raises(SystemExit) as exc:
        fn()
    assert exc.value.code == 2


def _assert_refuse_prov(fn):
    with pytest.raises(SystemExit) as exc:
        fn()
    assert exc.value.code == 2


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def test_real_mode_refuses_without_consensus(home, tmp_path, monkeypatch):
    rp = _load_render_pilot(monkeypatch, home)
    g2 = tmp_path / "g2"
    _write_g2(g2, consensus=False)
    _assert_refuse_prov(lambda: rp.g2_guard(str(g2), provisional_dryrun=False))
    h1 = _load_h1render(monkeypatch, home)
    _assert_refuse_prov(lambda: h1.g2_guard(str(g2), provisional_dryrun=False))


def test_real_mode_refuses_consensus_one_line(home, tmp_path, monkeypatch):
    for loader in (_load_render_pilot, _load_h1render):
        mod = loader(monkeypatch, home)
        g2 = tmp_path / "g2x"
        _write_g2(g2, consensus=True, consensus_one_line=True)
        _assert_refuse_prov(lambda: mod.g2_guard(str(g2), provisional_dryrun=False))


def test_real_mode_refuses_consensus_bad_sha(home, tmp_path, monkeypatch):
    for loader in (_load_render_pilot, _load_h1render):
        mod = loader(monkeypatch, home)
        g2 = tmp_path / "g2y"
        _write_g2(g2, consensus=True, consensus_bad_sha=True)
        _assert_refuse_prov(lambda: mod.g2_guard(str(g2), provisional_dryrun=False))


def test_refuses_old_pass_marker(home, tmp_path, monkeypatch, capsys):
    for loader in (_load_render_pilot, _load_h1render):
        mod = loader(monkeypatch, home)
        g2 = tmp_path / "g2old"
        _write_g2(g2, v5_marker=False, old_pass_marker=True)
        _assert_refuse_g2(lambda: mod.g2_guard(str(g2), provisional_dryrun=True))
        assert _REFUSE_G2 in capsys.readouterr().out


def test_refuses_det5_code_sha_mismatch(home, tmp_path, monkeypatch):
    for loader in (_load_render_pilot, _load_h1render):
        mod = loader(monkeypatch, home)
        g2 = tmp_path / "g2code"
        _write_g2(g2, det5_sha_wrong=True)
        _assert_refuse_g2(lambda: mod.g2_guard(str(g2), provisional_dryrun=True))


def test_refuses_filter_sha_mismatch_in_record(home, tmp_path, monkeypatch):
    for loader in (_load_render_pilot, _load_h1render):
        mod = loader(monkeypatch, home)
        g2 = tmp_path / "g2filt"
        _write_g2(g2, filter_tamper=True)
        _assert_refuse_g2(lambda: mod.g2_guard(str(g2), provisional_dryrun=True))


def test_real_mode_accepts_valid_record_and_consensus(home, tmp_path, monkeypatch):
    for loader in (_load_render_pilot, _load_h1render):
        mod = loader(monkeypatch, home)
        g2 = tmp_path / "g2ok"
        _write_g2(g2, consensus=True)
        mod.g2_guard(str(g2), provisional_dryrun=False)


def test_provisional_dryrun_accepts_without_consensus(home, tmp_path, monkeypatch):
    for loader in (_load_render_pilot, _load_h1render):
        mod = loader(monkeypatch, home)
        g2 = tmp_path / "g2dry"
        _write_g2(g2, consensus=False)
        mod.g2_guard(str(g2), provisional_dryrun=True)


def test_dryrun_refuses_without_v5_marker(home, tmp_path, monkeypatch, capsys):
    rp = _load_render_pilot(monkeypatch, home)
    g2 = tmp_path / "g2"
    _write_g2(g2, v5_marker=False)
    with pytest.raises(SystemExit) as exc:
        rp.g2_guard(str(g2), provisional_dryrun=True)
    assert exc.value.code == 2
    assert "v5" in capsys.readouterr().out.lower()


def test_mismatched_nonce_refuses(home, tmp_path, monkeypatch):
    rp = _load_render_pilot(monkeypatch, home)
    g2 = tmp_path / "g2"
    _write_g2(g2, ver_nonce="other")
    with pytest.raises(SystemExit) as exc:
        rp.g2_guard(str(g2), provisional_dryrun=True)
    assert exc.value.code == 2


def test_run_g2v5_sh_no_pass_in_output_lines():
    text = (ROOT / "hub" / "run_g2v5.sh").read_text()
    for line in text.splitlines():
        s = line.split("#", 1)[0]
        if re.search(r"\b(echo|print)\b", s) and "PASS" in s:
            pytest.fail(f"PASS in output line: {line}")


def test_run_pcad_v5_refers_provisional_and_check_consensus():
    text = (ROOT / "hub" / "run_pcad_v5.sh").read_text()
    assert "G2V5_DET_VERIFY_OK_PROVISIONAL" in text
    assert "check_consensus" in text


def test_render_dryrun_writes_only_c27_dryrun(home, tmp_path, monkeypatch):
    rp = _load_render_pilot(monkeypatch, home)
    g2 = tmp_path / "g2"
    _write_g2(g2, consensus=False)
    units = tmp_path / "units.jsonl"
    units.write_text(
        json.dumps({"family_id": "1", "source_type": "open", "tables": [{"rows": [["a"]]}]}) + "\n"
    )
    tp = tmp_path / "tpa.json"
    tp.write_text(json.dumps({"PILOT": ["1"]}))
    out = tmp_path / "must_not_exist.json"
    monkeypatch.setattr(rp.pd, "read_parquet", lambda *a, **k: pd.DataFrame({"record_id": [], "family_id": []}))
    rp.run(str(units), str(tp), str(g2), str(out), 4, provisional_dryrun=True)
    assert not out.exists()
    dry = home / "c27_dryrun"
    assert dry.is_dir()
    counts_files = list(dry.glob("*/counts.json"))
    assert len(counts_files) == 1
    data = json.loads(counts_files[0].read_text())
    assert data.get("mode") == "PROVISIONAL_DRYRUN"
    assert counts_files[0].stat().st_mode & 0o777 == 0o600
    assert counts_files[0].parent.stat().st_mode & 0o777 == 0o700


def test_h1render_dryrun_no_outdir(home, tmp_path, monkeypatch):
    h1 = _load_h1render(monkeypatch, home)
    g2 = tmp_path / "g2"
    _write_g2(g2, consensus=False)
    out = tmp_path / "outdir"
    sf = tmp_path / "sf.json"
    sf.write_text(json.dumps({"families": [{"family_id": "1", "forced": "HOLD", "source_type": "open"}]}))
    tp = tmp_path / "tp.json"
    tp.write_text(json.dumps({"TRAIN": [], "PILOT": []}))
    dp = tmp_path / "dp.json"
    dp.write_text(json.dumps({"DEV": ["1"]}))
    units = tmp_path / "units.jsonl"
    units.write_text(json.dumps({"family_id": "1", "source_type": "open", "tables": [{"cols": ["c"], "rows": [["v"]]}]}) + "\n")
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: pd.DataFrame({"record_id": [], "family_id": []}))

    class FakeFh:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def read(self, *a, **k):
            return b"{}"

    class FakeZip:
        def __init__(self, *a, **k):
            pass

        def read(self, *a, **k):
            return b"{}"

        def open(self, *a, **k):
            return FakeFh()

        def namelist(self):
            return ["x"]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    monkeypatch.setattr(h1.zipfile, "ZipFile", FakeZip)
    ijson = types.ModuleType("ijson")
    ijson.items = lambda fh, path: []
    monkeypatch.setitem(sys.modules, "ijson", ijson)

    class FakePool:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, fn, it, **kw):
            return []

    monkeypatch.setattr(h1, "Pool", FakePool)
    h1.main(str(units), str(sf), str(tp), str(dp), str(g2), str(out), provisional_dryrun=True)
    assert not out.exists()
    assert (home / "c27_dryrun").is_dir()
