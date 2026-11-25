"""Oversize zip metadata classification and two-phase pool behaviour (g2_det5 / g2_verify4)."""
import hashlib
import os
import sys
import types
import zipfile
from pathlib import Path
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")


def _stub_hub_imports():
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: ((), None)
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    sys.modules["build_bundle"] = bb
    parse = types.ModuleType("c27.parse")
    parse.parse_fdc_ingredients = lambda text: ([], [], None)
    parse.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse
    sig = types.ModuleType("sig")
    sig.sig = lambda h, rows: {"canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]}
    sys.modules["sig"] = sig


def _make_zip_member(tmp: Path, nbytes: int) -> Path:
    zp = tmp / "src.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
        z.writestr("member.csv", b"\x00" * nbytes)
    return zp


@pytest.fixture()
def det5():
    for name in list(sys.modules):
        if name.startswith("g2_det") or name.startswith("c27"):
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as m

    return m


@pytest.fixture()
def verify4():
    for name in list(sys.modules):
        if name.startswith("g2_verify") or name.startswith("c27"):
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_verify4 as m

    return m


def test_zip_classification_uses_metadata_only(det5, tmp_path, monkeypatch):
    det5.OVERSIZE_MEMBER_BYTES = 1024
    zp = _make_zip_member(tmp_path, 2048)
    read_calls = []

    _Orig = zipfile.ZipFile

    class _WatchingZip(_Orig):
        def read(self, name, pwd=None):
            read_calls.append(name)
            return super().read(name, pwd)

    monkeypatch.setattr(det5.zipfile, "ZipFile", _WatchingZip)
    assert det5._zip_largest_member_bytes(zp) == 2048
    pmap = {"r1": [(zp, "w1")]}
    assert det5._record_oversize("r1", pmap) is True
    assert det5._record_oversize("r1", {"r1": [(tmp_path / "plain.csv", "w1")]}) is False
    assert read_calls == []


def _fake_pool_factory(specs, phases):
    def _factory(processes, initializer=None, initargs=(), maxtasksperchild=None):
        specs.append(
            {
                "processes": processes,
                "maxtasksperchild": maxtasksperchild,
                "initargs": initargs,
                "phase": phases[0],
            }
        )
        phases.pop(0)

        class _Pool:
            def __enter__(self):
                if initializer:
                    initializer(*initargs)
                return self

            def __exit__(self, *args):
                return False

            def apply_async(self, fn, args, callback=None):
                class _AR:
                    def get(self, timeout=None):
                        out = fn(*args)
                        if callback:
                            callback(out)
                        return out

                return _AR()

            def terminate(self):
                pass

            def join(self):
                pass

        return _Pool()

    return _factory


def _stub_read_open(det5, pmap, tmp_path):
    det5.OVERSIZE_MEMBER_BYTES = 1024
    small = tmp_path / "small.zip"
    big = _make_zip_member(tmp_path, 2048)
    with zipfile.ZipFile(small, "w") as z:
        z.writestr("t.csv", b"a,b\n1,2\n")

    r_small = "open:small"
    r_big = "open:big"
    pm = {
        r_small.casefold(): [(small, "w1")],
        r_big.casefold(): [(big, "w1")],
    }

    def _paths():
        return pm

    def _read(rid, need_prim=False):
        tag = hashlib.sha256(str(rid).encode()).hexdigest()[:8]
        payload = {"rows": set(), "tabs": set(), "cols": set(), "c26": set(), "vocab": 0, "n": 1, "nprep": 0, "nread": 1}
        prim = (True, True) if need_prim else (None, None)
        return (str(rid), payload, "ok", 0.1, prim[0], prim[1])

    return _paths, _read, [r_small, r_big]


def test_det5_two_phase_order_and_limits(det5, tmp_path, monkeypatch):
    paths_fn, read_fn, orecs = _stub_read_open(det5, None, tmp_path)
    monkeypatch.setattr(det5, "paths", paths_fn)
    monkeypatch.setattr(det5, "read_open", read_fn)
    specs = []
    phases = [1, 2]
    monkeypatch.setattr(det5, "Pool", _fake_pool_factory(specs, phases))
    out = tmp_path / "out"
    out.mkdir()
    fam_of = {orecs[0]: "f1", orecs[1]: "f2"}
    hold = set()
    res = det5._pool_map_read_open(orecs, str(out), fam_of, hold)
    assert [x[0] for x in res] == orecs
    assert specs[0]["processes"] == 64 and specs[0]["phase"] == 1
    assert specs[1]["processes"] == 1 and specs[1]["maxtasksperchild"] == 1 and specs[1]["phase"] == 2
    big_init = specs[1]["initargs"]
    assert big_init[4] == det5._RECORD_LIMIT_BIG_S
    assert big_init[5] == det5._AS_LIMIT_BIG
    log = (out / "progress.log").read_text()
    assert "phase=1\n" in log and "phase=2\n" in log
    assert "oversize side=T count=1\n" in log


def test_det5_merged_matches_single_phase_stub(det5, tmp_path, monkeypatch):
    paths_fn, read_fn, orecs = _stub_read_open(det5, None, tmp_path)
    monkeypatch.setattr(det5, "paths", paths_fn)
    monkeypatch.setattr(det5, "read_open", read_fn)
    det5.OVERSIZE_MEMBER_BYTES = 10 ** 12
    specs = []
    phases = [1]
    monkeypatch.setattr(det5, "Pool", _fake_pool_factory(specs, phases))
    out = tmp_path / "out2"
    out.mkdir()
    fam_of = {r: "f" for r in orecs}
    merged = det5._pool_map_read_open(orecs, str(out), fam_of, set())
    direct = [read_fn(r, False) for r in orecs]
    assert merged == direct


def test_det5_phase2_timeout_fail_closed(det5, tmp_path, monkeypatch):
    paths_fn, _read, orecs = _stub_read_open(det5, None, tmp_path)
    monkeypatch.setattr(det5, "paths", paths_fn)
    big_rid = orecs[1]

    def _read(rid, need_prim=False):
        if rid == big_rid:
            raise TimeoutError("phase2 wall")
        return _read.__wrapped__(rid, need_prim)

    base = lambda rid, need_prim=False: (
        str(rid),
        {"rows": set(), "tabs": set(), "cols": set(), "c26": set(), "vocab": 0, "n": 0, "nprep": 0, "nread": 0},
        "ok",
        0.0,
        None,
        None,
    )
    _read.__wrapped__ = base
    monkeypatch.setattr(det5, "read_open", _read)
    specs = []
    phases = [1, 2]
    monkeypatch.setattr(det5, "Pool", _fake_pool_factory(specs, phases))
    out = tmp_path / "out3"
    out.mkdir()
    with pytest.raises(TimeoutError):
        det5._pool_map_read_open(orecs, str(out), {r: "f" for r in orecs}, set())


def test_verify4_oversize_helpers(verify4, tmp_path, monkeypatch):
    verify4.OVERSIZE_MEMBER_BYTES = 512
    zp = _make_zip_member(tmp_path, 1024)
    pm = {str("x").casefold(): {(str(zp), "w1")}}
    assert verify4._record_oversize("x", pm) is True
