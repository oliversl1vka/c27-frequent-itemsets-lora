"""Phase-1 record_limit_s defaults and _worker_elapsed_within_limit (D011-22 item 2)."""
import hashlib
import inspect
import os
import sys
import types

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


def _det_ok(el):
    return ("rid", {}, "ok", el, None, None)


def _verify_ok(el):
    return ("rid", set(), set(), set(), 0, 0, 0, set(), el, True, 0, 0)


@pytest.mark.parametrize(
    "mod_fixture,ok_fn,idx",
    [("det5", "_det_ok", 3), ("verify4", "_verify_ok", 8)],
)
def test_record_limit_none_boundary(request, mod_fixture, ok_fn, idx):
    mod = request.getfixturevalue(mod_fixture)
    ok = globals()[ok_fn]
    lim = mod._RECORD_LIMIT_S
    fn = mod._worker_elapsed_within_limit
    assert fn(ok(lim), None, idx) is True
    assert fn(ok(lim + 0.001), None, idx) is False


@pytest.mark.parametrize(
    "mod_fixture,ok_fn,idx",
    [("det5", "_det_ok", 3), ("verify4", "_verify_ok", 8)],
)
def test_record_limit_big_accepts_5000(request, mod_fixture, ok_fn, idx):
    mod = request.getfixturevalue(mod_fixture)
    ok = globals()[ok_fn]
    assert mod._worker_elapsed_within_limit(ok(5000), mod._RECORD_LIMIT_BIG_S, idx) is True


@pytest.mark.parametrize(
    "mod_fixture,ok_fn,idx",
    [("det5", "_det_ok", 3), ("verify4", "_verify_ok", 8)],
)
def test_malformed_elapsed_rejected(request, mod_fixture, ok_fn, idx):
    mod = request.getfixturevalue(mod_fixture)
    ok = globals()[ok_fn]
    fn = mod._worker_elapsed_within_limit
    assert fn(ok(True), None, idx) is False
    assert fn(ok("slow"), None, idx) is False
    short = list(ok(1.0))
    short.pop(idx)
    assert fn(tuple(short), None, idx) is False


def test_det5_phase1_collect_passes_record_limit(det5):
    src = inspect.getsource(det5._pool_map_read_open)
    assert "task_timeout_s=_TASK_TIMEOUT_S" in src
    assert "record_limit_s=_RECORD_LIMIT_S" in src


def test_verify4_phase1_collect_passes_record_limit(verify4):
    src = inspect.getsource(verify4._pool_scan)
    assert "task_timeout_s=_TASK_TIMEOUT_S" in src
    assert "record_limit_s=_RECORD_LIMIT_S" in src
