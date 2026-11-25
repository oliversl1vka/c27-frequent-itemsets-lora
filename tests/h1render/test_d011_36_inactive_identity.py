"""D011-36: with G2 exclusion env unset, h1render modules match 134f4cd outputs on synthetic fixtures."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import types
import zipfile
from contextlib import redirect_stdout
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from test_train_render import (
    ROOT,
    FakeTokenizer,
    _clear_c27_stubs,
    _open_unit,
    _stub_run_env,
    load_train_render,
)
from test_units_rebuild_det import _install_hub_stubs

sys.path.insert(0, str(ROOT / "tests" / "pcad_h1"))
import test_guards as tg  # noqa: E402

G2 = str(ROOT / "src" / "g2")

GIT_BASE = "134f4cd"
EXCLUDE_ENV = ("C27_G2_EXCLUDE", "C27_G2_EXCLUDE_SHA256")


def sha256_dict_from_bytes(files: dict[str, bytes]) -> dict[str, str]:
    """Return {filename: sha256_hex} for evidence recording."""
    return {name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())}


def _clear_exclude_env(monkeypatch) -> None:
    for key in EXCLUDE_ENV:
        monkeypatch.delenv(key, raising=False)


def _git_show(repo_root: Path, relpath: str) -> str:
    proc = subprocess.run(
        ["git", "show", f"{GIT_BASE}:{relpath}"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def _materialize_repo_src(tmp_path: Path, *, train_render_old: bool = False, h1render_prep_old: bool = False) -> Path:
    repo = tmp_path / "repo"
    if repo.exists():
        shutil.rmtree(repo)
    shutil.copytree(ROOT / "src", repo / "src")
    if train_render_old:
        (repo / "src" / "h1render" / "train_render.py").write_text(
            _git_show(ROOT, "src/h1render/train_render.py")
        )
    if h1render_prep_old:
        (repo / "src" / "h1render" / "h1render_prep.py").write_text(
            _git_show(ROOT, "src/h1render/h1render_prep.py")
        )
    return repo


def _load_train_render_from(path: Path):
    _clear_c27_stubs()
    spec = importlib.util.spec_from_file_location("train_render_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _inactive_train_manifest_bytes(raw: bytes) -> bytes:
    """Manifest bytes comparable across pre/post exclusion when exclusion is inactive."""
    obj = json.loads(raw)
    obj.get("counts", {}).pop("excluded_families_n", None)
    obj.get("counts", {}).pop("products_purged_dsld", None)
    for k in (
        "train_family_no_unit",
        "max_cap_group_share",
        "n_cap_groups",
        "families_dropped_open_addendum",
        "trainside_family_count_note",
        "trainside_family_count_mismatch",
    ):
        obj.get("counts", {}).pop(k, None)
    obj.pop("train_render_code_sha256", None)
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _comparable_output_bytes(name: str, raw: bytes) -> bytes:
    if name.endswith(".manifest.json"):
        return _inactive_train_manifest_bytes(raw)
    return raw


def _collect_outdir_files(outdir: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(outdir.iterdir()) if p.is_file()}


def _run_train_render(tr, tmp_path: Path, monkeypatch) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    units = [_open_unit(36, "d011-36-open")]
    families = [{"family_id": "d011-36-open", "source_type": "open", "forced": "TRAIN"}]
    train_pilot = {"train": ["d011-36-open"], "pilot": []}
    units_path, sf, tp, g2, gate, out = _stub_run_env(
        tr, tmp_path, monkeypatch, units, families, train_pilot
    )
    monkeypatch.setattr(tr, "_load_tokenizer", lambda _p: FakeTokenizer())
    tr.run(
        str(units_path),
        str(sf),
        str(tp),
        str(g2),
        str(gate),
        str(out),
        "/fake",
        per_family=12,
    )
    return out


def _assert_output_identity(
    tmp_path: Path,
    old_files: dict[str, bytes],
    new_files: dict[str, bytes],
    *,
    module_label: str,
) -> dict[str, str]:
    assert set(old_files) == set(new_files), (
        f"{module_label}: output file set mismatch old={sorted(old_files)} new={sorted(new_files)}"
    )
    comparable_old = {n: _comparable_output_bytes(n, b) for n, b in old_files.items()}
    comparable_new = {n: _comparable_output_bytes(n, b) for n, b in new_files.items()}
    evidence = sha256_dict_from_bytes(comparable_old)
    for name in sorted(comparable_old):
        old_h = evidence[name]
        new_h = hashlib.sha256(comparable_new[name]).hexdigest()
        print(
            f"D011-36 inactive identity {module_label} {name} sha256={old_h}",
            flush=True,
        )
        assert old_h == new_h, f"{module_label} {name}: old sha256 {old_h} != new {new_h}"
        assert comparable_old[name] == comparable_new[name], f"{module_label} {name}: byte mismatch"
    record = tmp_path / f"d011_36_{module_label}_sha256.json"
    record.write_text(json.dumps(evidence, sort_keys=True, indent=2) + "\n")
    return evidence


def test_train_render_inactive_matches_134f4cd(tmp_path, monkeypatch):
    _clear_exclude_env(monkeypatch)
    repo_old = _materialize_repo_src(tmp_path, train_render_old=True)
    tr_old = _load_train_render_from(repo_old / "src" / "h1render" / "train_render.py")
    tr_new = load_train_render()

    old_out = _run_train_render(tr_old, tmp_path / "run_old", monkeypatch)
    new_out = _run_train_render(tr_new, tmp_path / "run_new", monkeypatch)

    evidence = _assert_output_identity(
        tmp_path,
        _collect_outdir_files(old_out),
        _collect_outdir_files(new_out),
        module_label="train_render",
    )
    assert evidence["train_render.jsonl"] == "a293b56a60bb20dca3c2f376c1939c3b9b7e9f88dcf0573f04e4b706d0d825e2"


def _prep_home_layout(home: Path) -> None:
    for rel in (
        "c27_data/fam/union/families_union_open.parquet",
        "c27_data/fam/union/families_union_dsld_fdc.parquet",
        "c27_data/fam/w2/families_w2.parquet",
    ):
        path = home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"record_id": [], "family_id": []}).to_parquet(path)
    raw = home / "c27_data" / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("placeholder.json", "{}")
    payload = buf.getvalue()
    (raw / "DSLD-full-database-JSON.zip").write_bytes(payload)
    (raw / "FoodData_Central_branded_food_json_2026-04-30.zip").write_bytes(payload)


def _write_prep_inputs(home: Path) -> tuple[Path, Path, Path, Path, Path]:
    units = home / "units.jsonl"
    unit_lines = [
        {
            "family_id": "dev-open",
            "source_type": "open",
            "tables": [{"cols": ["a"], "rows": [["b"]]}],
        },
        {
            "family_id": "train-open",
            "source_type": "open",
            "tables": [{"cols": ["c"], "rows": [["d"]]}],
        },
    ]
    units.write_text("\n".join(json.dumps(u) for u in unit_lines) + "\n")
    sf = home / "split_families.json"
    sf.write_text(
        json.dumps(
            {
                "families": [
                    {"family_id": "dev-open", "source_type": "open", "forced": None},
                    {"family_id": "train-open", "source_type": "open", "forced": "TRAIN"},
                ]
            }
        )
    )
    tp = home / "train_pilot_assigned.json"
    tp.write_text(json.dumps({"TRAIN": ["train-open"], "PILOT": []}))
    dev = home / "dev_assigned.json"
    dev.write_text(json.dumps({"DEV": ["dev-open"]}))
    g2 = home / "g2"
    g2.mkdir(exist_ok=True)
    return units, sf, tp, dev, g2


def _load_h1render_prep(path: Path, monkeypatch):
    for name in list(sys.modules):
        if name in ("h1render_prep", "g2_consensus", "g2_prep_det", "build_bundle"):
            sys.modules.pop(name, None)
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    sampler_path = str(ROOT / "src" / "sampler")
    if sampler_path not in sys.path:
        sys.path.insert(0, sampler_path)
    _install_hub_stubs()
    monkeypatch.setitem(sys.modules, "sampler", tg._stub_sampler())
    monkeypatch.setitem(sys.modules, "g2_det5", tg._stub_g2_det5())
    ijson = types.ModuleType("ijson")
    ijson.items = lambda fh, path: iter([])
    monkeypatch.setitem(sys.modules, "ijson", ijson)
    spec = importlib.util.spec_from_file_location("h1render_prep_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    filt = {"nonce": "n1", "key_version": "g2v5", "drop_products": [], "drop_open_families": []}
    det = {"nonce": "n1", "counts": {}}
    ver = {"nonce": "n1", "counts": {}}
    monkeypatch.setattr(
        mod,
        "g2_guard",
        lambda _g2, provisional_dryrun=False: (det, ver, filt, "dryrun-filter-sha"),
    )

    class _SyncPool:
        def __init__(self, _n):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def map(self, fn, args, chunksize=1):
            return [fn(arg) for arg in args]

    monkeypatch.setattr(mod, "Pool", _SyncPool)
    return mod


def _run_h1render_prep(mod, home: Path, outdir: Path) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    units, sf, tp, dev, g2 = _write_prep_inputs(home)
    counts_path = outdir / "provisional_dryrun_counts.json"

    def _capture(_script, counts):
        counts_path.write_text(json.dumps(dict(counts), sort_keys=True) + "\n")

    mod._provisional_dryrun_write = _capture
    with redirect_stdout(io.StringIO()):
        mod.main(
            str(units),
            str(sf),
            str(tp),
            str(dev),
            str(g2),
            str(outdir),
            provisional_dryrun=True,
        )
    return counts_path


def test_h1render_prep_inactive_matches_134f4cd(tmp_path, monkeypatch):
    _clear_exclude_env(monkeypatch)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    home = tmp_path / "home"
    _prep_home_layout(home)

    repo_old = _materialize_repo_src(tmp_path, h1render_prep_old=True)
    prep_old = _load_h1render_prep(repo_old / "src" / "h1render" / "h1render_prep.py", monkeypatch)
    prep_new = _load_h1render_prep(ROOT / "src" / "h1render" / "h1render_prep.py", monkeypatch)

    old_file = _run_h1render_prep(prep_old, home, tmp_path / "prep_old")
    new_file = _run_h1render_prep(prep_new, home, tmp_path / "prep_new")

    old_files = {old_file.name: old_file.read_bytes()}
    new_files = {new_file.name: new_file.read_bytes()}
    _assert_output_identity(
        tmp_path,
        old_files,
        new_files,
        module_label="h1render_prep",
    )
