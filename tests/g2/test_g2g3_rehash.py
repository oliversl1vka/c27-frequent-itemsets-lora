"""Tests for g2g3_rehash (synthetic bundles only)."""
from __future__ import annotations

import copy
import gzip
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRODUCER_PATH = ROOT / "src" / "g2" / "g2g3_train_hashes.py"
REHASH_PATH = ROOT / "src" / "g2" / "g2g3_rehash.py"


def _real_c27_pkg():
    m = sys.modules.get("c27")
    if m is not None and not hasattr(m, "__path__"):
        for k in [k for k in sys.modules if k == "c27" or k.startswith("c27.")]:
            del sys.modules[k]
    src = str(ROOT / "src")
    if src in sys.path:
        sys.path.remove(src)
    sys.path.insert(0, src)


def _load_modules():
    _real_c27_pkg()
    g2 = ROOT / "src" / "g2"
    if str(g2) not in sys.path:
        sys.path.insert(0, str(g2))
    for name, path in (("g2g3_train_hashes", PRODUCER_PATH), ("g2g3_rehash", REHASH_PATH)):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules["g2g3_train_hashes"], sys.modules["g2g3_rehash"]


def _open_unit(seed: int, fid: str):
    _real_c27_pkg()
    from c27.gen import make_case

    c = make_case(seed, surface="attribute")
    cols = c["columns"]
    table = c["table"]
    return {
        "family_id": fid,
        "source_type": "open",
        "tables": [{"cols": cols, "rows": [[row[col] for col in cols] for row in table]}],
    }


def _write_units(path: Path, units: list) -> str:
    lines = [json.dumps(u, ensure_ascii=False, separators=(",", ":")) for u in units]
    path.write_text("\n".join(lines) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stub_env(tmp_path, monkeypatch, prod, units, *, families, train_pilot, product_map=None):
    units_path = tmp_path / "units.jsonl"
    units_sha = _write_units(units_path, units)
    sf = tmp_path / "split.json"
    sf.write_text(json.dumps({"families": families}, sort_keys=True))
    tp = tmp_path / "tp.json"
    tp.write_text(json.dumps(train_pilot, sort_keys=True))
    g2 = tmp_path / "g2"
    g2.mkdir()
    filt = {"nonce": "n1", "key_version": "g2v5", "drop_products": [], "drop_open_families": []}
    (g2 / "trainside_filter.json").write_text(json.dumps(filt))
    record = {"kind": "G2V5_DET_VERIFY_OK_PROVISIONAL", "nonce": "n1", "input_sha256": {"units.jsonl": units_sha}}
    (g2 / "G2V5_DET_VERIFY_OK_PROVISIONAL").write_text("n1\n" + json.dumps(record, sort_keys=True) + "\n")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    rec_path = bundle / "UNITS_REBUILT_DET.json"
    rec_path.write_text(json.dumps({"kind": "UNITS_REBUILT_DET", "units_sha256": units_sha}, sort_keys=True))
    monkeypatch.setenv("C27_UNITS_REBUILT", str(rec_path))
    fsha = hashlib.sha256((g2 / "trainside_filter.json").read_bytes()).hexdigest()

    def _g2_check(_g2):
        return filt, fsha, record

    monkeypatch.setattr(prod, "g2_check", _g2_check)
    if product_map is not None:
        monkeypatch.setattr(prod, "product_record_ids", lambda _fids: product_map)

    def gtins(_x):
        return []

    def gkey(g):
        return hashlib.sha256(g.encode()).digest()[:16]

    monkeypatch.setattr(prod, "_det5_fns", lambda: (gkey, gtins, lambda _c, _f: set()))
    monkeypatch.setattr(
        prod,
        "raw_products",
        lambda need: {r: {"cap": [], "full": [], "gtin_raw": None} for r in need},
    )
    out = tmp_path / "train.jsonl.gz"
    return str(units_path), str(sf), str(tp), str(g2), str(out), units_sha


@pytest.fixture(scope="module")
def modules():
    return _load_modules()


@pytest.fixture
def prod(modules):
    return modules[0]


@pytest.fixture
def rehash(modules):
    return modules[1]


def test_select_rehash_deterministic(rehash):
    fks = [f"{i:032x}" for i in range(50)]
    plain = "abc"
    a = rehash.select_rehash_families(plain, fks)
    b = rehash.select_rehash_families(plain, fks)
    assert a == b
    assert len(a) >= min(10, len(fks))


def test_rehash_pass(prod, rehash, tmp_path, monkeypatch):
    units = [_open_unit(3, "open-r")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "open-r", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["open-r"], "PILOT": []},
    )
    units_p, sf, tp, g2, out, _ = paths
    prod.run(units_p, sf, tp, g2, out, "a" * 40)
    report_path = tmp_path / "rehash.json"
    report = rehash.run_rehash(out, units_p, sf, tp, g2, str(report_path))
    assert report["pass"] is True


def test_rehash_fails_on_tamper(prod, rehash, tmp_path, monkeypatch):
    units = [_open_unit(4, "open-t")]
    paths = _stub_env(
        tmp_path,
        monkeypatch,
        prod,
        units,
        families=[{"family_id": "open-t", "forced": "TRAIN"}],
        train_pilot={"TRAIN": ["open-t"], "PILOT": []},
    )
    units_p, sf, tp, g2, out, _ = paths
    prod.run(units_p, sf, tp, g2, out, "b" * 40)
    lines = []
    footer = None
    with gzip.open(out, "rt", encoding="utf-8") as gz:
        for line in gz:
            obj = json.loads(line)
            if obj.get("t") == "case":
                obj["ch"] = "0" * 64
            if obj.get("t") == "footer":
                footer = copy.deepcopy(obj)
                continue
            lines.append(obj)
    assert footer is not None
    n_body = len(lines)
    footer["n_lines"] = n_body
    lines.append(footer)
    import io

    tampered = tmp_path / "tampered.jsonl.gz"
    payload = b"".join((json.dumps(o, sort_keys=True, separators=(",", ":")) + "\n").encode() for o in lines)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(payload)
    tampered.write_bytes(buf.getvalue())
    dropped = prod._dropped_sidecar_path(str(out))
    report_path = tmp_path / "rehash_fail.json"
    report = rehash.run_rehash(str(tampered), units_p, sf, tp, g2, str(report_path), dropped_path=dropped)
    assert report["pass"] is False
    assert report["mismatch_a"] > 0


def _units_train_env(prod, tmp_path, monkeypatch):
    units = [_open_unit(3, "open-r")]
    paths = _stub_env(
        tmp_path, monkeypatch, prod, units,
        families=[{"family_id": "open-r", "forced": "TRAIN"}, {"family_id": "G", "forced": "TRAIN", "source_type": "open"}],
        train_pilot={"TRAIN": ["open-r"], "PILOT": []},
    )
    ut_dir = tmp_path / "ut"
    ut_dir.mkdir()
    ut = []
    for i, seed in enumerate((7, 11)):
        u = _open_unit(seed, f"G#b{i:016x}#open")
        u.update({"parent_family_id": "G", "cap_group": f"G#b{i:016x}", "unit_kind": "giant_brand"})
        ut.append(u)
    ut_path = ut_dir / "units_train.jsonl"
    ut_sha = _write_units(ut_path, ut)
    det = {"kind": "UNITS_TRAIN_DET", "units_train_sha256": ut_sha, "giant_family_id": "G"}
    (ut_dir / "UNITS_TRAIN_DET.json").write_text(json.dumps(det))
    chk = tmp_path / "chk.json"
    chk.write_text(json.dumps({"pass": True}))
    monkeypatch.setattr(prod.train_render, "_validate_units_train_chain", lambda *_a: (det, {"pass": True}, ut_sha, set()))
    monkeypatch.setattr(prod.train_render, "train_member_counts", lambda fids: {f: 0 for f in fids})
    return paths, str(ut_path), str(chk)


def test_rehash_pass_with_units_train(prod, rehash, tmp_path, monkeypatch):
    (units_p, sf, tp, g2, out, _), ut, chk = _units_train_env(prod, tmp_path, monkeypatch)
    prod.run(units_p, sf, tp, g2, out, "a" * 40, units_train_path=ut, units_train_check_path=chk)
    rp = tmp_path / "rehash.json"
    report = rehash.run_rehash(out, units_p, sf, tp, g2, str(rp), units_train_path=ut, units_train_check_path=chk)
    assert report["n_units_train_reproduced"] == 2
    header, _f, cases = rehash.read_bundle(out)
    assert header.get("units_train_sha256")
    from g2g3_canon import family_key
    assert any(c["fk"] == family_key("G") for c in cases)
    assert report["pass"] is True


def test_rehash_refuses_without_units_train_when_bundle_has_it(prod, rehash, tmp_path, monkeypatch):
    (units_p, sf, tp, g2, out, _), ut, chk = _units_train_env(prod, tmp_path, monkeypatch)
    prod.run(units_p, sf, tp, g2, out, "a" * 40, units_train_path=ut, units_train_check_path=chk)
    with pytest.raises(SystemExit):
        rehash.run_rehash(out, units_p, sf, tp, g2, str(tmp_path / "r.json"))


def _rewrite_bundle(src, dst, mutate):
    import io
    lines, footer = [], None
    with gzip.open(src, "rt", encoding="utf-8") as gz:
        for line in gz:
            obj = json.loads(line)
            if obj.get("t") == "footer":
                footer = copy.deepcopy(obj)
                continue
            lines.append(obj)
    lines = mutate(lines)
    footer["n_lines"] = len(lines)
    lines.append(footer)
    payload = b"".join((json.dumps(o, sort_keys=True, separators=(",", ":")) + "\n").encode() for o in lines)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(payload)
    Path(dst).write_bytes(buf.getvalue())


def test_d043_giant_forced_and_counts(prod, rehash, tmp_path, monkeypatch):
    (units_p, sf, tp, g2, out, _), ut, chk = _units_train_env(prod, tmp_path, monkeypatch)
    prod.run(units_p, sf, tp, g2, out, "a" * 40, units_train_path=ut, units_train_check_path=chk)
    monkeypatch.setattr(rehash, "select_rehash_families", lambda plain, fks: [])  # giant must still be selected
    r = rehash.run_rehash(out, units_p, sf, tp, g2, str(tmp_path / "r.json"), units_train_path=ut, units_train_check_path=chk)
    assert r["units_train_giant_forced"] is True
    assert r["n_units_train_giant_lines"] == 2 == r["n_units_train_reproduced"]
    assert r["n_giant_bundle_cases"] > 0 and r["n_giant_bundle_cases"] == r["n_giant_repro_cases"]
    assert r["pass"] is True


@pytest.mark.parametrize("mode", ["flip", "delete"])
def test_d043_giant_tamper_fails(prod, rehash, tmp_path, monkeypatch, mode):
    (units_p, sf, tp, g2, out, _), ut, chk = _units_train_env(prod, tmp_path, monkeypatch)
    prod.run(units_p, sf, tp, g2, out, "a" * 40, units_train_path=ut, units_train_check_path=chk)
    from g2g3_canon import family_key
    gfk = family_key("G")

    def mutate(lines):
        idx = [i for i, o in enumerate(lines) if o.get("t") == "case" and o.get("fk") == gfk]
        assert idx
        if mode == "flip":
            lines[idx[0]]["ch"] = "0" * 64
        else:
            del lines[idx[0]]
        return lines

    bad = tmp_path / "bad.jsonl.gz"
    _rewrite_bundle(out, bad, mutate)
    r = rehash.run_rehash(str(bad), units_p, sf, tp, g2, str(tmp_path / "r.json"),
                          dropped_path=prod._dropped_sidecar_path(out), units_train_path=ut, units_train_check_path=chk)
    assert r["pass"] is False


def test_d043_det_sha_bound_to_header(prod, rehash, tmp_path, monkeypatch):
    (units_p, sf, tp, g2, out, _), ut, chk = _units_train_env(prod, tmp_path, monkeypatch)
    prod.run(units_p, sf, tp, g2, out, "a" * 40, units_train_path=ut, units_train_check_path=chk)
    det_p = Path(ut).parent / "UNITS_TRAIN_DET.json"
    det_p.write_text(det_p.read_text() + " ")
    with pytest.raises(SystemExit):
        rehash.run_rehash(out, units_p, sf, tp, g2, str(tmp_path / "r.json"), units_train_path=ut, units_train_check_path=chk)


def test_d043_check_without_units_train_refuses(prod, rehash, tmp_path, monkeypatch):
    (units_p, sf, tp, g2, out, _), ut, chk = _units_train_env(prod, tmp_path, monkeypatch)
    prod.run(units_p, sf, tp, g2, out, "a" * 40)
    with pytest.raises(SystemExit):
        rehash.run_rehash(out, units_p, sf, tp, g2, str(tmp_path / "r.json"), units_train_check_path=chk)
