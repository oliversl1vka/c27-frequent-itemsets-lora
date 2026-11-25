"""D011-26: deterministic units rebuild (build_bundle det prep, rebuild_units_det, h1render_prep)."""
import collections
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "src")
SAMPLER = os.path.join(ROOT, "src", "sampler")
G2 = os.path.join(ROOT, "src", "g2")
GATE_PATH = os.path.join(SRC, "h1render", "h1render_gate.py")
PREP_PATH = os.path.join(SRC, "h1render", "h1render_prep.py")
REBUILD_PATH = os.path.join(SAMPLER, "rebuild_units_det.py")


def _install_hub_stubs():
    fam = types.ModuleType("families")
    fam.__path__ = []
    sys.modules["families"] = fam
    open_l_tables = types.ModuleType("tables")
    open_l_tables.read_table = lambda *a, **k: None
    sys.modules["families.open_l"] = types.ModuleType("open_l")
    sys.modules["families.open_l.tables"] = open_l_tables
    open_b_tables = types.ModuleType("tables")
    open_b_tables.read_text_table = lambda *a, **k: (None, None)
    open_b_tables.TEXT_EXT = set()
    open_b_tables.SKIP_NAME_PARTS = ()
    sys.modules["families.open_b"] = types.ModuleType("open_b")
    sys.modules["families.open_b.tables"] = open_b_tables
    parse_path = os.path.join(SRC, "c27", "parse.py")
    c27 = types.ModuleType("c27")
    sys.modules["c27"] = c27
    parse_mod = types.ModuleType("c27.parse")
    parse_mod.__file__ = parse_path
    parse_mod.parse_fdc_ingredients = lambda text: ([], [], None)
    parse_mod.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27.parse"] = parse_mod


def _fresh_build_bundle(monkeypatch, prep_env=None):
    for name in list(sys.modules):
        if name == "build_bundle" or name.startswith("g2_prep_det"):
            sys.modules.pop(name, None)
    monkeypatch.setenv("C27_SKIP_PARSE_PIN", "1")
    monkeypatch.setenv("C27_G2_DIR", G2)
    if prep_env is not None:
        monkeypatch.setenv("C27_PREP", prep_env)
    else:
        monkeypatch.delenv("C27_PREP", raising=False)
    _install_hub_stubs()
    if SAMPLER not in sys.path:
        sys.path.insert(0, SAMPLER)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import build_bundle as BB

    return BB


def _load_gate():
    spec = importlib.util.spec_from_file_location("h1render_gate", GATE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_rebuild():
    spec = importlib.util.spec_from_file_location("rebuild_units_det", REBUILD_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _numeric_stress_table():
    n = 35
    headers = ["m1", "m2", "m3", "kind"]
    rows = []
    for i in range(n):
        rows.append(
            (
                f"{i * 17.913 + 0.001:.12g}",
                f"{i * 31.7 + 1000:.12g}",
                f"{i * 2.11 + 50:.12g}",
                ("a", "b", "c", "d")[i % 4],
            )
        )
    return headers, rows


def test_default_prep_is_bb(monkeypatch):
    BB = _fresh_build_bundle(monkeypatch, prep_env=None)
    assert BB._prep_mode == "bb"
    assert BB._prep_fn is BB._prep_table_bb


def test_det_switch_selects_prep_table_det(monkeypatch):
    BB = _fresh_build_bundle(monkeypatch, prep_env="det")
    assert BB._prep_mode == "det"
    import g2_prep_det as DET

    assert BB._prep_fn is DET.prep_table_det
    headers, rows = _numeric_stress_table()
    s1, s2 = collections.Counter(), collections.Counter()
    out = BB.prep_table(headers, rows, s1)
    out_det = DET.prep_table_det(headers, rows, s2)
    assert out == out_det


def _subprocess_units_digest(headers, rows, hashseed):
    payload = json.dumps({"headers": headers, "rows": rows})
    code = """
import collections, hashlib, json, os, sys, types
ROOT = %r
SAMPLER = os.path.join(ROOT, "src", "sampler")
G2 = os.path.join(ROOT, "src", "g2")
data = json.loads(sys.argv[1])
os.environ["C27_SKIP_PARSE_PIN"] = "1"
os.environ["C27_PREP"] = "det"
os.environ["C27_G2_DIR"] = G2
fam = types.ModuleType("families")
fam.__path__ = []
sys.modules["families"] = fam
olt = types.ModuleType("tables")
olt.read_table = lambda *a, **k: None
sys.modules["families.open_l"] = types.ModuleType("open_l")
sys.modules["families.open_l.tables"] = olt
obt = types.ModuleType("tables")
obt.read_text_table = lambda *a, **k: (None, None)
obt.TEXT_EXT = set()
obt.SKIP_NAME_PARTS = ()
sys.modules["families.open_b"] = types.ModuleType("open_b")
sys.modules["families.open_b.tables"] = obt
parse_mod = types.ModuleType("c27.parse")
parse_mod.__file__ = os.path.join(ROOT, "src", "c27", "parse.py")
parse_mod.parse_fdc_ingredients = lambda t: ([], [], None)
parse_mod.parse_dsld_label = lambda d: ([], [], None)
sys.modules["c27"] = types.ModuleType("c27")
sys.modules["c27.parse"] = parse_mod
sys.path.insert(0, SAMPLER)
sys.path.insert(0, G2)
import build_bundle as BB
stats = collections.Counter()
out = BB.prep_table(data["headers"], [tuple(r) for r in data["rows"]], stats)
unit = {"family_id": "syn", "source_type": "open", "tables": [{"cols": out[0], "rows": out[1]}]}
line = json.dumps(unit, ensure_ascii=False, separators=(",", ":"))
print(hashlib.sha256(line.encode()).hexdigest())
""" % (
        ROOT,
    )
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = str(hashseed)
    proc = subprocess.run(
        [sys.executable, "-c", code, payload],
        capture_output=True,
        text=True,
        env=env,
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def test_det_prep_byte_identical_across_hashseeds():
    headers, rows = _numeric_stress_table()
    d0 = _subprocess_units_digest(headers, [list(r) for r in rows], 0)
    d1 = _subprocess_units_digest(headers, [list(r) for r in rows], 1)
    assert d0 == d1


def test_rebuild_refuses_frozen_and_nonempty(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    frozen = tmp_path / "c27_data" / "final" / "bundle"
    frozen.mkdir(parents=True)
    REB = _load_rebuild()
    monkeypatch.setattr(REB, "FROZEN_BUNDLE", str(frozen))
    ok, reason = REB.check_outdir(str(frozen))
    assert not ok and reason == "refuse_frozen_bundle"
    nonempty = tmp_path / "out"
    nonempty.mkdir()
    (nonempty / "x").write_text("y")
    ok, reason = REB.check_outdir(str(nonempty))
    assert not ok and reason == "refuse_nonempty"


def test_marker_units_rebuilt_ok(tmp_path, monkeypatch):
    outdir = tmp_path / "new_bundle"
    outdir.mkdir()
    units = outdir / "units.jsonl"
    line = json.dumps(
        {"family_id": "1", "source_type": "open", "tables": []},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    units.write_text(line + "\n")
    prep = tmp_path / "g2_prep_det.py"
    prep.write_text("# det prep\n")
    diff = {"n_families_frozen": 0, "n_unit_line_hash_changed": 0, "n_only_in_new": 0, "n_only_in_frozen": 0}
    REB = _load_rebuild()
    sf = tmp_path / "sf.json"
    sf.write_text('{"families":[]}')
    REB.write_units_rebuilt_marker(str(outdir), str(sf), str(prep), diff, 1, None)
    marker = outdir / "UNITS_REBUILT_DET.json"
    monkeypatch.setenv("C27_UNITS_REBUILT", str(marker))
    gate = _load_gate()
    assert gate.units_rebuilt_ok()
    units.write_text(line + "\n" + line + "\n")
    assert not gate.units_rebuilt_ok()


def test_h1render_prep_uses_prep_table_det():
    text = open(PREP_PATH).read()
    assert "G2PREP.prep_table_det" in text
    prepped_block = text.split("def prepped")[1].split("def main")[0]
    assert "BB.prep_table" not in prepped_block


def test_parse_pin_skippable_only_with_env(monkeypatch, tmp_path):
    BB = _fresh_build_bundle(monkeypatch, prep_env=None)
    monkeypatch.setenv("C27_SKIP_PARSE_PIN", "1")
    BB._assert_parse_pin()
    monkeypatch.delenv("C27_SKIP_PARSE_PIN", raising=False)
    bad = tmp_path / "not_pinned_parse.py"
    bad.write_bytes(b"not the pinned parse module")
    monkeypatch.setattr(BB._parse, "__file__", str(bad))
    with pytest.raises(AssertionError):
        BB._assert_parse_pin()


def test_rebuild_end_to_end_real_cap_and_marker(tmp_path, monkeypatch):
    """Executor review add: rebuild() with the real cap_units path (CAP shadowing bug) and a marker the gate accepts."""
    spec = importlib.util.spec_from_file_location("rebuild_units_det_e2e", REBUILD_PATH)
    R = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(R)
    frozen = tmp_path / "frozen"
    frozen.mkdir()
    (frozen / "units.jsonl").write_text(json.dumps({"family_id": "f1", "source_type": "open", "tables": []}) + "\n")
    monkeypatch.setattr(R, "FROZEN_BUNDLE", str(frozen))
    monkeypatch.setenv("C27_G2_DIR", G2)
    sf = tmp_path / "sf.json"
    sf.write_text('{"families": []}')
    out = tmp_path / "new"

    def fake_build(sfp, od):
        rows = [[str(i), "a", "b"] for i in range(5)]
        units = [{"family_id": "f1", "source_type": "open", "tables": [{"cols": ["x", "y", "z"], "rows": rows}]}]
        lines = [json.dumps(u, ensure_ascii=False, separators=(",", ":")) for u in units]
        open(os.path.join(od, "units.jsonl"), "w").write("".join(l + "\n" for l in lines))
        psha = hashlib.sha256(open(os.path.join(G2, "g2_prep_det.py"), "rb").read()).hexdigest()
        man = {"n_units": 1, "unit_sha256": {"f1": hashlib.sha256(lines[0].encode()).hexdigest()}, "prep": "det", "prep_code_sha256": psha, "stats": {}}
        json.dump(man, open(os.path.join(od, "units_manifest.json"), "w"))

    R.rebuild(str(sf), str(out), 3, run_build=fake_build)
    u = json.loads(open(out / "units.jsonl").read())
    assert len(u["tables"][0]["rows"]) == 3
    rec = json.load(open(out / "UNITS_REBUILT_DET.json"))
    assert rec["prep_code_path"].endswith("g2_prep_det.py") and rec["diff_vs_frozen"]["n_unit_line_hash_changed"] == 1
    gspec = importlib.util.spec_from_file_location("h1render_gate_e2e", GATE_PATH)
    G = importlib.util.module_from_spec(gspec)
    gspec.loader.exec_module(G)
    monkeypatch.setenv("C27_UNITS_REBUILT", str(out / "UNITS_REBUILT_DET.json"))
    assert G.units_rebuilt_ok()
    with open(out / "units.jsonl", "a") as f:
        f.write("\n")
    assert not G.units_rebuilt_ok()


def test_rebuild_subprocess_does_not_skip_parse_pin():
    src = open(REBUILD_PATH).read()
    assert "C27_SKIP_PARSE_PIN" not in src


def test_resolve_prep_code_path_no_import_cycle(monkeypatch):
    """P1 run 2026-10-30: marker step imported g2_prep_det with C27_PREP=det set -> circular import. Must not import."""
    import sys as _sys
    spec = importlib.util.spec_from_file_location("rebuild_units_det_cyc", REBUILD_PATH)
    R = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(R)
    monkeypatch.setenv("C27_G2_DIR", G2)
    monkeypatch.setenv("C27_PREP", "det")
    monkeypatch.delitem(_sys.modules, "g2_prep_det", raising=False)
    psha = hashlib.sha256(open(os.path.join(G2, "g2_prep_det.py"), "rb").read()).hexdigest()
    path = R._resolve_prep_code_path({"prep": "det", "prep_code_sha256": psha})
    assert path.endswith("g2_prep_det.py") and "g2_prep_det" not in _sys.modules
    for bad in ({"prep": "bb", "prep_code_sha256": psha}, {"prep": "det", "prep_code_sha256": "0" * 64}, {"prep": "det"}):
        with pytest.raises(SystemExit):
            R._resolve_prep_code_path(bad)
