"""D011-33: shared host memory-budget scheduler for G2 oversize records (stdlib only)."""
import fcntl
import hashlib
import json
import os
import sys
import time

TAXI_ID12 = "1e6117aa1802"
_DEFAULT_AS_GIB = 128
_TAXI_AS_GIB = 384


def enabled():
    d = os.environ.get("C27_G2_BUDGET_DIR")
    return bool(d and str(d).strip())


def _dir():
    return os.environ.get("C27_G2_BUDGET_DIR", "").strip()


def cap_gib():
    return float(os.environ.get("C27_G2_BUDGET_CAP_GIB", "700"))


def id12(rid):
    return hashlib.sha256(str(rid).encode()).hexdigest()[:12]


def _base_as_gib(i12):
    if i12 == TAXI_ID12:
        return _TAXI_AS_GIB
    return _DEFAULT_AS_GIB


def as_gib_for(i12_val):
    base = _base_as_gib(i12_val)
    if not enabled():
        return base
    path = os.path.join(_dir(), "as_overrides.json")
    if os.path.isfile(path):
        try:
            with open(path) as f:
                ov = json.load(f)
            if isinstance(ov, dict) and i12_val in ov:
                v = float(ov[i12_val])
                if v >= base:
                    return v
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    return base


def _ledger_path():
    return os.path.join(_dir(), "ledger.json")


def _lock_path():
    return os.path.join(_dir(), "ledger.lock")


def _log_path():
    return os.path.join(_dir(), "budget.log")


def _reservations_path():
    return os.path.join(_dir(), "reservations.json")


def _pid_alive(pid):
    try:
        return os.path.exists(f"/proc/{int(pid)}")
    except (OSError, TypeError, ValueError):
        return False


def _proc_cmdline(pid):
    try:
        with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
            return f.read()
    except OSError:
        return b""


def _cmdline_has_needle(pid, needle):
    if not needle:
        return False
    raw = _proc_cmdline(pid)
    if isinstance(needle, str):
        needle_b = needle.encode()
    else:
        needle_b = needle
    if needle_b in raw:
        return True
    try:
        return needle in raw.decode("utf-8", errors="replace")
    except Exception:
        return False


def _load_reservations():
    path = _reservations_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path) as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return []


def _active_reservations():
    active = []
    for ent in _load_reservations():
        try:
            gib = float(ent["gib"])
            needle = ent["needle"]
            name = ent.get("name", "")
        except (KeyError, TypeError, ValueError):
            continue
        matched = False
        try:
            for name_pid in os.listdir("/proc"):
                if not name_pid.isdigit():
                    continue
                if _cmdline_has_needle(int(name_pid), needle):
                    matched = True
                    break
        except OSError:
            matched = False
        if matched:
            active.append({"name": name, "gib": gib, "needle": needle})
    return active


def _read_ledger():
    path = _ledger_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path) as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return []


def _write_ledger(entries):
    path = _ledger_path()
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(entries, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _append_log(line):
    try:
        with open(_log_path(), "a") as f:
            f.write(f"{time.time():.3f} {line}\n")
    except OSError:
        pass


def _prune_dead(entries, log_fn=None):
    kept = []
    for e in entries:
        pid = e.get("pid")
        if pid is not None and _pid_alive(pid):
            kept.append(e)
        elif log_fn is not None:
            log_fn(f"prune dead pid={pid} id12={e.get('id12')}")
    return kept


def _inspect(log_fn=None):
    entries = _read_ledger()
    pruned = _prune_dead(entries, log_fn)
    if len(pruned) != len(entries):
        _write_ledger(pruned)
    reservations = _active_reservations()
    sum_gib = sum(float(e.get("gib", 0)) for e in pruned)
    sum_gib += sum(float(r.get("gib", 0)) for r in reservations)
    return sum_gib, pruned, reservations


def committed():
    if not enabled():
        return 0.0, [], []
    lock_path = _lock_path()
    os.makedirs(_dir(), exist_ok=True)
    with open(lock_path, "a+") as lockf:
        fcntl.flock(lockf.fileno(), fcntl.LOCK_EX)
        try:

            def _log(m):
                _append_log(m)

            return _inspect(_log)
        finally:
            fcntl.flock(lockf.fileno(), fcntl.LOCK_UN)


def acquire(id12_val, gib, tag, poll_s=30, max_wait_s=None, log=None):
    if not enabled():
        return
    gib = float(gib)
    cap = cap_gib()
    if gib > cap:
        raise ValueError(f"budget gib {gib} exceeds cap {cap}")
    os.makedirs(_dir(), exist_ok=True)
    lock_path = _lock_path()
    t0 = time.time()
    while True:

        def _prune_log(m):
            _append_log(m)
            if log:
                log(m)

        with open(lock_path, "a+") as lockf:
            fcntl.flock(lockf.fileno(), fcntl.LOCK_EX)
            try:
                sum_gib, entries, reservations = _inspect(_prune_log)
                if sum_gib + gib <= cap:
                    entry = {
                        "pid": os.getpid(),
                        "id12": id12_val,
                        "gib": gib,
                        "tag": tag,
                        "t": time.time(),
                    }
                    entries.append(entry)
                    _write_ledger(entries)
                    _append_log(
                        f"acquire pid={entry['pid']} id12={id12_val} gib={gib} tag={tag}"
                    )
                    return
            finally:
                fcntl.flock(lockf.fileno(), fcntl.LOCK_UN)
        if max_wait_s is not None and time.time() - t0 >= max_wait_s:
            raise TimeoutError("budget acquire timed out")
        nap = poll_s
        if max_wait_s is not None:
            nap = min(poll_s, max(0.01, max_wait_s - (time.time() - t0)))
        time.sleep(nap)


def release(pid=None):
    if not enabled():
        return
    if pid is None:
        pid = os.getpid()
    pid = int(pid)
    lock_path = _lock_path()
    with open(lock_path, "a+") as lockf:
        fcntl.flock(lockf.fileno(), fcntl.LOCK_EX)
        try:

            def _prune_log(m):
                _append_log(m)

            _inspect(_prune_log)
            entries = _read_ledger()
            new = [e for e in entries if int(e.get("pid", -1)) != pid]
            if len(new) != len(entries):
                _write_ledger(new)
            _append_log(f"release pid={pid}")
        finally:
            fcntl.flock(lockf.fileno(), fcntl.LOCK_UN)


def _cmd_status():
    if not enabled():
        print(json.dumps({"enabled": False}, sort_keys=True))
        return
    sum_gib, entries, reservations = committed()
    out = {
        "enabled": True,
        "committed_gib": sum_gib,
        "cap_gib": cap_gib(),
        "entries": entries,
        "reservations": reservations,
    }
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "status":
        _cmd_status()
    else:
        print("usage: g2_budget.py status", file=sys.stderr)
        sys.exit(2)
