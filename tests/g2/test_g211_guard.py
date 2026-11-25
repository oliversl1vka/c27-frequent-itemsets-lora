"""C27-G2-11 worker fail-closed guards (alarm flag + VmPeak vs RLIMIT_AS) in det5/verify4."""
import hashlib
import os
import sys
import types
import zipfile
from pathlib import Path

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")

_SAMPLE_H = ("h1", "h2", "h3")
_SAMPLE_R = [
    ["alpha", "beta", "gamma"],
    ["one", "two", "three"],
    ["four", "five", "six"],
]


def _stub_hub_imports():
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: ((), None)
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    bb.TEXT_EXT = (".csv", ".tsv", ".txt", ".dat", ".data")
    bb.SKIP_NAME_PARTS = ("__macosx",)
    sys.modules["build_bundle"] = bb
    parse = types.ModuleType("c27.parse")
    parse.parse_fdc_ingredients = lambda text: ([], [], None)
    parse.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse
    sig = types.ModuleType("sig")
    sig.sig = lambda h, rows: {"canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]}
    sys.modules["sig"] = sig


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


def _det5_paths(det5, tmp_path, rid="open:stub"):
    p = tmp_path / "stub.bin"
    p.write_bytes(b"\x00")
    det5._P = {str(rid).casefold(): [(p, "w2")]}
    return rid


def _verify4_pmap(verify4, tmp_path, rid="open:stub"):
    p = tmp_path / "stub.bin"
    p.write_bytes(b"\x00")
    verify4._PM = {str(rid).casefold(): {(str(p), "w2")}}
    return rid


def test_alarm_handler_sets_flag(det5):
    det5._ALARM_FIRED = False
    with pytest.raises(TimeoutError):
        det5._alarm_handler(0, None)
    assert det5._ALARM_FIRED is True


_SAMPLE_CHAIN = (_SAMPLE_H, _SAMPLE_R)


def _det5_mock_seq_return(chain=_SAMPLE_CHAIN):
    return (
        chain,
        {"w2": "ok", "tbl": "ok", "fb": "ok", "tol": "skipped", "arff": "skipped", "zipm": "skipped"},
        {"w2": False, "tbl": False, "fb": False, "tol": False, "arff": False, "zipm": False},
        [],
        {"w2": None, "tbl": None, "fb": None},
        {"w2": chain, "tbl": None, "fb": None},
        [],
        None,
        None,
        None,
        True,
        0,
    )


def test_det5_swallowed_timeout_fail_closed(det5, tmp_path):
    rid = _det5_paths(det5, tmp_path)

    def _seq(pth, on_hr, hash_by_ck=None):
        try:
            det5._ALARM_FIRED = True
            raise TimeoutError("record wall-clock limit")
        except TimeoutError:
            pass
        on_hr(_SAMPLE_H, _SAMPLE_R)
        return _det5_mock_seq_return()

    det5._read_path_sequential = _seq
    out = det5.read_open(rid, False)
    assert out[2] == "timeout"
    assert out[1] is None


def test_det5_swallowed_memory_vmpeak_oom(det5, tmp_path, monkeypatch):
    rid = _det5_paths(det5, tmp_path)
    soft_b = 100 * 1024 * 1024

    def _seq(pth, on_hr, hash_by_ck=None):
        try:
            raise MemoryError()
        except MemoryError:
            pass
        on_hr(_SAMPLE_H, _SAMPLE_R)
        return _det5_mock_seq_return()

    det5._read_path_sequential = _seq
    monkeypatch.setattr(det5.resource, "getrlimit", lambda which: (soft_b, soft_b))
    monkeypatch.setattr(det5, "_vmpeak_kb", lambda: (soft_b * 9) // (10 * 1024))
    out = det5.read_open(rid, False)
    assert out[2] == "oom"
    assert out[1] is None


def test_det5_normal_stub_unchanged(det5, tmp_path):
    rid = _det5_paths(det5, tmp_path)

    def _seq(pth, on_hr, hash_by_ck=None):
        on_hr(_SAMPLE_H, _SAMPLE_R)
        return _det5_mock_seq_return()

    det5._read_path_sequential = _seq
    det5._vmpeak_over_as_threshold = lambda: False
    out = det5.read_open(rid, False)
    assert out[2] == "ok"
    assert out[1] is not None
    assert out[1]["nread"] == 1


def test_det5_reader_memoryerror_reraises(det5, tmp_path):
    p = tmp_path / "stub.bin"
    p.write_bytes(b"\x00")
    import build_bundle as BB

    def _boom(path):
        raise MemoryError()

    BB.read_w2 = _boom
    with pytest.raises(MemoryError):
        det5._read_path_sequential((p, "w2"), lambda h, r: None)


def test_det5_reader_timeouterror_reraises(det5, tmp_path):
    p = tmp_path / "stub.bin"
    p.write_bytes(b"\x00")
    import build_bundle as BB

    def _boom(path):
        raise TimeoutError("t")

    BB.read_w2 = _boom
    with pytest.raises(TimeoutError):
        det5._read_path_sequential((p, "w2"), lambda h, r: None)


def test_det5_memoryerror_from_reader_yields_oom(det5, tmp_path):
    rid = _det5_paths(det5, tmp_path)
    import build_bundle as BB

    BB.read_w2 = lambda path: (_ for _ in ()).throw(MemoryError())
    out = det5.read_open(rid, False)
    assert out[2] == "oom"


def test_verify4_swallowed_timeout_fail_closed(verify4, tmp_path):
    rid = _verify4_pmap(verify4, tmp_path)

    def _seq(pth, on_hr, ck_cache=None):
        try:
            verify4._ALARM_FIRED = True
            raise TimeoutError("record wall-clock limit")
        except TimeoutError:
            pass
        on_hr(_SAMPLE_H, _SAMPLE_R)
        return (_SAMPLE_H, _SAMPLE_R), 0, {}, []  # G2-17: 4-tuple

    verify4._read_path_sequential_v4 = _seq
    out = verify4.scan(rid, False)
    assert out[4] == 0


def test_verify4_swallowed_memory_vmpeak_fail_closed(verify4, tmp_path, monkeypatch):
    rid = _verify4_pmap(verify4, tmp_path)
    soft_b = 100 * 1024 * 1024

    def _seq(pth, on_hr, ck_cache=None):
        try:
            raise MemoryError()
        except MemoryError:
            pass
        on_hr(_SAMPLE_H, _SAMPLE_R)
        return (_SAMPLE_H, _SAMPLE_R), 0, {}, []  # G2-17: 4-tuple

    verify4._read_path_sequential_v4 = _seq
    monkeypatch.setattr(verify4.resource, "getrlimit", lambda which: (soft_b, soft_b))
    monkeypatch.setattr(verify4, "_vmpeak_kb", lambda: (soft_b * 9) // (10 * 1024))
    out = verify4.scan(rid, False)
    assert out[4] == 0


def test_verify4_normal_stub_unchanged(verify4, tmp_path):
    rid = _verify4_pmap(verify4, tmp_path)

    def _seq(pth, on_hr, ck_cache=None):
        on_hr(_SAMPLE_H, _SAMPLE_R)
        return (_SAMPLE_H, _SAMPLE_R), 0, {}, []  # G2-17: 4-tuple

    verify4._read_path_sequential_v4 = _seq
    verify4._vmpeak_over_as_threshold = lambda: False
    out = verify4.scan(rid, False)
    assert out[4] == 1
    assert out[5] == 1


def test_verify4_reader_timeouterror_reraises(verify4, tmp_path):
    p = tmp_path / "stub.bin"
    p.write_bytes(b"\x00")
    import build_bundle as BB

    BB.read_w2 = lambda path: (_ for _ in ()).throw(TimeoutError("t"))
    with pytest.raises(TimeoutError):
        verify4._read_path_sequential_v4((Path(p), "w2"), lambda h, r: None)


def _recording_pool_factory(specs):
    def _factory(processes, initializer=None, initargs=(), maxtasksperchild=None):
        specs.append({"processes": processes, "maxtasksperchild": maxtasksperchild})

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


def _two_phase_zip_paths(tmp_path, limit_bytes):
    small = tmp_path / "small.zip"
    big = tmp_path / "big.zip"
    with zipfile.ZipFile(small, "w") as z:
        z.writestr("t.csv", b"a,b\n1,2\n")
    with zipfile.ZipFile(big, "w", zipfile.ZIP_STORED) as z:
        z.writestr("member.csv", b"\x00" * (limit_bytes + 1))
    r_small = "open:small"
    r_big = "open:big"
    pm = {
        r_small.casefold(): [(small, "w1")],
        r_big.casefold(): [(big, "w1")],
    }
    return [r_small, r_big], pm


def test_det5_phase_pools_maxtasksperchild_one(det5, tmp_path, monkeypatch):
    det5.OVERSIZE_MEMBER_BYTES = 1024
    orecs, pm = _two_phase_zip_paths(tmp_path, 2048)
    monkeypatch.setattr(det5, "paths", lambda: pm)
    monkeypatch.setattr(
        det5,
        "read_open",
        lambda rid, need_prim=False: (
            str(rid),
            {"rows": set(), "tabs": set(), "cols": set(), "c26": set(), "vocab": 0, "n": 1, "nprep": 0, "nread": 1},
            "ok",
            0.0,
            None,
            None,
        ),
    )
    specs = []
    monkeypatch.setattr(det5, "Pool", _recording_pool_factory(specs))
    out = tmp_path / "out"
    out.mkdir()
    det5._pool_map_read_open(orecs, str(out), {orecs[0]: "f1", orecs[1]: "f2"}, set())
    assert len(specs) == 2
    assert all(s["maxtasksperchild"] == 1 for s in specs)


def test_verify4_phase_pools_maxtasksperchild_one(verify4, tmp_path, monkeypatch):
    verify4.OVERSIZE_MEMBER_BYTES = 1024
    orecs, pm = _two_phase_zip_paths(tmp_path, 2048)
    cf_pm = {k: set(v) for k, v in pm.items()}
    monkeypatch.setattr(verify4, "pmap", lambda: cf_pm)
    monkeypatch.setattr(
        verify4,
        "scan",
        lambda rid, in_h: (
            str(rid),
            set(),
            set(),
            set(),
            1,
            1,
            1,
            set(),
            0.0,
            True if in_h else None,
        ),
    )
    specs = []
    monkeypatch.setattr(verify4, "Pool", _recording_pool_factory(specs))
    rd = tmp_path / "run"
    rd.mkdir()
    verify4._pool_scan(orecs, str(rd), {orecs[0]: "f1", orecs[1]: "f2"}, set())
    assert len(specs) == 2
    assert all(s["maxtasksperchild"] == 1 for s in specs)
