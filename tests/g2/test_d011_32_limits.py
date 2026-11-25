"""D011-32: oversize-only limits, phase-2 pool 1, serial phase-2 collect wall cap."""
import hashlib
import inspect
import os
import sys
import time
import types
import zipfile
from pathlib import Path

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
GI_B = 1024 ** 3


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


@pytest.fixture()
def prescan():
    for name in list(sys.modules):
        if name.startswith("g2_") or name.startswith("c27"):
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_prescan as m

    return m


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
def test_big_constants_and_phase1_unchanged(request, mod_fixture):
    mod = request.getfixturevalue(mod_fixture)
    assert mod._RECORD_LIMIT_BIG_S == 8 * 3600
    assert mod._AS_LIMIT_BIG == 384 * GI_B
    assert mod._TASK_TIMEOUT_BIG_S == mod._RECORD_LIMIT_BIG_S + mod._WATCH_GRACE_S + 60
    assert mod._RECORD_LIMIT_S == 2700
    assert mod._AS_LIMIT == 48 * GI_B
    assert mod._COLLECT_WALL_CAP_S == 8 * 3600
    assert mod._NOT_STARTED_LIMIT_S == 900
    assert mod._TASK_TIMEOUT_S == mod._RECORD_LIMIT_S + mod._WATCH_GRACE_S + 60


def test_det5_phase2_workers_one(det5):
    assert det5.PHASE2_WORKERS == 1


def test_verify4_phase2_pool_one(verify4):
    assert verify4._V_PHASE2_POOL == 1


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
def test_phase2_wall_cap_helper(request, mod_fixture):
    mod = request.getfixturevalue(mod_fixture)
    per = mod._TASK_TIMEOUT_BIG_S + mod._RESULT_GRACE_S
    assert mod._phase2_wall_cap_s(1) == max(mod._COLLECT_WALL_CAP_S, per)
    assert mod._phase2_wall_cap_s(6) == 6 * per


class _FakePool:
    def terminate(self):
        pass

    def join(self):
        pass


class _SeqAR:
    def __init__(self, results):
        self._results = list(results)

    def get(self, timeout=None):
        if not self._results:
            raise AssertionError("unexpected get")
        return self._results.pop(0)


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
def test_collect_pool_asyncs_wall_cap_kwarg(request, mod_fixture, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    sig = inspect.signature(mod._collect_pool_asyncs)
    assert sig.parameters["wall_cap_s"].default is None
    lock = __import__("threading").Lock()
    started = {}
    active = {}
    hits = []

    def on_timeout(rid):
        hits.append(rid)
        return ("TIMEOUT", rid)

    wall_t0 = 1000.0
    tvals = [1005.0, 1005.0, 1005.0, 1005.0, 1005.0]

    def _t1():
        return tvals.pop(0) if tvals else 1005.0

    monkeypatch.setattr(mod.time, "time", _t1)
    monkeypatch.setattr(mod, "_COLLECT_WALL_CAP_S", 1)
    asyncs = [("r1", _SeqAR(["ok1"])), ("r2", _SeqAR(["ok2"]))]
    out = mod._collect_pool_asyncs(
        _FakePool(),
        asyncs,
        started,
        active,
        lock,
        on_timeout,
        wall_t0=wall_t0,
        wall_cap_s=3600.0,
    )
    assert out == ["ok1", "ok2"]
    assert not hits

    hits.clear()
    tvals2 = [1005.0, 1005.0, 1005.0]

    def _t2():
        return tvals2.pop(0) if tvals2 else 1005.0

    monkeypatch.setattr(mod.time, "time", _t2)
    asyncs2 = [("a", _SeqAR(["x"])), ("b", _SeqAR(["y"]))]
    out2 = mod._collect_pool_asyncs(
        _FakePool(),
        asyncs2,
        started,
        active,
        lock,
        on_timeout,
        wall_t0=wall_t0,
    )
    assert out2 == [("TIMEOUT", "a"), ("TIMEOUT", "b")]
    assert hits == ["a", "b"]


def _make_zip_member(tmp: Path, nbytes: int) -> Path:
    zp = tmp / "src.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
        z.writestr("member.csv", b"\x00" * nbytes)
    return zp


def _fake_pool_factory(specs, phases, collect_calls):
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


@pytest.mark.parametrize(
    "mod_fixture,pool_fn,read_attr",
    [
        ("det5", "_pool_map_read_open", "read_open"),
        ("verify4", "_pool_scan", "scan"),
    ],
)
def test_phase2_pool_one_and_wall_cap_passed(request, mod_fixture, pool_fn, read_attr, tmp_path, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    mod.OVERSIZE_MEMBER_BYTES = 1024
    big = _make_zip_member(tmp_path, 2048)
    small = tmp_path / "small.zip"
    with zipfile.ZipFile(small, "w") as z:
        z.writestr("t.csv", b"a,b\n1,2\n")
    n_big = 6
    orecs = [f"open:small_{i}" for i in range(3)] + [f"open:big_{i}" for i in range(n_big)]
    pm = {}
    for r in orecs[:3]:
        pm[r.casefold()] = [(small, "w1")] if mod_fixture == "det5" else {(str(small), "w1")}
    for r in orecs[3:]:
        pm[r.casefold()] = [(big, "w1")] if mod_fixture == "det5" else {(str(big), "w1")}

    if mod_fixture == "det5":

        def _paths():
            return pm

        monkeypatch.setattr(mod, "paths", _paths)

        def _read(rid, need_prim=False):
            payload = {"rows": set(), "tabs": set(), "cols": set(), "c26": set(), "vocab": 0, "n": 1, "nprep": 0, "nread": 1}
            prim = (True, True) if need_prim else (None, None)
            return (str(rid), payload, "ok", 0.1, prim[0], prim[1])

        monkeypatch.setattr(mod, "read_open", _read)
        out_dir = tmp_path / "out_det"
        out_dir.mkdir()
        fam_of = {r: "f" for r in orecs}
        hold = set()
        pool_runner = lambda o, d, f, h: mod._pool_map_read_open(o, str(d), f, h)
        run_args = (orecs, out_dir, fam_of, hold)
    else:

        def _pmap():
            return pm

        monkeypatch.setattr(mod, "pmap", _pmap)

        def _scan(rid, need_prim=False):
            return (str(rid), set(), set(), set(), 0, 0, 0, set(), 0.1, True, 0, 0, 0)

        monkeypatch.setattr(mod, "scan", _scan)
        out_dir = tmp_path / "rd_v4"
        out_dir.mkdir()
        fam_of = {r: "f" for r in orecs}
        hold = set()
        pool_runner = lambda o, d, f, h: mod._pool_scan(o, str(d), f, h)
        run_args = (orecs, out_dir, fam_of, hold)

    specs = []
    phases = [1, 2]
    collect_calls = []

    real_collect = mod._collect_pool_asyncs

    def _spy_collect(*args, **kwargs):
        collect_calls.append(dict(kwargs))
        return real_collect(*args, **kwargs)

    monkeypatch.setattr(mod, "Pool", _fake_pool_factory(specs, phases, collect_calls))
    monkeypatch.setattr(mod, "_collect_pool_asyncs", _spy_collect)
    pool_runner(*run_args)
    assert specs[1]["processes"] == 1
    phase2_calls = [c for c in collect_calls if c.get("task_timeout_s") == mod._TASK_TIMEOUT_BIG_S]
    assert len(phase2_calls) == 1
    assert phase2_calls[0]["wall_cap_s"] == mod._phase2_wall_cap_s(n_big)


def test_prescan_big_pool_size_one_when_budget_disabled(prescan):
    src = inspect.getsource(prescan.run_prescan_engine)
    assert "big_pool_n = min(8, len(big_tasks)) if g2_budget.enabled() else 1" in src


def test_engines_do_not_cross_import():
    det5_src = (Path(G2) / "g2_det5.py").read_text()
    verify4_src = (Path(G2) / "g2_verify4.py").read_text()
    assert "g2_verify4" not in det5_src
    assert "g2_det5" not in verify4_src
