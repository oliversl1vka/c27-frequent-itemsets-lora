"""D011-27 B4: reader-coverage prescan (det5 read_open / verify4 scan only, no filters or keys)."""
import argparse
import collections
import hashlib
import json
import os
import sys
import time
import zipfile
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FORBIDDEN_RECORD_KEYS = frozenset(
    {
        "path",
        "paths",
        "headers",
        "rows",
        "tabs",
        "cols",
        "c26",
        "keys",
        "member",
        "members",
        "filename",
    }
)

_ISSUE_KIND_ORDER = ("status", "reader_fail", "rc_short", "rc_unchecked")


def id12(rid):
    return hashlib.sha256(str(rid).encode()).hexdigest()[:12]


def refuse_nonempty_outdir(outdir):
    if os.path.exists(outdir) and os.listdir(outdir):
        print("REFUSE: OUTDIR not empty", flush=True)
        sys.exit(2)


def _mkdir_out(outdir):
    refuse_nonempty_outdir(outdir)
    os.makedirs(outdir, exist_ok=True)
    os.chmod(outdir, 0o700)


def _write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _write_jsonl(path, rows):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        for row in rows:
            f.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def build_open_records(sf, tp):
    import g2_det4 as D4
    import g2_det5 as det5

    exc_cfg = _load_g2_exclusion()
    exc_fams = frozenset(exc_cfg["families"]) if exc_cfg else frozenset()
    _fam_list, trainside, hold, neither, st = D4.sides(sf, tp)
    if exc_fams:
        hold = set(hold) - exc_fams
        trainside = set(trainside) - exc_fams
    members, _rec_side, _parq, _exc = det5.members_of(hold, trainside, exc_fams)
    ofams = {f for f in members if st[f] == "open"}
    orecs = sorted(r for f in ofams for r in members[f])
    fam_of = {r: f for f in ofams for r in members[f]}
    return orecs, fam_of, hold, trainside


def _load_g2_exclusion():
    path = os.environ.get("C27_G2_EXCLUDE", "").strip()
    sha_env = os.environ.get("C27_G2_EXCLUDE_SHA256", "").strip()
    if not path and not sha_env:
        return None
    if bool(path) != bool(sha_env):
        print("REFUSE: C27_G2_EXCLUDE and C27_G2_EXCLUDE_SHA256 must both be set or both unset", flush=True)
        sys.exit(2)
    if not os.path.isfile(path):
        print(f"REFUSE: C27_G2_EXCLUDE file missing: {path}", flush=True)
        sys.exit(2)
    raw = open(path, "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != sha_env:
        print("REFUSE: C27_G2_EXCLUDE sha256 mismatch", flush=True)
        sys.exit(2)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        print("REFUSE: C27_G2_EXCLUDE JSON malformed", flush=True)
        sys.exit(2)
    fams = obj.get("families")
    if not isinstance(fams, list) or not fams or not all(isinstance(x, str) for x in fams):
        print("REFUSE: C27_G2_EXCLUDE families must be a non-empty list of strings", flush=True)
        sys.exit(2)
    return {
        "path_basename": os.path.basename(path),
        "sha256": got,
        "families": [str(x) for x in fams],
        "families_n": len(fams),
    }


def _exclusion_summary_meta(exc):
    if not exc:
        return None
    return {"path_basename": exc["path_basename"], "sha256": exc["sha256"], "families_n": exc["families_n"]}


def engine_code_sha256(engine_name):
    g2dir = os.path.dirname(os.path.abspath(__file__))
    mod = "g2_det5.py" if engine_name == "det5" else "g2_verify4.py"
    out = {}
    for fn in (mod, "g2_readers_g2.py"):
        p = os.path.join(g2dir, fn)
        with open(p, "rb") as f:
            out[fn] = hashlib.sha256(f.read()).hexdigest()
    return out


def _zip_census_path(pth):
    p = Path(pth)
    if p.suffix.casefold() != ".zip" or not p.exists():
        return None
    try:
        with zipfile.ZipFile(p) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
        ext_counts = collections.Counter()
        total_uncomp = 0
        largest = 0
        for i in infos:
            total_uncomp += i.file_size
            largest = max(largest, i.file_size)
            name = i.filename
            if name.endswith("/"):
                continue
            dot = name.rfind(".")
            ext = name[dot:].casefold() if dot >= 0 else ""
            ext_counts[ext] += 1
        return {
            "zip_members": len(infos),
            "zip_ext_counts": dict(sorted(ext_counts.items())),
            "zip_uncompressed_bytes": total_uncomp,
            "zip_largest_member_bytes": largest,
        }
    except Exception:
        return {"zip_members": None, "zip_error": True}


def deferred_zip_census(rid, pmap, det5_paths):
    """Cheap zip census for deferred oversize records (no member reads)."""
    key = str(rid).casefold()
    if det5_paths:
        entries = pmap.get(key, [])
        paths = [p[0] for p in entries]
    else:
        entries = pmap.get(key, set())
        paths = [Path(p) for p, _tag in entries]
    censuses = []
    for pth in paths:
        if Path(pth).suffix.casefold() != ".zip":
            continue
        cen = _zip_census_path(pth)
        if cen:
            censuses.append(cen)
    return censuses


def sanitize_reader_log(reader_log):
    out = []
    for group in reader_log or []:
        g = []
        for ent in group:
            if not isinstance(ent, dict):
                continue
            g.append(
                {
                    "reader": ent.get("reader"),
                    "applicable": ent.get("applicable"),
                    "outcome": ent.get("outcome"),
                    "covered_by": ent.get("covered_by"),
                }
            )
        out.append(g)
    return out


def copy_zip_meta_from_payload(payload):
    if not payload:
        return {}
    extra = {}
    for k, v in payload.items():
        if k.startswith("zipm") or k.startswith("info_"):
            if isinstance(v, (int, str)):
                extra[k] = v
            elif isinstance(v, dict) and all(isinstance(x, int) for x in v.values()):
                extra[k] = dict(v)
    for k in ("zip_members_total", "zip_tabular_unread", "zip_nested"):
        if k in payload:
            extra[k] = payload[k]
    return extra


def bad_readers_and_covered(reader_log):
    bad = {}
    covered = {}
    for group in reader_log or []:
        for ent in group:
            if not isinstance(ent, dict):
                continue
            if ent.get("applicable") and ent.get("outcome") not in ("ok", "skipped"):
                bad[ent["reader"]] = ent["outcome"]
            cb = ent.get("covered_by")
            if cb and ent.get("applicable") and ent.get("outcome") not in ("ok", "skipped"):
                covered[ent["reader"]] = cb
    return bad, covered


def _rc_path_classes_det5(rid, det5):
    ps = [p for p in det5._P.get(str(rid).casefold(), []) if p[0].exists()]
    _rp_order, by_rp = det5._group_paths_by_realpath(ps)
    classes = []
    for rp in sorted(by_rp.keys()):
        rep = by_rp[rp][0]
        classes.append(det5._path_rowcount_class(rep[0]))
    return classes


def compact_det5_result(rid, fam, side, ret, det5):
    rid_s, payload, status, elapsed, _pbb, _pall = ret
    rec = {
        "id12": id12(rid_s),
        "side": side,
        "family": str(fam),
        "status": status,
        "elapsed": float(elapsed),
        "reader_fail": 0,
        "rc_checked": 0,
        "rc_short": 0,
        "rc_class_checked": {},
        "rc_class_unchecked": {},
        "rc_path_class": [],
        "reader_outcomes": {},
        "reader_log": [],
    }
    if payload:
        rec["reader_fail"] = int(payload.get("reader_fail", 0))
        rec["rc_checked"] = int(payload.get("rc_checked", 0))
        rec["rc_short"] = int(payload.get("rc_short", 0))
        rec["rc_class_checked"] = dict(payload.get("rc_class_checked") or {})
        rec["rc_class_unchecked"] = dict(payload.get("rc_class_unchecked") or {})
        rec["reader_outcomes"] = dict(payload.get("reader_outcomes") or {})
        rec["reader_log"] = sanitize_reader_log(payload.get("reader_log"))
        rec["rc_path_class"] = _rc_path_classes_det5(rid_s, det5)
        rec["n"] = int(payload.get("n", 0))
        rec["nsum"] = int(payload.get("nsum", 0))
        rec.update(copy_zip_meta_from_payload(payload))
    return rec


def _rc_path_classes_verify4(rid, verify4):
    entries = sorted(verify4._PM.get(str(rid).casefold(), ()))
    rp_order, by_rp = verify4._group_scan_paths([(p, tag) for p, tag in entries if os.path.exists(p)])
    classes = []
    for rp in rp_order:
        rep_p, _rep_tag = by_rp[rp][0]
        classes.append(verify4._path_rowcount_class(rep_p))
    return classes


def _verify4_status(ret, verify4):
    if verify4._ALARM_FIRED:
        return "timeout"
    if verify4._vmpeak_over_as_threshold():
        return "oom"
    _rid, _rows, _tabs, _cols, ok, nread, *_rest = ret
    if ok and nread:
        return "ok"
    if not ok or nread == 0:
        return "unread"
    return "ok"


def compact_verify4_result(rid, fam, side, ret, meta, verify4):
    rid_s, _rows, _tabs, _cols, ok, _nread, _nprep, _c26, elapsed, _pall, rc_checked, rc_short, nsum = ret
    status = _verify4_status(ret, verify4)
    if status == "ok" and not ok:
        status = "unread"
    meta = meta or {}
    reader_log = sanitize_reader_log(meta.get("reader_log"))
    rec = {
        "id12": id12(rid_s),
        "side": side,
        "family": str(fam),
        "status": status,
        "elapsed": float(elapsed),
        "reader_fail": int(meta.get("reader_fail", 0)),
        "rc_checked": int(rc_checked),
        "rc_short": int(rc_short),
        "rc_class_checked": dict(meta.get("rc_class_checked") or {}),
        "rc_class_unchecked": dict(meta.get("rc_class_unchecked") or {}),
        "rc_path_class": _rc_path_classes_verify4(rid_s, verify4),
        "reader_outcomes": dict(meta.get("reader_outcomes") or {}),
        "reader_log": reader_log,
        "nsum": int(nsum),
    }
    rec.update(copy_zip_meta_from_payload(meta))
    return rec


def record_issue_kinds(rec):
    kinds = []
    if rec.get("status") != "ok":
        kinds.append("status")
    if int(rec.get("reader_fail", 0)) > 0:
        kinds.append("reader_fail")
    if int(rec.get("rc_short", 0)) > 0:
        kinds.append("rc_short")
    if rec.get("rc_class_unchecked"):
        kinds.append("rc_unchecked")
    return kinds


def issue_entries_for_record(rec):
    kinds = record_issue_kinds(rec)
    if not kinds:
        return []
    bad, covered = bad_readers_and_covered(rec.get("reader_log"))
    entries = []
    for kind in kinds:
        if kind == "status":
            classes = [rec.get("status")]
        elif kind == "rc_unchecked":
            classes = sorted(rec.get("rc_class_unchecked") or {})
        else:
            classes = []
        entries.append(
            {
                "id12": rec["id12"],
                "side": rec["side"],
                "family": rec["family"],
                "kind": kind,
                "classes": classes,
                "bad_readers": dict(bad),
                "covered": dict(covered),
            }
        )
    return entries


def trainside_dropped_families(records, trainside):
    by_fam = collections.defaultdict(list)
    for rec in records:
        if rec["side"] != "T":
            continue
        by_fam[rec["family"]].append(rec)
    dropped = []
    for fam in sorted(trainside):
        members = by_fam.get(str(fam), [])
        if not members:
            continue
        reasons = set()
        for rec in members:
            if rec.get("status") != "ok":
                reasons.add("status")
            if int(rec.get("reader_fail", 0)) > 0:
                reasons.add("reader_fail")
            if int(rec.get("rc_short", 0)) > 0:
                reasons.add("rc_short")
        if reasons:
            dropped.append({"family": str(fam), "reasons": sorted(reasons)})
    return dropped


def summarize_records(records, deferred, wall_s, engine, code_sha, trainside, exclusions=None):
    by_side = collections.defaultdict(list)
    for rec in records:
        by_side[rec["side"]].append(rec)

    counts = {}
    for side in ("H", "T"):
        rs = by_side.get(side, [])
        c = collections.Counter()
        c["records"] = len(rs)
        rc_unchecked_by_class = collections.Counter()
        reader_hist = collections.Counter()
        reader_covered_hist = collections.Counter()
        for rec in rs:
            st = rec.get("status", "unread")
            if st == "ok":
                c["ok"] += 1
            elif st == "timeout":
                c["timeout"] += 1
            elif st == "oom":
                c["oom"] += 1
            elif st == "unread":
                c["unread"] += 1
            else:
                c["unread"] += 1
            if int(rec.get("reader_fail", 0)) > 0:
                c["reader_fail"] += 1
            if int(rec.get("rc_short", 0)) > 0:
                c["rc_short"] += 1
            for cls, n in (rec.get("rc_class_unchecked") or {}).items():
                if int(n) > 0:
                    rc_unchecked_by_class[cls] += 1
            for group in rec.get("reader_log") or []:
                for ent in group:
                    if not ent.get("applicable"):
                        continue
                    reader_hist[(ent["reader"], ent["outcome"])] += 1
                    if ent.get("outcome") != "ok":
                        reader_covered_hist[(ent["reader"], ent["outcome"], ent.get("covered_by"))] += 1
        counts[side] = dict(c)
        counts[side]["rc_class_unchecked"] = dict(sorted(rc_unchecked_by_class.items()))
        counts[side]["reader_outcome_hist"] = {
            "%s|%s" % (a, b): n for (a, b), n in sorted(reader_hist.items())
        }
        counts[side]["reader_covered_hist"] = {
            "%s|%s|%s" % (a, b, c): n for (a, b, c), n in sorted(reader_covered_hist.items())
        }

    issues = []
    for rec in records:
        issues.extend(issue_entries_for_record(rec))
    issues.sort(key=lambda x: (x["side"], x["kind"], x["id12"]))

    ts_drop = trainside_dropped_families(records, trainside)

    return {
        "engine": engine,
        "code_sha256": code_sha,
        "exclusions": exclusions,
        "wall_seconds": wall_s,
        "counts_by_side": counts,
        "issues": issues,
        "trainside_families_dropped": ts_drop,
        "deferred": deferred,
    }


def assert_record_safe(rec):
    for k in rec:
        if k in FORBIDDEN_RECORD_KEYS:
            raise ValueError("forbidden key %s" % k)
        if k.startswith("path"):
            raise ValueError("forbidden key %s" % k)


def merge_prescan(det5_dir, v4_dir):
    with open(os.path.join(det5_dir, "summary.json")) as f:
        s_det = json.load(f)
    with open(os.path.join(v4_dir, "summary.json")) as f:
        s_v4 = json.load(f)
    det_recs = _load_records_jsonl(os.path.join(det5_dir, "records.jsonl"))
    v4_recs = _load_records_jsonl(os.path.join(v4_dir, "records.jsonl"))
    by_d = {r["id12"]: r for r in det_recs}
    by_v = {r["id12"]: r for r in v4_recs}
    all_ids = sorted(set(by_d) | set(by_v))

    def trip(r):
        if r is None:
            return (True, True, "missing")
        return (
            int(r.get("reader_fail", 0)) > 0,
            int(r.get("rc_short", 0)) > 0,
            r.get("status"),
        )

    disagree = []
    for i12 in all_ids:
        td = trip(by_d.get(i12))
        tv = trip(by_v.get(i12))
        if td != tv:
            disagree.append(
                {
                    "id12": i12,
                    "det5": {"reader_fail": td[0], "rc_short": td[1], "status": td[2]},
                    "verify4": {"reader_fail": tv[0], "rc_short": tv[1], "status": tv[2]},
                }
            )

    issue_index = collections.defaultdict(set)
    for eng, issues in (("det5", s_det.get("issues") or []), ("verify4", s_v4.get("issues") or [])):
        for iss in issues:
            key = (iss["id12"], iss["kind"])
            issue_index[key].add(eng)
    combined = []
    seen = set()
    for eng, issues in (("det5", s_det.get("issues") or []), ("verify4", s_v4.get("issues") or [])):
        for iss in issues:
            key = (iss["id12"], iss["kind"], eng)
            if key in seen:
                continue
            seen.add(key)
            combined.append({**iss, "engines": sorted(issue_index[(iss["id12"], iss["kind"])])})
    combined.sort(key=lambda x: (x["side"], x["kind"], x["id12"]))

    dh_ids = set()
    for s in (s_det, s_v4):
        for d in s.get("deferred") or []:
            if d.get("side") == "H":
                dh_ids.add(d["id12"])
    deferred_hold = len(dh_ids)

    n_issue_records = len({iss["id12"] for iss in combined})
    clean = (
        not (s_det.get("issues") or [])
        and not (s_v4.get("issues") or [])
        and not disagree
        and deferred_hold == 0
    )
    line = (
        "PRESCAN_CLEAN"
        if clean
        else "PRESCAN_ISSUES n_issue_records=%d n_disagree=%d deferred_hold=%d"
        % (n_issue_records, len(disagree), deferred_hold)
    )

    return {
        "det5_summary": s_det,
        "verify4_summary": s_v4,
        "disagree": disagree,
        "combined_issues": combined,
        "status_line": line,
        "clean": clean,
    }


def _load_records_jsonl(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


# --- multiprocessing workers (module-level for pickling) ---

_PSCAN = {}


def _init_det5_worker(outdir, big=False):
    import g2_det5 as det5

    if big:
        det5._worker_init(None, None, None, outdir, det5._RECORD_LIMIT_BIG_S, det5._AS_LIMIT_BIG)
    else:
        det5._worker_init(None, None, None, outdir)
    _PSCAN["det5"] = det5


def _task_det5(item):
    rid, fam, side = item
    det5 = _PSCAN["det5"]
    ret = det5.read_open_budgeted(rid, need_prim=False)
    return compact_det5_result(rid, fam, side, ret, det5)


def _init_verify4_worker(outdir, big=False):
    import g2_verify4 as verify4

    v4meta = os.path.join(outdir, "v4meta")
    os.makedirs(v4meta, mode=0o700, exist_ok=True)
    if big:
        verify4._worker_init(None, None, None, verify4._RECORD_LIMIT_BIG_S, verify4._AS_LIMIT_BIG)
    else:
        verify4._worker_init(None, None, None)
    verify4._VERIFY_RD = v4meta
    _PSCAN["verify4"] = verify4
    _PSCAN["v4meta"] = v4meta


def _task_verify4(item):
    rid, fam, side = item
    verify4 = _PSCAN["verify4"]
    v4meta = _PSCAN["v4meta"]
    ret = verify4.scan_budgeted(rid, need_prim=False)
    meta = verify4._load_scan_meta(v4meta, rid)
    return compact_verify4_result(rid, fam, side, ret, meta, verify4)


def run_prescan_engine(engine, sf, tp, up, outdir, workers, include_oversize, only_ids):
    _ = up  # record list matches det5.main; units not loaded
    import g2_det5 as det5

    if engine == "verify4":
        import g2_verify4 as verify4
    else:
        verify4 = None

    orecs, fam_of, hold, trainside = build_open_records(sf, tp)
    if only_ids:
        want = set(only_ids)
        orecs = [r for r in orecs if id12(r) in want]

    if engine == "det5":
        pmap = det5.paths()
        oversize = {rid for rid in orecs if det5._record_oversize(rid, pmap)}
    else:
        pmap = verify4.pmap()
        oversize = {rid for rid in orecs if verify4._record_oversize(rid, pmap)}
    deferred = []
    run_recs = list(orecs)
    if not include_oversize:
        run_recs = [r for r in orecs if r not in oversize]
        for rid in orecs:
            if rid not in oversize:
                continue
            fam = fam_of[rid]
            side = "H" if fam in hold else "T"
            deferred.append(
                {
                    "id12": id12(rid),
                    "side": side,
                    "family": str(fam),
                    "zip_census": deferred_zip_census(
                        rid, pmap, det5_paths=(engine == "det5")
                    ),
                }
            )

    t0 = time.time()
    tasks = [(rid, fam_of[rid], "H" if fam_of[rid] in hold else "T") for rid in run_recs]
    if engine == "det5":
        init_fn = _init_det5_worker
        task_fn = _task_det5
    else:
        init_fn = _init_verify4_worker
        task_fn = _task_verify4

    v4meta = os.path.join(outdir, "v4meta")
    if engine == "verify4":
        os.makedirs(v4meta, mode=0o700, exist_ok=True)

    records = []
    import g2_budget

    # D011-32/33: oversize records use big limits; pool 1 unless shared budget enables up to 8 concurrent.
    big_tasks = [t for t in tasks if t[0] in oversize]
    small_tasks = [t for t in tasks if t[0] not in oversize]
    big_pool_n = min(8, len(big_tasks)) if g2_budget.enabled() else 1
    pools = []
    if small_tasks:
        pools.append((Pool(workers, maxtasksperchild=1, initializer=init_fn, initargs=(outdir, False)), small_tasks))
    if big_tasks:
        pools.append((Pool(big_pool_n, maxtasksperchild=1, initializer=init_fn, initargs=(outdir, True)), big_tasks))
    iters = [pool.imap_unordered(task_fn, tl, chunksize=1) for pool, tl in pools]
    import threading as _th

    lock = _th.Lock()

    def _drain(it):
        for rec in it:
            assert_record_safe(rec)
            with lock:
                records.append(rec)
                if len(records) % 50 == 0 or len(records) == len(tasks):
                    print("progress %d/%d %.0fs" % (len(records), len(tasks), time.time() - t0), flush=True)

    ths = [_th.Thread(target=_drain, args=(it,)) for it in iters]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    for pool, _tl in pools:
        pool.close()
        pool.join()
    if len(records) != len(tasks):
        raise RuntimeError("prescan lost records")

    records.sort(key=lambda r: r["id12"])
    wall_s = time.time() - t0
    summary = summarize_records(
        records,
        deferred,
        wall_s,
        engine,
        engine_code_sha256(engine),
        trainside,
        _exclusion_summary_meta(_load_g2_exclusion()),
    )
    _write_jsonl(os.path.join(outdir, "records.jsonl"), records)
    _write_json(os.path.join(outdir, "summary.json"), summary)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description="G2 reader-coverage prescan")
    ap.add_argument("--engine", choices=("det5", "verify4"))
    ap.add_argument("--sf")
    ap.add_argument("--tp")
    ap.add_argument("--up")
    ap.add_argument("--out")
    ap.add_argument("--workers", type=int, default=48)
    ap.add_argument("--include-oversize", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated id12 list")
    ap.add_argument("--merge", nargs=2, metavar=("OUTDIR_DET5", "OUTDIR_V4"))
    ap.add_argument("positional", nargs="*")
    args = ap.parse_args(argv)

    if args.merge:
        merged = merge_prescan(args.merge[0], args.merge[1])
        out_path = args.out or "merged_prescan.json"
        parent = os.path.dirname(os.path.abspath(out_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        _write_json(out_path, {k: v for k, v in merged.items() if k not in ("status_line", "clean")})
        print(merged["status_line"], flush=True)
        return 0

    if not args.engine or not args.sf or not args.tp or not args.up or not args.out:
        ap.error("--engine --sf --tp --up --out required unless --merge")
    _mkdir_out(args.out)
    only = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else None
    run_prescan_engine(
        args.engine,
        args.sf,
        args.tp,
        args.up,
        args.out,
        args.workers,
        args.include_oversize,
        only,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
