"""Tests for train_render (synthetic units only; no network/GPU/real data)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TRAIN_RENDER_PATH = ROOT / "src" / "h1render" / "train_render.py"
BASE_EVAL_PATH = ROOT / "src" / "pstack" / "base_eval.py"
TRAIN_REAL_PATH = ROOT / "hub" / "train_real.py"


def _clear_c27_stubs():
    for name in list(sys.modules):
        if name == "c27" or name.startswith("c27."):
            mod = sys.modules[name]
            if name != "c27" or not getattr(mod, "__path__", None):
                sys.modules.pop(name, None)


def load_train_render():
    _clear_c27_stubs()
    spec = importlib.util.spec_from_file_location("train_render", TRAIN_RENDER_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["train_render"] = mod
    spec.loader.exec_module(mod)
    return mod


def load_base_eval():
    _clear_c27_stubs()
    spec = importlib.util.spec_from_file_location("base_eval", BASE_EVAL_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["base_eval"] = mod
    spec.loader.exec_module(mod)
    return mod


def load_train_real():
    spec = importlib.util.spec_from_file_location("train_real", TRAIN_REAL_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _open_unit(seed: int, fid: str | None = None):
    sys.path.insert(0, str(ROOT / "src"))
    from c27.gen import make_case

    c = make_case(seed, surface="attribute")
    cols = c["columns"]
    table = c["table"]
    return {
        "family_id": fid or f"open-{seed}",
        "source_type": "open",
        "tables": [{"cols": cols, "rows": [[row[col] for col in cols] for row in table]}],
    }


def _product_unit(st: str, seed: int, n: int = 8, fid: str | None = None):
    sys.path.insert(0, str(ROOT / "src"))
    from c27.gen import make_case

    c = make_case(seed, surface="transaction")
    prods = []
    for i, row in enumerate(c["rows"][:n]):
        prods.append(
            {
                "cat": "C1",
                "tx": list(row),
                "attr": {"col_a": f"v{i % 3}", "col_b": f"w{i % 4}", "col_c": f"x{i % 5}"},
            }
        )
    while len(prods) < n:
        i = len(prods)
        prods.append(
            {
                "cat": "C1",
                "tx": [f"extra{i}"],
                "attr": {"col_a": f"v{i % 3}", "col_b": f"w{i % 4}", "col_c": f"x{i % 5}"},
            }
        )
    return {"family_id": fid or f"{st}-{seed}", "source_type": st, "products": prods}


def _write_units(path: Path, units: list[dict]) -> str:
    lines = [json.dumps(u, ensure_ascii=False, separators=(",", ":")) for u in units]
    path.write_text("\n".join(lines) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_split(path: Path, families: list[dict]):
    path.write_text(json.dumps({"families": families}, sort_keys=True))


def _write_train_pilot(path: Path, train=None, pilot=None):
    path.write_text(json.dumps({"TRAIN": train or [], "PILOT": pilot or []}, sort_keys=True))


def _write_units_rebuilt(tmp_path: Path, units_path: Path, units_sha: str, monkeypatch):
    bundle = tmp_path / "bundle"
    bundle.mkdir(parents=True, exist_ok=True)
    prep = tmp_path / "prep.py"
    prep.write_text("# prep\n")
    rec_path = bundle / "UNITS_REBUILT_DET.json"
    rec = {
        "kind": "UNITS_REBUILT_DET",
        "rebuilt_after": "D011-26",
        "units_path": str(units_path),
        "prep_code_path": str(prep),
        "units_sha256": units_sha,
        "prep_code_sha256": hashlib.sha256(prep.read_bytes()).hexdigest(),
    }
    rec_path.write_text(json.dumps(rec, sort_keys=True))
    monkeypatch.setenv("C27_UNITS_REBUILT", str(rec_path))


def _write_g2_marker(g2dir: Path, units_sha: str, nonce="n1"):
    filt = {"nonce": nonce, "key_version": "g2v5", "drop_products": [], "drop_open_families": []}
    (g2dir / "trainside_filter.json").write_text(json.dumps(filt))
    record = {
        "kind": "G2V5_DET_VERIFY_OK_PROVISIONAL",
        "nonce": nonce,
        "input_sha256": {"units.jsonl": units_sha},
    }
    (g2dir / "G2V5_DET_VERIFY_OK_PROVISIONAL").write_text(
        nonce + "\n" + json.dumps(record, sort_keys=True) + "\n"
    )
    return filt


def _write_gate_pass(gate_dir: Path):
    gate_dir.mkdir(parents=True, exist_ok=True)
    body = b"H1RENDER_GATE_PASS\n{}\n"
    p = gate_dir / "H1RENDER_GATE_PASS"
    p.write_bytes(body)
    p.chmod(0o600)
    return hashlib.sha256(body).hexdigest()


class FakeTokenizer:
    def encode(self, text, add_special_tokens=False):
        return list(range(max(1, len(text) // 4)))


@pytest.fixture
def tr():
    return load_train_render()


def _stub_run_env(tr, tmp_path, monkeypatch, units, families, train_pilot, *, gate_ok=True, g2_filt=None, product_map=None):
    units_path = tmp_path / "units.jsonl"
    units_sha = _write_units(units_path, units)
    sf = tmp_path / "split_families.json"
    _write_split(sf, families)
    tp = tmp_path / "train_pilot_assigned.json"
    _write_train_pilot(tp, **train_pilot)
    g2 = tmp_path / "g2"
    g2.mkdir()
    filt = _write_g2_marker(g2, units_sha)
    if g2_filt:
        filt.update(g2_filt)
        fp = g2 / "trainside_filter.json"
        fp.write_text(json.dumps(filt))
        record = json.loads((g2 / "G2V5_DET_VERIFY_OK_PROVISIONAL").read_text().split("\n")[1])
        (g2 / "G2V5_DET_VERIFY_OK_PROVISIONAL").write_text(
            "n1\n" + json.dumps(record, sort_keys=True) + "\n"
        )
    gate = tmp_path / "gate"
    _write_gate_pass(gate)
    out = tmp_path / "out"
    _write_units_rebuilt(tmp_path, units_path, units_sha, monkeypatch)

    class GateMod:
        @staticmethod
        def require_gate(_d):
            return gate_ok

    monkeypatch.setattr(tr, "_import_h1render_gate", lambda: GateMod())
    if hasattr(tr, "plan_g2_check"):
        monkeypatch.setattr(tr, "plan_g2_check", lambda *a, **k: (True, "PLAN_G2 PASS"))
    fsha = hashlib.sha256((g2 / "trainside_filter.json").read_bytes()).hexdigest()

    def _g2_check(_g2_rundir):
        lines = (g2 / "G2V5_DET_VERIFY_OK_PROVISIONAL").read_text().splitlines()
        return filt, fsha, json.loads(lines[1])

    monkeypatch.setattr(tr, "g2_check", _g2_check)
    if product_map is not None:
        monkeypatch.setattr(tr, "product_record_ids", lambda _fids: product_map)
    monkeypatch.setattr(tr, "_load_tokenizer", lambda _p: FakeTokenizer())
    return units_path, sf, tp, g2, gate, out


def test_gate_false_never_opens_units(tr, tmp_path, monkeypatch):
    units_path = tmp_path / "missing_units.jsonl"
    opened = []
    real_open = open

    def track_open(path, *a, **k):
        if Path(path) == units_path:
            opened.append(path)
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", track_open)
    monkeypatch.setattr(
        tr,
        "_import_h1render_gate",
        lambda: type("G", (), {"require_gate": staticmethod(lambda _d: False)})(),
    )
    with pytest.raises(SystemExit) as exc:
        tr.run(
            str(units_path),
            str(tmp_path / "sf.json"),
            str(tmp_path / "tp.json"),
            str(tmp_path / "g2"),
            str(tmp_path / "gate"),
            str(tmp_path / "out"),
            "/fake",
        )
    assert exc.value.code == 2
    assert not opened


def test_plan_g2_refusal_before_units(tr, tmp_path, monkeypatch):
    units_path = tmp_path / "missing_units.jsonl"
    opened = []
    real_open = open

    def track_open(path, *a, **k):
        if Path(path) == units_path:
            opened.append(path)
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", track_open)
    monkeypatch.setattr(
        tr,
        "_import_h1render_gate",
        lambda: type("G", (), {"require_gate": staticmethod(lambda _d: True)})(),
    )
    monkeypatch.setattr(tr, "plan_g2_check", lambda *a, **k: (False, "stub"))
    with pytest.raises(SystemExit) as exc:
        tr.run(
            str(units_path),
            str(tmp_path / "sf.json"),
            str(tmp_path / "tp.json"),
            str(tmp_path / "g2"),
            str(tmp_path / "gate"),
            str(tmp_path / "out"),
            "/fake",
        )
    assert exc.value.code == 2
    assert not opened


def test_g2_guard_fails_exit_2(tr, tmp_path, monkeypatch):
    units = [_open_unit(0, "fam-open")]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": "fam-open", "source_type": "open", "forced": "TRAIN"}],
        {"train": ["fam-open"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths

    def bad_g2(_):
        print("REFUSE: G2 v5 det+verify results missing, failing, or not from the same run", flush=True)
        sys.exit(2)

    monkeypatch.setattr(tr, "g2_check", bad_g2)
    with pytest.raises(SystemExit) as exc:
        tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    assert exc.value.code == 2


def test_units_sha_mismatch_g2(tr, tmp_path, monkeypatch):
    units = [_open_unit(1, "fam-open")]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": "fam-open", "source_type": "open", "forced": "TRAIN"}],
        {"train": ["fam-open"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    marker = g2 / "G2V5_DET_VERIFY_OK_PROVISIONAL"
    lines = marker.read_text().splitlines()
    rec = json.loads(lines[1])
    rec["input_sha256"]["units.jsonl"] = "0" * 64
    marker.write_text(lines[0] + "\n" + json.dumps(rec) + "\n")
    with pytest.raises(SystemExit) as exc:
        tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    assert exc.value.code == 2


def test_units_sha_mismatch_rebuilt(tr, tmp_path, monkeypatch):
    units = [_open_unit(2, "fam-open")]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": "fam-open", "source_type": "open", "forced": "TRAIN"}],
        {"train": ["fam-open"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    rec_path = Path(os.environ["C27_UNITS_REBUILT"])
    rec = json.loads(rec_path.read_text())
    rec["units_sha256"] = "f" * 64
    rec_path.write_text(json.dumps(rec, sort_keys=True))
    with pytest.raises(SystemExit) as exc:
        tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    assert exc.value.code == 2


def test_nonempty_outdir_refused(tr, tmp_path, monkeypatch):
    units = [_open_unit(3, "fam-open")]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": "fam-open", "source_type": "open", "forced": "TRAIN"}],
        {"train": ["fam-open"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    out.mkdir()
    (out / "x").write_text("y")
    with pytest.raises(SystemExit) as exc:
        tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    assert exc.value.code == 2


def test_pilot_and_drop_open_not_rendered(tr, tmp_path, monkeypatch, capsys):
    units = [
        _open_unit(10, "train-open"),
        _open_unit(11, "pilot-open"),
        _open_unit(12, "drop-open"),
    ]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [
            {"family_id": "train-open", "source_type": "open", "forced": "TRAIN"},
            {"family_id": "pilot-open", "source_type": "open", "forced": "PILOT"},
            {"family_id": "drop-open", "source_type": "open", "forced": "TRAIN"},
        ],
        {"train": ["train-open", "drop-open"], "pilot": ["pilot-open"]},
        g2_filt={"drop_open_families": ["drop-open"]},
    )
    units_path, sf, tp, g2, gate, out = paths
    counts = tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    assert counts["families_pilot_excluded"] == 1
    assert counts["families_dropped_open"] == 1
    assert counts["families_rendered"] == 1
    rows = [ln for ln in (out / "train_render.jsonl").read_text().strip().split("\n") if ln]
    assert len(rows) >= 1
    capsys.readouterr()
    assert "drop-open" not in (out / "train_render.jsonl").read_text()


def test_drop_products_removed(tr, tmp_path, monkeypatch):
    fid = "dsld-1"
    unit = _product_unit("dsld", 5, fid=fid)
    unique = "UNIQUE_DROPPED_INGREDIENT_XYZ"
    unit["products"][0]["tx"] = [unique]
    dropped_tx = [unique]
    rids = [f"dsld:r{i}" for i in range(len(unit["products"]))]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        [unit],
        [{"family_id": fid, "source_type": "dsld", "forced": "TRAIN"}],
        {"train": [fid], "pilot": []},
        g2_filt={"drop_products": [rids[0]]},
        product_map={fid: rids},
    )
    units_path, sf, tp, g2, gate, out = paths
    tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    text = (out / "train_render.jsonl").read_text()
    for item in dropped_tx:
        assert item not in text


def test_product_id_mismatch_exit_3(tr, tmp_path, monkeypatch):
    fid = "dsld-bad"
    unit = _product_unit("dsld", 7, fid=fid)
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        [unit],
        [{"family_id": fid, "source_type": "dsld", "forced": "TRAIN"}],
        {"train": [fid], "pilot": []},
        product_map={fid: ["dsld:only-one"]},
    )
    units_path, sf, tp, g2, gate, out = paths
    with pytest.raises(SystemExit) as exc:
        tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    assert exc.value.code == 3
    assert (out / "STOP.json").exists()
    assert not (out / "train_render.jsonl").exists()
    stop = json.loads((out / "STOP.json").read_text())
    assert stop["counts"]["stop_product_id_mismatch"] == 1


def test_per_family_cap_and_determinism(tr, tmp_path, monkeypatch):
    units = [_open_unit(20, "cap-open")]
    fam = [{"family_id": "cap-open", "source_type": "open", "forced": "TRAIN"}]
    paths = _stub_run_env(tr, tmp_path, monkeypatch, units, fam, {"train": ["cap-open"], "pilot": []})
    units_path, sf, tp, g2, gate, out = paths
    tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake", per_family=12)
    first = (out / "train_render.jsonl").read_bytes()
    n1 = len(first.decode().strip().split("\n"))
    assert n1 <= 12
    out2 = tmp_path / "out2"
    tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out2), "/fake", per_family=12)
    second = (out2 / "train_render.jsonl").read_bytes()
    assert first == second


def test_rows_roundtrip_and_gold_support(tr, tmp_path, monkeypatch):
    units = [_open_unit(30, "rt-open"), _product_unit("dsld", 8, fid="dsld-rt")]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [
            {"family_id": "rt-open", "source_type": "open", "forced": "TRAIN"},
            {"family_id": "dsld-rt", "source_type": "dsld", "forced": "TRAIN"},
        ],
        {"train": ["rt-open", "dsld-rt"], "pilot": []},
        product_map={"dsld-rt": [f"dsld:x{i}" for i in range(8)]},
    )
    units_path, sf, tp, g2, gate, out = paths
    tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    sys.path.insert(0, str(ROOT / "src"))
    from c27.gen import gold_json, parse_render
    from c27.miners import mine_agreed

    for line in (out / "train_render.jsonl").read_text().strip().split("\n"):
        row = json.loads(line)
        assert row["n_rows"] >= 5
        user = row["messages"][0]["content"]
        table = user.split("\n\n")[-1]
        gold = json.loads(row["messages"][1]["content"].split("\n\n")[-1])
        for item in gold["itemsets"]:
            assert item["support"] >= 3
        rt, agree, _ = mine_agreed(parse_render(table, row["surface"]), 3, 3)
        assert agree
        assert gold_json(rt) == json.dumps(gold, ensure_ascii=False, separators=(",", ":"))


def test_user_content_matches_base_eval(tr, tmp_path, monkeypatch):
    be = load_base_eval()
    units = [_open_unit(40, "prompt-open")]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": "prompt-open", "source_type": "open", "forced": "TRAIN"}],
        {"train": ["prompt-open"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    with open(out / "train_render.jsonl") as f:
        row = json.loads(f.readline())

    class TmplTok:
        def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=True, enable_thinking=True):
            return messages[0]["content"]

    user = row["messages"][0]["content"]
    table = user.split("\n\n")[-1]
    case = {"surface": row["surface"], "rendered": table}
    assert user == be.prompt_text(case, TmplTok())


def test_scratch_over_cap_dropped(tr, tmp_path, monkeypatch):
    units = [_open_unit(50, "scr-open")]
    tr_mod = load_train_render()
    paths = _stub_run_env(
        tr_mod,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": "scr-open", "source_type": "open", "forced": "TRAIN"}],
        {"train": ["scr-open"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    monkeypatch.setattr(tr_mod, "scratch_token_count", lambda _c, _t: 99999)
    counts = tr_mod.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    assert counts["scratch_over_cap"] >= 1
    assert not (out / "train_render.jsonl").read_text().strip()


def test_manifest_data_bound_to_gate(tr, tmp_path, monkeypatch):
    units = [_open_unit(60, "bind-open")]
    tr_mod = load_train_render()
    paths = _stub_run_env(
        tr_mod,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": "bind-open", "source_type": "open", "forced": "TRAIN"}],
        {"train": ["bind-open"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    tr_mod.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    train_real = load_train_real()
    jsonl = out / "train_render.jsonl"
    sha = hashlib.sha256(jsonl.read_bytes()).hexdigest()
    assert train_real.data_bound_to_gate(str(gate), str(jsonl), sha)
    with open(jsonl, "ab") as f:
        f.write(b"x")
    tampered_sha = hashlib.sha256(jsonl.read_bytes()).hexdigest()
    assert not train_real.data_bound_to_gate(str(gate), str(jsonl), tampered_sha)
    (gate / "H1RENDER_GATE_PASS").write_bytes(b"tampered\n")
    assert not train_real.data_bound_to_gate(str(gate), str(jsonl), tampered_sha)


def test_no_family_ids_in_output_or_stdout(tr, tmp_path, monkeypatch, capsys):
    fid = "secret-family-xyz"
    units = [_open_unit(70, fid)]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": fid, "source_type": "open", "forced": "TRAIN"}],
        {"train": [fid], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    out_text = (out / "train_render.jsonl").read_text()
    stdout = capsys.readouterr().out
    assert fid not in out_text
    assert fid not in stdout


def _write_train_hashes_bundle(path: Path, rs_values: list[str]) -> None:
    import gzip

    hdr = {"t": "header", "kind": "C27_TRAIN_HASHES"}
    body = [json.dumps(hdr, sort_keys=True)]
    for rs in rs_values:
        body.append(json.dumps({"t": "case", "rs": rs}, sort_keys=True))
    n = len(body)
    body.append(json.dumps({"t": "footer", "n_lines": n}, sort_keys=True))
    with gzip.open(path, "wt", encoding="utf-8") as gz:
        gz.write("\n".join(body) + "\n")


def test_cli_requires_train_hashes(tr):
    with pytest.raises(SystemExit):
        tr.main(
            [
                "u",
                "s",
                "t",
                "g2",
                "gate",
                "out",
                "--tokenizer",
                "/fake",
            ]
        )


def test_bundle_filter_skips_and_records_sha(tr, tmp_path, monkeypatch):
    units = [_open_unit(80, "bundle-open")]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [{"family_id": "bundle-open", "source_type": "open", "forced": "TRAIN"}],
        {"train": ["bundle-open"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    bundle = tmp_path / "train_hashes.jsonl.gz"
    _write_train_hashes_bundle(bundle, [])
    counts = tr.run(
        str(units_path),
        str(sf),
        str(tp),
        str(g2),
        str(gate),
        str(out),
        "/fake",
        train_hashes=str(bundle),
    )
    assert counts["rejections"].get("not_in_g2g3_bundle", 0) > 0
    man = json.loads((out / "train_render.jsonl.manifest.json").read_text())
    assert man["train_hashes_sha256"] == hashlib.sha256(bundle.read_bytes()).hexdigest()


def test_train_family_no_unit_counter_without_units_train(tr, tmp_path, monkeypatch):
    """D011-41: forced TRAIN family with no units.jsonl line is visible when --units-train absent."""
    units = [_open_unit(90, "has-unit")]
    paths = _stub_run_env(
        tr,
        tmp_path,
        monkeypatch,
        units,
        [
            {"family_id": "has-unit", "source_type": "open", "forced": "TRAIN"},
            {"family_id": "missing-forced", "source_type": "dsld", "forced": "TRAIN"},
        ],
        {"train": ["has-unit"], "pilot": []},
    )
    units_path, sf, tp, g2, gate, out = paths
    counts = tr.run(str(units_path), str(sf), str(tp), str(g2), str(gate), str(out), "/fake")
    assert counts.get("train_family_no_unit", 0) >= 1
