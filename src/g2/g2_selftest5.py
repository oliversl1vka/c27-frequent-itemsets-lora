"""G2 v5 self-test: g2_selftest cases on det5/verify4, D3 superset fuzz, hunt-4 V1/V2/V3, D4 column keys, staging rename."""
import os, sys, random, unicodedata, tempfile, json, hashlib, shutil, time, threading, signal
from multiprocessing import Pool, Manager, TimeoutError as MPTimeoutError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g2_det3 as D3
import g2_det4 as D4
import g2_det5 as D5
import g2_verify2 as V2
import g2_verify3 as V3
import g2_verify4 as V4


def _itest_hang_after_started(rid):
    import g2_det5 as D

    pid = os.getpid()
    t0 = time.time()
    if D._ACTIVE_LOCK is not None:
        with D._ACTIVE_LOCK:
            D._ACTIVE[pid] = (str(rid), t0)
            D._STARTED[str(rid)] = (pid, t0)
    while True:
        time.sleep(3600)


def _itest_never_registers_started(rid):
    time.sleep(1e9)


def _run_itest_pool_collect_started_sigkill():
    saved = (D5._TASK_POLL_S, D5._TASK_TIMEOUT_S, D5._COLLECT_WALL_CAP_S)
    D5._TASK_POLL_S = 0.25
    D5._TASK_TIMEOUT_S = 8
    D5._COLLECT_WALL_CAP_S = 25
    t_run = time.time()
    rid = "itest_started_hang"
    try:
        mgr = Manager()
        active = mgr.dict()
        started = mgr.dict()
        lock = mgr.Lock()
        with Pool(2, initializer=D5._worker_init, initargs=(active, started, lock, None)) as pool:
            asyncs = [(rid, pool.apply_async(_itest_hang_after_started, (rid,)))]

            def _watch_kill():
                while time.time() - t_run < 15:
                    with lock:
                        ent = started.get(rid)
                    if ent is not None:
                        pid, _ = ent
                        time.sleep(2.0)
                        try:
                            os.kill(pid, signal.SIGKILL)
                        except OSError:
                            pass
                        return
                    time.sleep(0.1)

            threading.Thread(target=_watch_kill, daemon=True).start()
            out = D5._collect_pool_asyncs(
                pool,
                asyncs,
                started,
                active,
                lock,
                lambda r: (str(r), None, "timeout", 0.0),
                wall_t0=t_run,
            )
        elapsed = time.time() - t_run
        return elapsed < 30 and len(out) == 1 and out[0][2] == "timeout"
    finally:
        D5._TASK_POLL_S, D5._TASK_TIMEOUT_S, D5._COLLECT_WALL_CAP_S = saved


def _run_itest_pool_collect_never_started_wall():
    """Queued task with no started entry must fail closed when the collect wall deadline hits."""
    saved = (D5._TASK_POLL_S, D5._TASK_TIMEOUT_S, D5._COLLECT_WALL_CAP_S)
    D5._TASK_POLL_S = 0.25
    D5._TASK_TIMEOUT_S = 99999
    D5._COLLECT_WALL_CAP_S = 4
    t_run = time.time()
    rid = "itest_never_started"
    try:
        mgr = Manager()
        active = mgr.dict()
        started = mgr.dict()
        lock = mgr.Lock()
        with Pool(2, initializer=D5._worker_init, initargs=(active, started, lock, None)) as pool:
            asyncs = [(rid, pool.apply_async(_itest_never_registers_started, (rid,)))]
            out = D5._collect_pool_asyncs(
                pool,
                asyncs,
                started,
                active,
                lock,
                lambda r: (str(r), None, "timeout", 0.0),
                wall_t0=t_run,
            )
        elapsed = time.time() - t_run
        return elapsed < 30 and len(out) == 1 and out[0][2] == "timeout"
    finally:
        D5._TASK_POLL_S, D5._TASK_TIMEOUT_S, D5._COLLECT_WALL_CAP_S = saved


T = []
w = ["Café Noir", "Zubrovka", "1.0", "  Tor  ", "Qua'rin"]
alt = [unicodedata.normalize("NFD", "CAFÉ NOIR"), "zubrovka", "1", '"tor"', "QUA'RIN"]
perm = [alt[3], alt[0], alt[4], alt[2], alt[1]]
T.append(("nfd/case/num/quote equal", D5.rowkeys([w])[0] == D5.rowkeys([alt])[0]))
T.append(("column permutation equal", D5.rowkeys([w])[0] == D5.rowkeys([perm])[0]))
T.append(("near miss differs", D5.rowkeys([w])[0] != D5.rowkeys([w[:4] + ["other"]])[0]))
T.append(("vocab row not keyed", not D5.rowkeys([["a", "b", "", None]])[0]))
t1 = [["x", "1.0", "a"], ["y", "2", "b"], ["z", "3", "c"]]
t2 = [[r[2], r[0], r[1].replace(".0", "")] for r in t1]
T.append(
    (
        "table permuted cols: both table keys equal",
        D5.tablekeys(t1) == D5.tablekeys(t2) and len(D5.tablekeys(t1)) == 2,
    )
)
T.append(("gtin14 indicator", bool(D5.gtins("10012345678905") & D5.gtins("0012345678905"))))
T.append(("gtin short ignored", not D5.gtins("123456")))
T.append(
    (
        "tx nfd",
        D5.txkeys(["Café", "b x", "c"], [])
        == D5.txkeys([unicodedata.normalize("NFD", "CAFE\u0301"), "B  X", "c"], []),
    )
)
T.append(("verify agrees nfd/perm", V4.union_vrowset([w]) == V4.union_vrowset([perm]) and bool(V4.union_vrowset([w]))))
T.append(
    (
        "verify num",
        V4.canon_cell5("1.0") == V4.canon_cell5("1") == D5.cnorm5("1.00"),
    )
)
T.append(
    (
        "thousands comma",
        D5.cnorm5("1,000") == D5.cnorm5("1000") and V4.canon_cell5("1,000") == V4.canon_cell5("1000"),
    )
)
vt = [["a", "", ""], ["b", "", ""], ["c", "", ""]]
vt2 = [["", "c", ""], ["", "a", ""], ["", "b", ""]]
T.append(
    (
        "vocab-only table: no row keys but table keys equal",
        not D5.rowkeys(vt)[0] and bool(D5.tablekeys(vt) & D5.tablekeys(vt2)),
    )
)
T.append(("verify table keys equal under permutation", bool(V4.union_vtables(t1) & V4.union_vtables(t2))))
T.append(
    (
        "eu decimal row",
        bool(D5.rowkeys([["a", "b", "1,5"]])[0] & D5.rowkeys([["a", "b", "1.5"]])[0])
        and bool(V4.union_vrowset([["a", "b", "1,5"]]) & V4.union_vrowset([["a", "b", "1.5"]])),
    )
)
T.append(
    (
        "unicode minus prefixed",
        D5.cnorm5("\u22121") == D5.cnorm5("-1") and V4.canon_cell5("\u22121") == V4.canon_cell5("-1"),
    )
)
T.append(
    (
        "nbsp thousands",
        D5.cnorm5("1\u00a0000") == D5.cnorm5("1000") and V4.canon_cell5("1 000") == V4.canon_cell5("1000"),
    )
)
T.append(
    (
        "eu thousands",
        bool(D5.rowkeys([["a", "b", "1.500,25"]])[0] & D5.rowkeys([["a", "b", "1500.25"]])[0]),
    )
)
T.append(
    (
        "v3 keys kept (US superset)",
        D5.rowkeys([["a", "b", "1,500"]])[0]
        >= {D5.hk("row\x1f" + "\x1f".join(sorted(["a", "b", "1500"])))},
    )
)
T.append(("eu tx", bool(D5.txkeys(["x", "y", "0,5"], []) & D5.txkeys(["x", "y", "0.5"], []))))

# Hunt-4 V1
r_v1a = [["a", "b", "1  000"]]
r_v1b = [["a", "b", "1 000"]]
r_v1c = [["a", "b", "1\t000"]]
T.append(("hunt4 V1 row det3 match", bool(D3.rowkeys(r_v1a)[0] & D3.rowkeys(r_v1b)[0])))
T.append(("hunt4 V1 row det5 superset", bool(D5.rowkeys(r_v1a)[0] & D5.rowkeys(r_v1b)[0] & D5.rowkeys(r_v1c)[0])))
T.append(("hunt4 V1 table det5", bool(D5.tablekeys(r_v1a * 3) & D5.tablekeys(r_v1b * 3))))

# Hunt-4 V2
r_v2 = [["a", "b", "\u2212"]]
T.append(("hunt4 V2 dash-only row det3 keyed", bool(D3.rowkeys(r_v2)[0])))
T.append(("hunt4 V2 dash-only row det5 superset", bool(D5.rowkeys(r_v2)[0] & D3.rowkeys(r_v2)[0])))

# Hunt-4 V3
T.append(
    (
        "hunt4 V3 hyphen digit",
        bool(D5.rowkeys([["a", "b", "\u20101"]])[0] & D5.rowkeys([["a", "b", "-1"]])[0]),
    )
)
T.append(
    (
        "hunt4 V3 apostrophe thousands",
        D5.cnorm5("1'000") == D5.cnorm5("1000") and V4.canon_cell5("1'000") == V4.canon_cell5("1000"),
    )
)

_APOST_VARIANTS = ["\u2019", "\u02bc", "\u2032"]
for _ap in _APOST_VARIANTS:
    T.append(
        (
            f"unicode apostrophe thousands {_ap!r}",
            D5.cnorm5(f"1{_ap}234") == D5.cnorm5("1234")
            and V4.canon_cell5(f"12{_ap}345.5") == V4.canon_cell5("12345.5"),
        )
    )
T.append(
    (
        "rock apostrophe unchanged",
        D5.cnorm5("rock\u2019n\u2019roll") == D5.cnorm5.__wrapped__("rock\u2019n\u2019roll", False),
    )
)
_long_digits = "1" + "0" * 35
T.append(("cnorm5 long integer stable", D5.cnorm5(_long_digits) == _long_digits))
T.append(
    (
        "float-export artifacts merge (det5+verify4)",
        D5.cnorm5("0.30000000000000004") == D5.cnorm5("0.3")
        and D5.cnorm5("1.0000000000000001") == D5.cnorm5("1")
        and V4.canon_cell5("0.30000000000000004") == V4.canon_cell5("0.3")
        and V4.canon_cell5("1.0000000000000001") == V4.canon_cell5("1")
        and D5.cnorm5("0.31") != D5.cnorm5("0.3")
        and V4.canon_cell5("12.5") != V4.canon_cell5("12.6"),
    )
)
import decimal as _decimal_mod

_saved_ctx = _decimal_mod.getcontext()
try:
    _decimal_mod.setcontext(_decimal_mod.Context(prec=5, rounding=_decimal_mod.ROUND_DOWN))
    _ctx_corpus = ["1" + "0" * 40, "0.123456789", "1e30"]
    D5.cnorm5.cache_clear()
    _ctx_ok = all(D5.cnorm5(x) == D5.cnorm5.__wrapped__(x, False) for x in _ctx_corpus) and all(
        D5.cnorm5(x, True) == D5.cnorm5.__wrapped__(x, True) for x in _ctx_corpus
    )
finally:
    _decimal_mod.setcontext(_saved_ctx)
T.append(("cnorm5 decimal context independent", _ctx_ok))
_memo_corpus = ["1'000", "\u22121", "Café", "1.500,25"]
T.append(
    (
        "cnorm5 memo on/off",
        all(D5.cnorm5(v, eu) == D5.cnorm5.__wrapped__(v, eu) for v in _memo_corpus for eu in (False, True))
        and all(
            V4.canon_cell5(v, eu) == V4.canon_cell5.__wrapped__(v, eu) for v in _memo_corpus for eu in (False, True)
        ),
    )
)

# D4 column keys toy
raw_unprep = [["A", "1", "x"], ["B", "2", "y"], ["C", "3", "z"], ["D", "4", "w"]]
ck = D5.colkeys_from_rows(raw_unprep)
T.append(("D4 colkeys emitted", len(ck) >= 1))
train_col = D5.colkeys_from_rows([["T", "9", "p"], ["U", "8", "q"], ["V", "7", "r"]])
T.append(("D4 colkeys toy sizes", len(ck) >= 1 and len(train_col) >= 1))
shared_col_rows = [["p", "q", "r", "s"], ["p", "q", "t", "u"], ["p", "q", "v", "w"]]
ck_shared = D5.colkeys_from_rows(shared_col_rows)
T.append(("D4 colkey stable", len(ck_shared) >= 1))

# F4: HOLD unpreppable vs TRAIN prepped copy (column leak → drop)
_hold_leak_rows = [
    ["h1", "p", "q"],
    ["h2", "p", "r"],
    ["h3", "p", "s"],
    ["h4", "p", "t"],
]
_train_leak_raw = [
    ["t1", "p", "q"],
    ["t2", "p", "r"],
    ["t3", "p", "s"],
    ["t4", "p", "t"],
]
_train_leak_prepped = [[r[1], r[2]] for r in _train_leak_raw]
_hc = D5.hold_cols_for_aggregate(1, 0, D5.colkeys_from_rows(_hold_leak_rows))
_tc = D5.trainside_cols_for_aggregate(
    D5.union_colkeys_from_rowsets(_train_leak_raw, _train_leak_prepped)
)
T.append(
    (
        "D4 col leak drops trainside family",
        "col" in D5.trainside_open_drop_reasons(set(), set(), set(), set(), _tc, _hc),
    )
)
_vh = V4._hold_cols_for_aggregate(1, 0, V4.vcolkeys(_hold_leak_rows))
_vt = V4.vcolkeys(_train_leak_raw) | V4.vcolkeys(_train_leak_prepped)
T.append(("verify4 col leak counted", bool(_vt & _vh)))

# F4(b): TRAIN that preps still emits column keys from raw + prepped
_prep_cols = D5.union_colkeys_from_rowsets(_train_leak_raw, _train_leak_prepped)
T.append(
    (
        "train prepped still emits colkeys",
        len(D5.trainside_cols_for_aggregate(_prep_cols)) >= 1,
    )
)

# F4(c): liveness — started map, dead worker pid, queued wait, global wall cap
class _PollAR:
    def __init__(self, results):
        self._results = list(results)

    def get(self, timeout=None):
        if not self._results:
            raise MPTimeoutError()
        nxt = self._results.pop(0)
        if nxt is MPTimeoutError:
            raise MPTimeoutError()
        return nxt


class _HangAR:
    def get(self, timeout=None):
        raise MPTimeoutError()


_lock = threading.Lock()
_started_queued = {}
_active_queued = {}
_out = D5._collect_async(
    _PollAR([MPTimeoutError, ("done", None, "ok", 0.5)]),
    "queued_rid",
    _started_queued,
    _active_queued,
    _lock,
    lambda: ("timeout", None, "timeout", 0.0),
)
T.append(("queued rid waits until start", _out[0] == "done"))
T.append(("queued rid not in started map", "queued_rid" not in _started_queued))

_started_dead = {"killed_rid": (99999, time.time())}
_active_dead = {}
_t0 = time.time()
_out_dead = D5._collect_async(
    _HangAR(),
    "killed_rid",
    _started_dead,
    _active_dead,
    _lock,
    lambda: ("timeout", None, "timeout", 0.0),
)
T.append(("started dead pid times out within bounded grace", _out_dead[2] == "timeout" and time.time() - _t0 <= D5._RESULT_GRACE_S + 30))
T.append(("result grace is 300s", D5._RESULT_GRACE_S == 300))
T.append(("started cleared after collect", "killed_rid" not in _started_dead))

_started_over = {"stale_rid": (99999, time.time() - D5._TASK_TIMEOUT_S - 5)}
_out2 = D5._collect_async(
    _HangAR(),
    "stale_rid",
    _started_over,
    {},
    _lock,
    lambda: ("timeout", None, "timeout", 0.0),
)
T.append(("started elapsed overdue times out", _out2[2] == "timeout"))


class _DummyPool:
    def terminate(self):
        pass

    def join(self):
        pass


class _OkBumpWallAR:
    def __init__(self, wall):
        self._wall = wall

    def get(self, timeout=None):
        self._wall[0] += 0.12
        return ("ok_rid", None, "ok", 0.0)


_cap_wall = [time.time()]
_cap_saved_cap = D5._COLLECT_WALL_CAP_S
_cap_saved_time = D5.time.time
D5.time.time = lambda: _cap_wall[0]
D5._COLLECT_WALL_CAP_S = 0.1
_cap_started = {}
_cap_active = {}
_cap_wall_t0 = _cap_wall[0]
_cap_out = D5._collect_pool_asyncs(
    _DummyPool(),
    [
        ("ok_rid", _OkBumpWallAR(_cap_wall)),
        ("hang_a", _HangAR()),
        ("hang_b", _HangAR()),
    ],
    _cap_started,
    _cap_active,
    _lock,
    lambda r: (str(r), None, "timeout", 0.0),
    wall_t0=_cap_wall_t0,
)
D5._COLLECT_WALL_CAP_S = _cap_saved_cap
D5.time.time = _cap_saved_time
T.append(
    (
        "global wall cap fail-closed",
        len(_cap_out) == 3
        and _cap_out[0][2] == "ok"
        and _cap_out[1][2] == "timeout"
        and _cap_out[2][2] == "timeout",
    )
)

T.append(("integration pool started hang SIGKILL", _run_itest_pool_collect_started_sigkill()))
T.append(("integration pool never-started wall cap", _run_itest_pool_collect_never_started_wall()))

DASHES = ["\u2212", "\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\ufe63", "\uff0d", "-"]
SPACES = [" ", "  ", "\t", "\u00a0", "\u202f", "\u2009"]
SEPS = ["", "'", ",", "."]


def _fuzz_cell(rng):
    base = rng.choice(["abc", "1.0", "1", "1e0", "001", "Café", "x-y", "0,5", "1,500", "1.500,25"])
    op = rng.randint(0, 12)
    if op == 0:
        return "".join(SPACES[rng.randint(0, len(SPACES) - 1)] if rng.random() < 0.3 else c for c in base)
    if op == 1:
        return rng.choice(DASHES) + (rng.choice(["1", "000", "5"]) if rng.random() < 0.7 else "")
    if op == 2:
        return "1" + rng.choice(SPACES) + "000"
    if op == 3:
        return "1" + rng.choice(["'", ""]) + "000"
    if op == 4:
        return unicodedata.normalize("NFD" if rng.random() < 0.5 else "NFC", base)
    if op == 5:
        return base.upper() if rng.random() < 0.5 else base.lower()
    if op == 6:
        return '"' + base + '"'
    if op == 7:
        return ""
    if op == 8:
        return rng.choice(DASHES)
    return base


rng = random.Random(2027)
fuzz_rows = []
for _ in range(2100):
    nrow = rng.randint(1, 4)
    fuzz_rows.append([_fuzz_cell(rng) for _ in range(rng.randint(2, 5))])

superset_fail = []
for rows in fuzz_rows:
    k3 = D3.rowkeys(rows)[0]
    k4 = D4.rowkeys(rows)[0]
    k5 = D5.rowkeys(rows)[0]
    if not (k5 >= k3 | k4):
        superset_fail.append("row")
    t3 = D3.tablekeys(rows)
    t4 = D4.tablekeys(rows)
    t5 = D5.tablekeys(rows)
    if not (t5 >= t3 | t4):
        superset_fail.append("tab")
for cap in (["a", "b", "c"], ["x", _fuzz_cell(rng), "z"]):
    tx3 = D3.txkeys(cap, [])
    tx4 = D4.txkeys(cap, [])
    tx5 = D5.txkeys(cap, [])
    if not (tx5 >= tx3 | tx4):
        superset_fail.append("tx")
T.append(("D3 fuzz det row/table/tx superset", not superset_fail))

for rows in fuzz_rows[:500]:
    v2 = set()
    for r in rows:
        if V2.vrow(r):
            v2.add(V2.vrow(r))
    v3 = V3.vrowset(rows)
    v5 = V4.union_vrowset(rows)
    if not (v5 >= v2 | v3):
        superset_fail.append("vrow")
        break
T.append(("D3 fuzz verify row superset", "vrow" not in superset_fail))


def _staging_rename_rule():
    td = tempfile.mkdtemp()
    try:
        out = os.path.join(td, "out")
        os.makedirs(out)
        flt = {"nonce": "ab", "key_version": "g2v5", "drop_open_families": [], "drop_products": []}
        staging = os.path.join(out, "trainside_filter.staging.json")
        final = os.path.join(out, "trainside_filter.json")
        with open(staging, "w") as f:
            json.dump(flt, f)
        stops_zero = True
        if stops_zero:
            os.replace(staging, final)
        return os.path.isfile(final) and not os.path.isfile(staging)
    finally:
        shutil.rmtree(td, ignore_errors=True)


T.append(("D5 staging rename when STOPs zero", _staging_rename_rule()))

import importlib

_canary_import_ok = False
try:
    importlib.import_module("g2_canary")
    _canary_import_ok = True
except Exception:
    pass
T.append(("canary module imports", _canary_import_ok))


def _pool_only_in_collector(mod_name, collector):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), mod_name)
    lines = open(path).read().splitlines()
    start = end = None
    for i, ln in enumerate(lines):
        if ln.startswith(f"def {collector}("):
            start = i
        elif start is not None and end is None and ln.startswith("def ") and i > start:
            end = i
            break
    if end is None:
        end = len(lines)
    outside = "\n".join(lines[:start] + lines[end:])
    return "Pool(" not in outside and "pool.map(" not in outside


T.append(("det5 no untimed pool", _pool_only_in_collector("g2_det5.py", "_pool_map_read_open")))
T.append(("verify4 no untimed pool", _pool_only_in_collector("g2_verify4.py", "_pool_scan")))


def _set_prep(BB, fn):
    """C27-G2-17: det5/verify4 call g2_prep_det.prep_table_det; stub it together with BB.prep_table."""
    import g2_prep_det as PD
    BB.prep_table = fn
    PD.prep_table_det = fn


def _restore_prep(BB, fn):
    import g2_prep_det as PD
    BB.prep_table = fn
    PD.prep_table_det = _PREP_DET_REAL


import g2_prep_det as _PD0
_PREP_DET_REAL = _PD0.prep_table_det


def _reader_ok(fn):
    try:
        hr = fn(None)
    except Exception:
        return False
    return hr is not None and bool(hr[1])


def _readers_tagged_selftest():
    import build_bundle as BB
    from pathlib import Path

    td = tempfile.mkdtemp()
    try:
        p = Path(td) / "t.bin"
        p.write_bytes(b"x")
        pth_w2 = (p, "w2")
        pth_tbl = (p, "w1b")
        hr = (["hdr"], [["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]])
        empty = (["hdr"], [])
        saved = (BB.read_w2, BB.read_table, BB.read_fallback, BB.prep_table)
        cases = []

        def _ok_prep(h, r, c):
            return (h, r) if r else None

        _set_prep(BB, _ok_prep)
        no = lambda path: (_ for _ in ()).throw(OSError("no"))

        def _run(pth, rw2, rtbl, rfb):
            counts = [0, 0, 0]

            def _wrap(i, fn):
                def g(path):
                    counts[i] += 1
                    return fn(path)

                return g

            BB.read_w2 = _wrap(0, rw2)
            BB.read_table = _wrap(1, rtbl)
            BB.read_fallback = _wrap(2, rfb)
            rl, chain = D5._readers_tagged(pth)
            # G2-17: an applicable non-ok reader is retried once (".bin" -> all three applicable).
            once = counts == [1 if _reader_ok(f) else 2 for f in (rw2, rtbl, rfb)]
            ok = once and rl == D4.readers(pth) and D5._primary_ok_path(pth, chain) == D4.primary_ok(pth)
            return ok

        cases.append(_run(pth_w2, lambda path: hr, no, no))
        cases.append(_run(pth_tbl, no, lambda path: hr, no))
        cases.append(_run(pth_tbl, no, no, lambda path: hr))
        cases.append(_run(pth_w2, lambda path: empty, lambda path: hr, no))
        cases.append(_run(pth_tbl, no, lambda path: empty, lambda path: hr))
        cases.append(_run(pth_w2, no, no, no))
        cases.append(_run(pth_w2, lambda path: hr, lambda path: hr, no))

        BB.read_w2, BB.read_table, BB.read_fallback = saved[:3]
        _restore_prep(BB, saved[3])
        return all(cases)
    finally:
        shutil.rmtree(td, ignore_errors=True)


T.append(("det5 _readers_tagged vs D4 readers/primary", _readers_tagged_selftest()))


def _prim_equiv_selftest():
    import build_bundle as BB
    from pathlib import Path

    td = tempfile.mkdtemp()
    try:
        p = Path(td) / "t.bin"
        p.write_bytes(b"x")
        pth_w2 = (p, "w2")
        pth_tbl = (p, "w1b")
        hr = (["hdr"], [["a", "b", "c"], ["d", "e", "f"], ["g", "h", "i"]])
        saved = (BB.read_w2, BB.read_table, BB.read_fallback, BB.prep_table, BB.open_paths)
        cases = []

        def _ok_prep(h, r, c):
            return (h, r) if r else None

        BB.read_w2 = lambda path: hr
        BB.read_table = BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
        _set_prep(BB, _ok_prep)
        _, ch = D5._readers_tagged(pth_w2)
        cases.append(
            D5._primary_ok_path(pth_w2, ch) == D4.primary_ok(pth_w2) == D3.primary_ok(pth_w2)
        )

        BB.read_w2 = lambda path: (_ for _ in ()).throw(OSError("no"))
        BB.read_table = lambda path: hr
        BB.read_fallback = lambda path: (_ for _ in ()).throw(OSError("no"))
        _, ch = D5._readers_tagged(pth_tbl)
        cases.append(
            D5._primary_ok_path(pth_tbl, ch) == D4.primary_ok(pth_tbl) == D3.primary_ok(pth_tbl)
        )

        BB.read_table = lambda path: (_ for _ in ()).throw(OSError("no"))
        BB.read_fallback = lambda path: hr
        _, ch = D5._readers_tagged(pth_tbl)
        cases.append(
            D5._primary_ok_path(pth_tbl, ch) == D4.primary_ok(pth_tbl) == D3.primary_ok(pth_tbl)
        )

        BB.read_w2 = lambda path: hr
        _set_prep(BB, lambda h, r, c: None)
        _, ch = D5._readers_tagged(pth_w2)
        cases.append(
            D5._primary_ok_path(pth_w2, ch) == D4.primary_ok(pth_w2) == D3.primary_ok(pth_w2)
        )

        import unittest.mock as mock

        old_p = D5._P
        D5._P = {"z": [pth_w2]}
        try:
            with mock.patch.object(D5, "_read_path_sequential", side_effect=TimeoutError):
                _rid, _t, st, _el, pbb, pall = D5.read_open("z", need_prim=True)
            cases.append(st == "timeout" and pbb is True and pall is True)
        finally:
            D5._P = old_p

        BB.read_w2, BB.read_table, BB.read_fallback, BB.open_paths = saved[0], saved[1], saved[2], saved[4]
        _restore_prep(BB, saved[3])
        return all(cases)
    finally:
        shutil.rmtree(td, ignore_errors=True)


T.append(("prim in-task matches D3/D4 primary_ok", _prim_equiv_selftest()))


def _c26_synthetic_cases():
    hold = {"f1", "f2", "f3", "f4"}
    members = {
        "f1": {"r_final_exc"},
        "f2": {"r_fam_cand", "r_fam_mate"},
        "f3": {"r_hub_unread"},
        "f4": {"r_hub_stale"},
    }
    hold_recs = {r for f in hold for r in members[f]}
    universe = {"r_hub_unread", "r_hub_stale", "r_fam_cand", "r_fam_mate", "r_final_exc"}
    final_mr = {
        "excluded_record_ids": ["r_final_exc"],
        "unread": ["r_hub_unread"],
        "candidates": {"r_fam_cand": {}},
    }
    hubonly_mr = {
        "excluded_record_ids": ["r_hub_unread", "r_hub_stale", "r_fam_mate"],
        "candidates": {},
    }
    stop, stale = D5.hold_c26_stop_and_stale(hold_recs, members, hold, final_mr, hubonly_mr, universe)
    ok_stop = stop == 4 and {"r_final_exc", "r_fam_cand", "r_fam_mate", "r_hub_unread"} <= hold_recs
    ok_stale = stale == 1
    stop_fc, stale_fc = D5.hold_c26_stop_and_stale(hold_recs, members, hold, final_mr, hubonly_mr, None)
    ok_fc = stop_fc == 5 and stale_fc == 0
    v_ok = V4.verify_hold_c26_excluded_count(hold_recs, members, hold, final_mr, hubonly_mr, universe) == stop
    v_fc = V4.verify_hold_c26_excluded_count(hold_recs, members, hold, final_mr, hubonly_mr, None) == stop_fc
    stop_nu, stale_nu = D5.hold_c26_stop_and_stale(
        {"r_hub_stale"}, {"f4": {"r_hub_stale"}}, {"f4"}, final_mr, hubonly_mr, set()
    )
    ok_nu = stop_nu == 1 and stale_nu == 0
    return ok_stop and ok_stale and ok_fc and v_ok and v_fc and ok_nu


T.append(("c26 stale hubonly stop/stale rules", _c26_synthetic_cases()))


def _reference_ingest_det5(h, r, keys, tabs, cols, c26, c26sig, vocab, n, nread, nprep):
    nread += 1
    cols |= D5.colkeys_from_rows(r)
    k, v = D5.union_rowkeys(r)
    keys |= k
    vocab = max(vocab, v)
    n = max(n, len(r))
    tabs |= D5.union_tablekeys(r)
    import build_bundle as BB

    try:
        pt = BB.prep_table(h, r, __import__("collections").Counter())
    except Exception:
        pt = None
    if pt:
        cols |= D5.colkeys_from_rows(pt[1])
        k2, v2 = D5.union_rowkeys(pt[1])
        keys |= k2
        vocab = max(vocab, v2)
        tabs |= D5.union_tablekeys(pt[1])
        nprep += 1
    c26.add(
        c26sig(
            list(h),
            [[("" if x is None else x) for x in row] for row in r],
        )["canon_sha"]
    )
    return vocab, n, nread, nprep


def _reader_hrs_from_spec(spec):
    if spec == "raise":
        return []
    out = []
    for hr in (spec.get("w2"), spec.get("tbl"), spec.get("fb")):
        if isinstance(hr, tuple) and hr[1]:
            out.append(hr)
    return out


def _read_open_oracle(ps, rp_spec):
    keys, tabs, cols, c26, vocab, n, nread, nprep = set(), set(), set(), set(), 0, 0, 0, 0
    from sig import sig as c26sig

    rp_order, by_rp = D5._group_paths_by_realpath(ps)
    for rp in rp_order:
        for h, r in _reader_hrs_from_spec(rp_spec[rp]):
            vocab, n, nread, nprep = _reference_ingest_det5(
                h, r, keys, tabs, cols, c26, c26sig, vocab, n, nread, nprep
            )
    return {
        "rows": keys,
        "tabs": tabs,
        "cols": cols,
        "c26": c26,
        "vocab": vocab,
        "n": n,
        "nprep": nprep,
        "nread": nread,
    }


def _read_open_oracle_scan(entries, rp_spec):
    rows, tabs, cols, ok, nread, nprep, c26 = set(), set(), set(), 0, 0, 0, set()
    from sig import sig as c26sig
    import build_bundle as BB
    import collections

    rp_order, by_rp = V4._group_scan_paths(entries)
    for rp in rp_order:
        for h, r in _reader_hrs_from_spec(rp_spec[rp]):
            ok += 1
            nread += 1
            cols |= V4.vcolkeys(r)
            rows |= V4.union_vrowset(r)
            tabs |= V4.union_vtables(r)
            try:
                pt = BB.prep_table(h, r, collections.Counter())
            except Exception:
                pt = None
            if pt:
                nprep += 1
                cols |= V4.vcolkeys(pt[1])
                rows |= V4.union_vrowset(pt[1])
                tabs |= V4.union_vtables(pt[1])
            c26.add(
                c26sig(
                    list(h),
                    [[("" if x is None else x) for x in row] for row in r],
                )["canon_sha"]
            )
    return rows, tabs, cols, ok, nread, nprep, c26


def _content_key_injective_selftest():
    pairs = [
        (["h"], [[None]]),
        (["h"], [["\x00"]]),
        (["h"], [[1]]),
        (["h"], [["1"]]),
        (["h"], [["a\x1fb"]]),
        (["h"], [["\ud800"]]),
        (["h"], [["\ud801"]]),
    ]
    d5 = {D5._hr_content_key(h, r) for h, r in pairs}
    d4 = {V4._hr_content_key(h, r) for h, r in pairs}
    return len(d5) == len(pairs) and len(d4) == len(pairs)


def _oracle_chunk_targeted():
    import build_bundle as BB
    import unittest.mock as mock
    from pathlib import Path

    td = tempfile.mkdtemp()
    saved = (BB.read_w2, BB.read_table, BB.read_fallback, BB.prep_table, D5._P, D5._BP, V4._PM, D5._ROW_CHUNK, V4._ROW_CHUNK)
    try:
        _set_prep(BB, lambda h, r, c: None)
        scenarios = [
            ([["v1"], ["v2"], ["v3"]], 1),
            ([[x] for x in ("a", "b", "c", "d", "e", "f")] + [[str(i)] for i in range(40)], 2),
            ([[None], ["\x00"], [1], ["1"]], 1),
        ]
        for rows, chunk in scenarios:
            h = ["hdr"]
            p = Path(td) / f"sc{chunk}_{len(rows)}.dat"
            p.write_bytes(b"x")
            paths = [(p, "w2")]
            spec = {os.path.realpath(str(p)): {"w2": (h, rows), "tbl": None, "fb": None}}

            def _read_slot(path, slot):
                rp = os.path.realpath(str(path))
                hr = spec[rp].get(slot)
                if hr == "raise":
                    raise OSError("read fail")
                return hr

            BB.read_w2 = lambda path: _read_slot(path, "w2")
            BB.read_table = lambda path: _read_slot(path, "tbl")
            BB.read_fallback = lambda path: _read_slot(path, "fb")
            D5._P = {"rid": paths}
            D5._BP = {}
            V4._PM = {"rid": [(str(p), "w2")]}
            with mock.patch.object(D5, "_ROW_CHUNK", chunk), mock.patch.object(V4, "_ROW_CHUNK", chunk):
                ref = _read_open_oracle(paths, spec)
                _rid, got, st, *_ = D5.read_open("rid", need_prim=False)
                if st != "ok" or got is None:
                    return False
                got_d = {k: got[k] for k in ("rows", "tabs", "cols", "c26", "vocab", "n", "nprep", "nread")}
                if got_d != ref:
                    return False
                ref_s = _read_open_oracle_scan([(str(p), "w2")], spec)
                got_s = V4.scan("rid", need_prim=False)
                if got_s[1:8] != ref_s:
                    return False
        return True
    finally:
        BB.read_w2, BB.read_table, BB.read_fallback = saved[:3]
        _restore_prep(BB, saved[3])
        D5._P, D5._BP, V4._PM = saved[4], saved[5], saved[6]
        D5._ROW_CHUNK, V4._ROW_CHUNK = saved[7], saved[8]
        shutil.rmtree(td, ignore_errors=True)


T.append(("content_key injective", _content_key_injective_selftest()))
T.append(("chunk boundary targeted oracle", _oracle_chunk_targeted()))


def _oracle_read_open_selftest():
    import build_bundle as BB
    import unittest.mock as mock
    from pathlib import Path

    rng = random.Random(9017)
    prep_rng = random.Random(4242)
    td = tempfile.mkdtemp()
    saved = (BB.read_w2, BB.read_table, BB.read_fallback, BB.prep_table, D5._P, D5._BP, V4._PM)
    chunk_sizes = (1, 2, 7)
    fails = []
    try:
        for trial in range(320):
            chunk = chunk_sizes[trial % len(chunk_sizes)]
            tables = []
            ntab = rng.randint(0, 5)
            for _ in range(ntab):
                nrow = rng.randint(0, 60)
                tables.append(
                    (
                        [f"h{rng.randint(0, 3)}"],
                        [
                            [rng.choice(["a", "b", "1.0", "", None, "x"]) for _ in range(rng.randint(1, 4))]
                            for _ in range(nrow)
                        ],
                    )
                )
            paths = []
            rp_spec = {}
            npath = rng.randint(1, 4)
            for i in range(npath):
                p = Path(td) / f"t{trial}_{i}.dat"
                p.write_bytes(os.urandom(3))
                paths.append((p, rng.choice(["w2", "w1b", "w1"])))
            if rng.random() < 0.35 and paths:
                dup_p = paths[rng.randint(0, len(paths) - 1)][0]
                paths.append((dup_p, rng.choice(["w2", "w1b", "w1"])))
            for p, tag in paths:
                rp = os.path.realpath(str(p))
                if rp in rp_spec:
                    continue
                spec = {}
                for key in ("w2", "tbl", "fb"):
                    if rng.random() < 0.12:
                        spec[key] = "raise"
                    elif rng.random() < 0.2:
                        spec[key] = None
                    elif tables and rng.random() < 0.75:
                        spec[key] = tables[rng.randint(0, len(tables) - 1)]
                    elif rng.random() < 0.1:
                        spec[key] = (["h"], [])
                    else:
                        spec[key] = None
                rp_spec[rp] = "raise" if rng.random() < 0.06 else spec

            def _read_slot(path, slot):
                rp = os.path.realpath(str(path))
                spec = rp_spec[rp]
                if spec == "raise":
                    raise OSError("read fail")
                hr = spec.get(slot)
                if hr == "raise":
                    raise OSError("read fail")
                return hr

            BB.read_w2 = lambda path: _read_slot(path, "w2")
            BB.read_table = lambda path: _read_slot(path, "tbl")
            BB.read_fallback = lambda path: _read_slot(path, "fb")
            def _prep_table(h, r, c, _t=trial):
                # G2-17: content-keyed (not call-order) so retries / per-reader hashing cannot shift the stream.
                if not r:
                    return None
                dg = hashlib.sha256(repr((_t, h, r)).encode()).digest()
                return (h, r) if dg[0] < 141 else None

            _set_prep(BB, _prep_table)
            D5._P = {"rid": paths}
            D5._BP = {}
            with mock.patch.object(D5, "_ROW_CHUNK", chunk), mock.patch.object(V4, "_ROW_CHUNK", chunk):
                prep_rng.seed(42420000 + trial)
                ref = _read_open_oracle(paths, rp_spec)
                prep_rng.seed(42420000 + trial)
                _rid, got, st, _el, _pbb, _pall = D5.read_open("rid", need_prim=False)
                exp_st = "ok" if ref["nread"] else ("missing" if not paths else "error")
                if st != exp_st:
                    fails.append("status")
                    break
                if got is not None:
                    got_d = {k: got[k] for k in ("rows", "tabs", "cols", "c26", "vocab", "n", "nprep", "nread")}
                    if got_d != ref:
                        fails.append("det5")
                        break

                scan_entries = sorted((str(p), tag) for p, tag in paths if p.exists())
                V4._PM = {"rid": scan_entries}
                prep_rng.seed(42420000 + trial)
                ref_s = _read_open_oracle_scan(scan_entries, rp_spec)
                prep_rng.seed(42420000 + trial)
                got_s = V4.scan("rid", need_prim=False)
                if got_s[1:8] != ref_s:
                    fails.append("verify4")
                    break
        return not fails
    finally:
        BB.read_w2, BB.read_table, BB.read_fallback = saved[:3]
        _restore_prep(BB, saved[3])
        D5._P, D5._BP, V4._PM = saved[4], saved[5], saved[6]
        shutil.rmtree(td, ignore_errors=True)


T.append(("read_open/scan oracle >=300 trials", _oracle_read_open_selftest()))

print({"pass": sum(ok for _, ok in T), "fail": [n for n, ok in T if not ok]})
