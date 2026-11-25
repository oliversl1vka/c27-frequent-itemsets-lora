"""D011-33: g2_budget scheduler and engine budgeted wrappers."""
import json
import multiprocessing
import os
import resource
import subprocess
import sys
import time
import types
import hashlib
import inspect
import zipfile
from pathlib import Path

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")
GI_B = 1024 ** 3


@pytest.fixture()
def budget_dir(tmp_path, monkeypatch):
    d = tmp_path / "budget"
    d.mkdir()
    monkeypatch.setenv("C27_G2_BUDGET_DIR", str(d))
    monkeypatch.setenv("C27_G2_BUDGET_CAP_GIB", "700")
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_budget as gb

    importlib = __import__("importlib")
    importlib.reload(gb)
    return d, gb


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
def det5(monkeypatch):
    for name in list(sys.modules):
        if name.startswith("g2_det") or name.startswith("c27"):
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_det5 as m

    return m


@pytest.fixture()
def verify4(monkeypatch):
    for name in list(sys.modules):
        if name.startswith("g2_verify") or name.startswith("c27"):
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_verify4 as m

    return m


@pytest.fixture()
def prescan(monkeypatch):
    for name in list(sys.modules):
        if name.startswith("g2_") or name.startswith("c27"):
            del sys.modules[name]
    _stub_hub_imports()
    if G2 not in sys.path:
        sys.path.insert(0, G2)
    import g2_prescan as m

    return m


def test_acquire_release_and_committed(budget_dir):
    d, gb = budget_dir
    assert gb.enabled()
    assert gb.cap_gib() == 700.0
    gb.acquire("abc123", 128.0, "test")
    s, entries, res = gb.committed()
    assert s == 128.0
    assert len(entries) == 1
    assert entries[0]["pid"] == os.getpid()
    gb.release()
    s2, entries2, _ = gb.committed()
    assert s2 == 0.0
    assert entries2 == []


def test_status_cli(budget_dir, tmp_path):
    d, gb = budget_dir
    gb.acquire("x", 64.0, "cli")
    env = os.environ.copy()
    r = subprocess.run(
        [sys.executable, os.path.join(G2, "g2_budget.py"), "status"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    obj = json.loads(r.stdout)
    assert obj["enabled"] is True
    assert obj["cap_gib"] == 700.0
    assert obj["committed_gib"] == 64.0
    gb.release()


def test_gib_gt_cap(budget_dir, monkeypatch):
    _, gb = budget_dir
    monkeypatch.setenv("C27_G2_BUDGET_CAP_GIB", "100")
    import importlib
    import g2_budget as gb2

    importlib.reload(gb2)
    with pytest.raises(ValueError):
        gb2.acquire("a", 128.0, "t")


def test_as_gib_defaults_and_override(budget_dir):
    _, gb = budget_dir
    assert gb.as_gib_for("000000000000") == 128
    assert gb.as_gib_for(gb.TAXI_ID12) == 384
    ov = budget_dir[0] / "as_overrides.json"
    ov.write_text(json.dumps({"000000000000": 50, "deadbeef0000": 200}))
    assert gb.as_gib_for("000000000000") == 128
    assert gb.as_gib_for("deadbeef0000") == 200
    ov.write_text(json.dumps({"cafebabe0000": 256}))
    assert gb.as_gib_for("cafebabe0000") == 256


def _write_ledger(d, entries):
    path = d / "ledger.json"
    tmp = str(path) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(entries, f)
    os.replace(tmp, path)


def test_wait_ledger_then_prune(budget_dir):
    d, gb = budget_dir
    needle = "c27_budget_sleep_marker_xyz"
    proc = subprocess.Popen(["sleep", "600"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        _write_ledger(
            d,
            [{"pid": proc.pid, "id12": "hold", "gib": 600.0, "tag": "blocker", "t": time.time()}],
        )
        with pytest.raises(TimeoutError):
            gb.acquire("mine", 128.0, "wait", poll_s=0.05, max_wait_s=0.5)
    finally:
        proc.kill()
        proc.wait(timeout=5)
    gb.acquire("mine", 128.0, "wait", poll_s=0.05, max_wait_s=5)
    gb.release()


def test_wait_reservation(budget_dir):
    d, gb = budget_dir
    needle = "c27_unique_budget_needle_qx7"
    (d / "reservations.json").write_text(
        json.dumps([{"name": "sleeper", "gib": 600.0, "needle": needle}])
    )
    proc = subprocess.Popen(
        [
            sys.executable,
            "-c",
            f"import time; time.sleep(600)  # {needle}",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with pytest.raises(TimeoutError):
            gb.acquire("mine", 128.0, "wait", poll_s=0.05, max_wait_s=0.5)
    finally:
        proc.kill()
        proc.wait(timeout=5)
    gb.acquire("mine", 128.0, "wait", poll_s=0.05, max_wait_s=5)
    gb.release()


def _race_worker(budget_dir_s, cap_k, out_q, idx):
    os.environ["C27_G2_BUDGET_DIR"] = budget_dir_s
    os.environ["C27_G2_BUDGET_CAP_GIB"] = str(cap_k * 128)
    sys.path.insert(0, G2)
    import g2_budget as gb

    gb.acquire(f"id{idx:02d}", 128.0, "race", poll_s=0.02, max_wait_s=30)
    out_q.put(("held", idx))
    time.sleep(0.15)
    out_q.put(("release", idx))
    gb.release()


def test_concurrency_cap(budget_dir, monkeypatch):
    d, gb = budget_dir
    cap_k = 2
    monkeypatch.setenv("C27_G2_BUDGET_CAP_GIB", str(cap_k * 128))
    import importlib
    import g2_budget as gb2

    importlib.reload(gb2)
    n = 6
    ctx = multiprocessing.get_context("spawn")
    q = ctx.Queue()
    procs = [
        ctx.Process(target=_race_worker, args=(str(d), cap_k, q, i)) for i in range(n)
    ]
    max_conc = 0
    cur = 0
    for p in procs:
        p.start()
    released = 0
    while released < n:
        msg = q.get(timeout=60)
        if msg[0] == "held":
            cur += 1
            max_conc = max(max_conc, cur)
        else:
            cur -= 1
            released += 1
    for p in procs:
        p.join(timeout=30)
    assert max_conc <= cap_k


@pytest.mark.parametrize("mod_fixture,wrapper,inner", [("det5", "read_open_budgeted", "read_open"), ("verify4", "scan_budgeted", "scan")])
def test_engine_wrapper_enabled(request, mod_fixture, wrapper, inner, budget_dir, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    _, gb = budget_dir
    calls = {"acquire": 0, "release": 0, "inner": 0, "rlimit": None}

    def fake_acquire(*a, **k):
        calls["acquire"] += 1

    def fake_release(*a, **k):
        calls["release"] += 1

    def fake_inner(rid, need_prim=False):
        calls["inner"] += 1
        if mod_fixture == "det5":
            return (str(rid), None, "ok", 0.0, None, None)
        return (str(rid), set(), set(), set(), 0, 0, 0, set(), 0.0, None, 0, 0, 0)

    def fake_rlimit(which, limits):
        calls["rlimit"] = limits

    monkeypatch.setattr(gb, "acquire", fake_acquire)
    monkeypatch.setattr(gb, "release", fake_release)
    monkeypatch.setattr(gb, "as_gib_for", lambda i: 128.0)
    monkeypatch.setattr(gb, "id12", lambda r: "abc")
    monkeypatch.setattr(mod, inner, fake_inner)
    monkeypatch.setattr(mod.resource, "setrlimit", fake_rlimit)
    fn = getattr(mod, wrapper)
    fn("rid1")
    assert calls == {"acquire": 1, "release": 1, "inner": 1, "rlimit": (128 * GI_B, 128 * GI_B)}

    def boom(rid, need_prim=False):
        raise TimeoutError("inner")

    monkeypatch.setattr(mod, inner, boom)
    calls = {"acquire": 0, "release": 0, "inner": 0, "rlimit": None}
    monkeypatch.setattr(gb, "acquire", lambda *a, **k: calls.__setitem__("acquire", calls["acquire"] + 1))
    monkeypatch.setattr(gb, "release", lambda *a, **k: calls.__setitem__("release", calls["release"] + 1))
    with pytest.raises(TimeoutError):
        fn("rid2")
    assert calls["acquire"] == 1 and calls["release"] == 1


@pytest.mark.parametrize("mod_fixture,wrapper,inner", [("det5", "read_open_budgeted", "read_open"), ("verify4", "scan_budgeted", "scan")])
def test_engine_wrapper_disabled(request, mod_fixture, wrapper, inner, monkeypatch):
    mod = request.getfixturevalue(mod_fixture)
    monkeypatch.delenv("C27_G2_BUDGET_DIR", raising=False)
    import importlib
    import g2_budget as gb

    importlib.reload(gb)
    touched = []

    def fake_acquire(*a, **k):
        touched.append("acquire")

    monkeypatch.setattr(gb, "acquire", fake_acquire)

    def fake_inner(rid, need_prim=False):
        touched.append("inner")
        if mod_fixture == "det5":
            return (str(rid), None, "ok", 0.0, None, None)
        return (str(rid), set(), set(), set(), 0, 0, 0, set(), 0.0, None, 0, 0, 0)

    monkeypatch.setattr(mod, inner, fake_inner)
    getattr(mod, wrapper)("r")
    assert touched == ["inner"]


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


def _make_zip_member(tmp: Path, nbytes: int) -> Path:
    zp = tmp / "src.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
        z.writestr("member.csv", b"\x00" * nbytes)
    return zp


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


@pytest.mark.parametrize(
    "mod_fixture,pool_fn,budgeted_attr",
    [
        ("det5", "_pool_map_read_open", "read_open_budgeted"),
        ("verify4", "_pool_scan", "scan_budgeted"),
    ],
)
def test_phase2_pool_when_budget_enabled(
    request, mod_fixture, pool_fn, budgeted_attr, tmp_path, monkeypatch, budget_dir
):
    d, gb = budget_dir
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

        monkeypatch.setattr(mod, "read_open_budgeted", _read)
        out_dir = tmp_path / "out_det"
        out_dir.mkdir()
        pool_runner = lambda o, d, f, h: mod._pool_map_read_open(o, str(d), f, h)
        run_args = (orecs, out_dir, {r: "f" for r in orecs}, set())
    else:

        def _pmap():
            return pm

        monkeypatch.setattr(mod, "pmap", _pmap)

        def _scan(rid, need_prim=False):
            return (str(rid), set(), set(), set(), 0, 0, 0, set(), 0.1, True, 0, 0, 0)

        monkeypatch.setattr(mod, "scan_budgeted", _scan)
        out_dir = tmp_path / "rd_v4"
        out_dir.mkdir()
        pool_runner = lambda o, d, f, h: mod._pool_scan(o, str(d), f, h)
        run_args = (orecs, out_dir, {r: "f" for r in orecs}, set())

    specs = []
    phases = [1, 2]
    collect_calls = []
    real_collect = mod._collect_pool_asyncs

    def _spy_collect(*args, **kwargs):
        collect_calls.append(dict(kwargs))
        return real_collect(*args, **kwargs)

    monkeypatch.setattr(mod, "Pool", _fake_pool_factory(specs, phases))
    monkeypatch.setattr(mod, "_collect_pool_asyncs", _spy_collect)
    pool_runner(*run_args)
    assert specs[1]["processes"] == min(8, n_big)
    phase2_calls = [c for c in collect_calls if c.get("task_timeout_s") == mod._TASK_TIMEOUT_BIG_S]
    assert len(phase2_calls) == 1
    p2_wall = mod._phase2_wall_cap_s(n_big)
    assert phase2_calls[0]["wall_cap_s"] == p2_wall
    assert phase2_calls[0]["not_started_limit_s"] == p2_wall


def test_prescan_big_pool_and_wrappers(prescan):
    eng = inspect.getsource(prescan.run_prescan_engine)
    assert "min(8, len(big_tasks))" in eng
    assert "g2_budget.enabled()" in eng
    assert "read_open_budgeted" in inspect.getsource(prescan._task_det5)
    assert "scan_budgeted" in inspect.getsource(prescan._task_verify4)


def test_prescan_big_pool_disabled_source(prescan, monkeypatch):
    monkeypatch.delenv("C27_G2_BUDGET_DIR", raising=False)
    src = inspect.getsource(prescan.run_prescan_engine)
    assert "big_pool_n = min(8, len(big_tasks)) if g2_budget.enabled() else 1" in src
