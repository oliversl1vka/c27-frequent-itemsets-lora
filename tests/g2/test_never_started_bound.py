"""Never-started queue bound in pool collectors (D011-22 item 9)."""
import hashlib
import os
import sys
import threading
import time
import types
from multiprocessing import TimeoutError as MPTimeoutError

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

    m._COLLECT_STATS = {"never_started": 0}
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

    m._COLLECT_STATS = {"never_started": 0}
    return m


class _NeverStartAR:
    def get(self, timeout=None):
        raise MPTimeoutError()


class _StartThenOkAR:
    def __init__(self, started, lock, rid, start_delay, result):
        self._started = started
        self._lock = lock
        self._rid = rid
        self._start_delay = start_delay
        self._result = result
        self._t0 = time.time()

    def get(self, timeout=None):
        if str(self._rid) not in self._started:
            if time.time() - self._t0 < self._start_delay:
                raise MPTimeoutError()
            with self._lock:
                self._started[str(self._rid)] = (99999, time.time() - 0.01)
            raise MPTimeoutError()
        return self._result


class _LateResultAR:
    def __init__(self, started, lock, rid, delay, result):
        self._started = started
        self._lock = lock
        self._rid = rid
        self._delay = delay
        self._result = result
        self._t0 = time.time()
        self._ready = False

    def get(self, timeout=None):
        if not self._ready and time.time() - self._t0 >= self._delay:
            with self._lock:
                self._started[str(self._rid)] = (99999, time.time())
            self._ready = True
            return self._result
        raise MPTimeoutError()


def _det_ok():
    return ("rid1", {}, "ok", 0.1, None, None)


def _verify_ok():
    return ("rid1", set(), set(), set(), 1, 1, 0, set(), 0.1, True, 0, 0)


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
def test_never_started_times_out_and_counts(request, mod_fixture, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.05)
    mod._COLLECT_STATS = {"never_started": 0}
    lock = threading.Lock()
    started, active = {}, {}
    hits = []

    def on_timeout():
        hits.append(True)
        return ("TIMEOUT",)

    t0 = time.monotonic()
    out = mod._collect_async(
        _NeverStartAR(),
        "rid1",
        started,
        active,
        lock,
        on_timeout,
        not_started_limit_s=0.2,
        task_timeout_s=500.0,
        record_limit_s=100.0,
    )
    assert time.monotonic() - t0 < 2.0
    assert out == ("TIMEOUT",)
    assert hits
    assert mod._COLLECT_STATS["never_started"] == 1


@pytest.mark.parametrize("mod_fixture,ok_fn", [("det5", "_det_ok"), ("verify4", "_verify_ok")])
def test_starts_then_completes(request, mod_fixture, ok_fn, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    ok = globals()[ok_fn]()
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.05)
    lock = threading.Lock()
    started, active = {}, {}
    ar = _StartThenOkAR(started, lock, "rid1", 0.1, ok)
    out = mod._collect_async(
        ar,
        "rid1",
        started,
        active,
        lock,
        lambda: ("TIMEOUT",),
        not_started_limit_s=0.2,
        task_timeout_s=500.0,
        record_limit_s=100.0,
    )
    assert out == ok


@pytest.mark.parametrize("mod_fixture,ok_fn", [("det5", "_det_ok"), ("verify4", "_verify_ok")])
def test_late_result_before_never_started_limit(request, mod_fixture, ok_fn, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    ok = globals()[ok_fn]()
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.05)
    lock = threading.Lock()
    started, active = {}, {}
    ar = _LateResultAR(started, lock, "rid1", 0.08, ok)
    out = mod._collect_async(
        ar,
        "rid1",
        started,
        active,
        lock,
        lambda: ("TIMEOUT",),
        not_started_limit_s=0.2,
        task_timeout_s=500.0,
        record_limit_s=100.0,
    )
    assert out == ok


@pytest.mark.parametrize("mod_fixture", ["det5", "verify4"])
def test_wall_cap_beats_never_started(request, mod_fixture, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    monkeypatch.setattr(mod, "_TASK_POLL_S", 0.05)
    mod._COLLECT_STATS = {"never_started": 0}
    lock = threading.Lock()
    started, active = {}, {}
    wall_deadline = time.time() + 0.03
    with pytest.raises(mod._CollectWallCapExceeded):
        mod._collect_async(
            _NeverStartAR(),
            "rid1",
            started,
            active,
            lock,
            lambda: ("TIMEOUT",),
            wall_deadline=wall_deadline,
            not_started_limit_s=10.0,
            task_timeout_s=500.0,
            record_limit_s=100.0,
        )
    assert mod._COLLECT_STATS["never_started"] == 0
