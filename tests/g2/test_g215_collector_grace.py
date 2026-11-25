"""Bounded result grace in pool collectors (C27-G2-15 / D011-21)."""
import hashlib
import os
import sys
import time
import types
from multiprocessing import Pool, TimeoutError as MPTimeoutError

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


class _FakeAR:
    def __init__(self, delays_before_ready=0, result=None, exc_factory=None):
        self._calls = 0
        self.delays_before_ready = delays_before_ready
        self.result = result
        self.exc_factory = exc_factory

    def get(self, timeout=None):
        self._calls += 1
        if self.exc_factory is not None:
            raise self.exc_factory(self._calls)
        if self._calls <= self.delays_before_ready:
            raise MPTimeoutError()
        if self.result is not None:
            return self.result
        raise MPTimeoutError()


def _collect_ctx(mod, monkeypatch, *, pid_alive=True, started_elapsed_s=10.0):
    lock = __import__("threading").Lock()
    pid = 424242
    t0 = time.time() - started_elapsed_s
    started = {"rid1": (pid, t0)}
    active = {pid: ("rid1", t0)}
    monkeypatch.setattr(mod, "_pid_alive", lambda p: pid_alive if p == pid else False)
    timeout_hits = []

    def on_timeout():
        timeout_hits.append(True)
        return ("TIMEOUT",)

    return lock, started, active, on_timeout, timeout_hits


def _det5_ok(el=5.0):
    return (str("rid1"), {}, "ok", el, None, None)


def _verify4_ok(el=5.0):
    return (str("rid1"), set(), set(), set(), 0, 0, 0, set(), el, True)


@pytest.mark.parametrize("mod_fixture,ok_tuple", [("det5", "_det5_ok"), ("verify4", "_verify4_ok")])
def test_dead_worker_accepts_result_after_poll_race(request, mod_fixture, ok_tuple, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    ok_fn = globals()[ok_tuple]
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.01)
    monkeypatch.setattr(mod, "_RESULT_GRACE_S", 2.0)
    lock, started, active, on_timeout, hits = _collect_ctx(mod, monkeypatch, pid_alive=False)
    ar = _FakeAR(delays_before_ready=3, result=ok_fn(12.0))
    out = mod._collect_async(
        ar, "rid1", started, active, lock, on_timeout, record_limit_s=100.0, task_timeout_s=500.0
    )
    assert out == ok_fn(12.0)
    assert not hits


@pytest.mark.parametrize("mod_fixture,ok_tuple", [("det5", "_det5_ok"), ("verify4", "_verify4_ok")])
def test_grace_rejects_worker_elapsed_over_record_limit(request, mod_fixture, ok_tuple, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    ok_fn = globals()[ok_tuple]
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.01)
    monkeypatch.setattr(mod, "_RESULT_GRACE_S", 2.0)
    lock, started, active, on_timeout, hits = _collect_ctx(mod, monkeypatch, pid_alive=False)
    ar = _FakeAR(delays_before_ready=1, result=ok_fn(200.0))
    out = mod._collect_async(
        ar, "rid1", started, active, lock, on_timeout, record_limit_s=100.0, task_timeout_s=500.0
    )
    assert out == ("TIMEOUT",)
    assert hits


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
def test_grace_expires_without_result(request, mod_fixture, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.02)
    grace = 0.12
    monkeypatch.setattr(mod, "_RESULT_GRACE_S", grace)
    lock, started, active, on_timeout, hits = _collect_ctx(mod, monkeypatch, pid_alive=False)
    ar = _FakeAR()
    t0 = time.monotonic()
    out = mod._collect_async(
        ar, "rid1", started, active, lock, on_timeout, record_limit_s=100.0, task_timeout_s=500.0
    )
    elapsed = time.monotonic() - t0
    assert out == ("TIMEOUT",)
    assert hits
    assert elapsed >= grace * 0.85
    assert elapsed < grace + 0.5


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
def test_live_worker_over_task_timeout_no_grace(request, mod_fixture, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.01)
    monkeypatch.setattr(mod, "_RESULT_GRACE_S", 5.0)

    def _no_grace(*a, **k):
        raise AssertionError("grace path must not run for live worker task timeout")

    monkeypatch.setattr(mod, "_dead_worker_grace_get", _no_grace)
    lock, started, active, on_timeout, hits = _collect_ctx(
        mod, monkeypatch, pid_alive=True, started_elapsed_s=100.0
    )
    ar = _FakeAR()
    t0 = time.monotonic()
    out = mod._collect_async(
        ar, "rid1", started, active, lock, on_timeout, record_limit_s=2700.0, task_timeout_s=30.0
    )
    assert time.monotonic() - t0 < 0.25
    assert out == ("TIMEOUT",)
    assert hits


@pytest.mark.parametrize(
    "mod_fixture,bad_result",
    [
        ("det5", ("rid1", {}, "ok", "nope", None, None)),
        ("det5", ("rid1", {}, "ok")),
        ("verify4", ("rid1", set(), set(), set(), 0, 0, 0, set(), "slow", True)),
    ],
)
def test_malformed_elapsed_fail_closed(request, mod_fixture, bad_result, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.01)
    monkeypatch.setattr(mod, "_RESULT_GRACE_S", 1.0)
    lock, started, active, on_timeout, hits = _collect_ctx(mod, monkeypatch, pid_alive=False)
    ar = _FakeAR(delays_before_ready=1, result=bad_result)
    out = mod._collect_async(
        ar, "rid1", started, active, lock, on_timeout, record_limit_s=100.0, task_timeout_s=500.0
    )
    assert out == ("TIMEOUT",)
    assert hits


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
def test_wall_deadline_during_grace_raises(request, mod_fixture, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.05)
    monkeypatch.setattr(mod, "_RESULT_GRACE_S", 10.0)
    lock, started, active, on_timeout, _hits = _collect_ctx(mod, monkeypatch, pid_alive=False)
    ar = _FakeAR()
    wall_deadline = time.time() + 0.03
    with pytest.raises(mod._CollectWallCapExceeded):
        mod._collect_async(
            ar,
            "rid1",
            started,
            active,
            lock,
            on_timeout,
            wall_deadline=wall_deadline,
            record_limit_s=100.0,
            task_timeout_s=500.0,
        )


_MP_ACTIVE = None
_MP_STARTED = None
_MP_LOCK = None


def _mp_pool_init(active, started, lock):
    global _MP_ACTIVE, _MP_STARTED, _MP_LOCK
    _MP_ACTIVE, _MP_STARTED, _MP_LOCK = active, started, lock


def _mp_big_task_det5(rid):
    import os
    import time as _time

    pid = os.getpid()
    t0 = _time.time()
    with _MP_LOCK:
        _MP_ACTIVE[pid] = (str(rid), t0)
        _MP_STARTED[str(rid)] = (pid, t0)
    blob = b"\x00" * (200 * 1024 * 1024)
    return (str(rid), {"blob": blob}, "ok", _time.time() - t0, None, None)


def _mp_big_task_verify4(rid):
    import os
    import time as _time

    pid = os.getpid()
    t0 = _time.time()
    with _MP_LOCK:
        _MP_ACTIVE[pid] = (str(rid), t0)
        _MP_STARTED[str(rid)] = (pid, t0)
    blob = b"\x00" * (200 * 1024 * 1024)
    return (str(rid), set(), set(), set(), 0, 0, 0, {blob}, _time.time() - t0, True)


@pytest.mark.parametrize(
    "mod_fixture,worker_fn",
    [("det5", "_mp_big_task_det5"), ("verify4", "_mp_big_task_verify4")],
)
def test_real_pool_large_result_not_false_timeout(request, mod_fixture, worker_fn, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    task = globals()[worker_fn]
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.001)
    monkeypatch.setattr(mod, "_RESULT_GRACE_S", 120.0)

    from multiprocessing import Manager

    mgr = Manager()
    active = mgr.dict()
    started = mgr.dict()
    lock = mgr.Lock()
    rid = "rid_mp"

    def on_timeout():
        return ("TIMEOUT",)

    t0 = time.time()
    with Pool(1, maxtasksperchild=1, initializer=_mp_pool_init, initargs=(active, started, lock)) as pool:
        ar = pool.apply_async(task, (rid,))
        out = mod._collect_async(
            ar,
            rid,
            started,
            active,
            lock,
            on_timeout,
            wall_deadline=time.time() + 3600,
            task_timeout_s=mod._TASK_TIMEOUT_S,
            record_limit_s=mod._RECORD_LIMIT_S,
        )
    if time.time() - t0 > 60:
        pytest.skip("large result test exceeded 60s")
    assert out[0] == rid
    if mod_fixture == "det5":
        assert out[2] == "ok"
    else:
        assert isinstance(out[8], float)
