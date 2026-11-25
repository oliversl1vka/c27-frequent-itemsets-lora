"""D011-15 G2 deterministic checks v5: union of det3/det4/v5-canon keys (D1/D2), D4 column keys, D5 staging filter, D7 limits/progress.
Usage: g2_det5.py split_families.json train_pilot_assigned.json units.jsonl OUTDIR   (OUTDIR must not exist or be empty)"""
import os, sys, json, hashlib, collections, zipfile, re, unicodedata, secrets, glob, signal, resource, time, threading, csv, gzip
import decimal
from decimal import Decimal, InvalidOperation
from pathlib import Path
from multiprocessing import Pool, Manager, TimeoutError as MPTimeoutError

sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src"))
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_bundle as BB
from c27.parse import parse_dsld_label, parse_fdc_ingredients
import g2_det3 as D3
import g2_det4 as D4
import g2_prep_det
import g2_readers_g2 as RG
import g2_budget

H = os.path.expanduser("~/c27_data")
MISSING = D4.MISSING
NUM = D4.NUM
THOU = D4.THOU
SPTHOU = D4.SPTHOU
EUTHOU = D4.EUTHOU
EUDEC = D4.EUDEC
MINUS5 = dict.fromkeys(map(ord, "\u2212\u2010\u2011\u2012\u2013\u2014\ufe63\uff0d"), "-")
_APOST_THOU = re.compile(r"^[-+]?\d{1,3}('\d{3})+([.,]\d+)?$")
_APOST_TO_ASCII = str.maketrans(
    {0x2019: "'", 0x02BC: "'", 0x2032: "'", 0x2018: "'", 0xFF07: "'"}
)
_RECORD_LIMIT_S = 2700
_ROWCOUNT_TOL = 10
_WATCH_GRACE_S = 60
_TASK_POLL_S = 5
_RESULT_GRACE_S = 300
_TASK_TIMEOUT_S = _RECORD_LIMIT_S + _WATCH_GRACE_S + 60
_COLLECT_WALL_CAP_S = 8 * 3600
_NOT_STARTED_LIMIT_S = 900
_COLLECT_STATS = {"never_started": 0}
_AS_LIMIT = 48 * (1024 ** 3)
OVERSIZE_MEMBER_BYTES = 1024 ** 3
_RECORD_LIMIT_BIG_S = 8 * 3600  # D011-32: 8 h wall for oversize records run alone
_AS_LIMIT_BIG = 384 * (1024 ** 3)  # D011-32: oversize-only AS, run alone
_TASK_TIMEOUT_BIG_S = _RECORD_LIMIT_BIG_S + _WATCH_GRACE_S + 60


def _phase2_wall_cap_s(n):
    per = _TASK_TIMEOUT_BIG_S + _RESULT_GRACE_S
    return max(_COLLECT_WALL_CAP_S, n * per)
_WORKER_RECORD_LIMIT_S = _RECORD_LIMIT_S
_ALARM_FIRED = False

_ACTIVE = None
_STARTED = None
_ACTIVE_LOCK = None
_OUTDIR = None


def _num(s):
    if NUM.fullmatch(s):
        try:
            # Explicit context (independent of the caller's global context). prec=15 significant digits
            # merges binary-float export artifacts (0.30000000000000004 ~ 0.3, 1.0000000000000001 ~ 1);
            # over-merging only makes the gate stricter (hunt 5 H5-2/H5-3).
            ctx = decimal.Context(
                prec=15,
                rounding=decimal.ROUND_HALF_EVEN,
                Emax=decimal.MAX_EMAX,
                Emin=decimal.MIN_EMIN,
            )
            d = Decimal(s).normalize(ctx)
            # Bounded expansion: huge exponents keep a canonical scientific form (no multi-GB strings).
            if d.is_finite() and abs(d.adjusted()) > 1000:
                return str(d).lower()
            s = format(d, "f")
            if "." in s:
                s = s.rstrip("0").rstrip(".")
            if s in ("-0", "+0"):
                s = "0"
        except (InvalidOperation, ValueError):
            pass
    return s


def cnorm5(v, eu=False):
    """v5 canon: collapse whitespace first, then SPTHOU/apostrophe thousands; minus only when numeric (D2)."""
    s = unicodedata.normalize("NFKC", str(v)).strip().strip("'\"").strip()
    s = re.sub(r"\s+", " ", s).casefold()
    s_ap = s.translate(_APOST_TO_ASCII)
    if _APOST_THOU.fullmatch(s_ap):
        s = s_ap.replace("'", "")
    s2 = s.translate(MINUS5)
    if s2 != s:
        if any(ch.isdigit() for ch in s2):
            s = s2
    if SPTHOU.fullmatch(s):
        s = re.sub(r"[ \u00a0\u202f\u2009]", "", s)
    if not eu:
        if THOU.fullmatch(s):
            s = s.replace(",", "")
    else:
        if EUTHOU.fullmatch(s):
            s = s.replace(".", "").replace(",", ".")
        elif EUDEC.fullmatch(s):
            s = s.replace(",", ".")
        elif THOU.fullmatch(s):
            s = s.replace(",", "")
    return _num(s)


from canon_memo import memo_canon

cnorm5 = memo_canon(cnorm5)


def hk(s):
    return hashlib.sha256(s.encode("utf-8", "replace")).digest()[:16]


def gtins(x):
    return D4.gtins(x)


def gkey(g):
    return D4.gkey(g)


def _rowkeys_v5(rows):
    keys, vocab = set(), 0
    for row in rows:
        for eu in (False, True):
            cells = sorted(c for c in (cnorm5(x, eu) for x in row if x is not None) if c not in MISSING)
            if len(cells) <= 2:
                vocab += not eu
                continue
            keys.add(hk("row\x1f" + "\x1f".join(cells)))
    return keys, vocab


def _tablekeys_v5(rows):
    return _tablekeys_v5_eu(rows, False) | _tablekeys_v5_eu(rows, True)


def _tablekeys_v5_eu(rows, eu):
    R = [[("" if x is None else cnorm5(x, eu)) for x in r] for r in rows]
    canon = hk("tab\x1f" + "\n".join(sorted("\x1f".join(sorted(r)) for r in R)))
    ncol = max((len(r) for r in R), default=0)
    cols = [sorted(r[j] if j < len(r) else "" for r in R) for j in range(ncol)]
    colset = hk("col\x1f" + "|".join(sorted(hk("\x1f".join(c)).hex() for c in cols)))
    return {canon, colset} if (len(R) >= 3 and ncol >= 2) else set()


def _txkeys_v5(cap, full):
    out = set()
    for L in (cap, full):
        for eu in (False, True):
            s = sorted({cnorm5(x, eu) for x in L} - MISSING)
            if len(s) >= 3:
                out.add(hk("tx\x1f" + "\x1f".join(s)))
    return out


def union_rowkeys(rows):
    k3, v3 = D3.rowkeys(rows)
    k4, v4 = D4.rowkeys(rows)
    k5, v5 = _rowkeys_v5(rows)
    return k3 | k4 | k5, max(v3, v4, v5)


def union_tablekeys(rows):
    return D3.tablekeys(rows) | D4.tablekeys(rows) | _tablekeys_v5(rows)


def union_txkeys(cap, full):
    return D3.txkeys(cap, full) | D4.txkeys(cap, full) | _txkeys_v5(cap, full)


rowkeys = union_rowkeys
tablekeys = union_tablekeys
txkeys = union_txkeys


def colkeys_from_rows(rows):
    """Per-column value-multiset keys (columns with >=3 distinct non-missing values), v5 canon US+EU."""
    if not rows:
        return set()
    ncol = max(len(r) for r in rows)
    out = set()
    for j in range(ncol):
        for eu in (False, True):
            vals = set()
            for r in rows:
                if j < len(r) and r[j] is not None:
                    c = cnorm5(r[j], eu)
                    if c not in MISSING:
                        vals.add(c)
            if len(vals) >= 3:
                out.add(hk("colv\x1f" + "\x1f".join(sorted(vals))))
    return out


def union_colkeys_from_rowsets(*rowsets):
    out = set()
    for rows in rowsets:
        if rows:
            out |= colkeys_from_rows(rows)
    return out


def hold_cols_for_aggregate(nread, nprep, cols):
    """HOLD contributes D4 column keys only for unprepped open reads."""
    if nread > 0 and nprep == 0:
        return cols or set()
    return set()


def trainside_cols_for_aggregate(cols):
    """TRAIN open records always contribute column keys (raw and prepped tables)."""
    return cols or set()


def trainside_open_drop_reasons(tt, th, kt, kh, tc, ch):
    """Pure drop reasons for trainside open families (row/table/col overlap with hold)."""
    why = set()
    if tt & th:
        why.add("table")
    if kt & kh:
        why.add("row")
    if tc & ch:
        why.add("col")
    return why


def paths():
    return D4.paths()


def readers(pth):
    return D4.readers(pth)


def primary_ok(pth):
    return D4.primary_ok(pth)


_W2_APPLICABLE_EXTS = frozenset({".csv", ".tsv", ".txt", ".arff", ".data", ".dat"})
_W2_NEVER_EXTS = frozenset(
    {".pq", ".parquet", ".zip", ".xlsx", ".xls", ".json", ".feather", ".sav", ".dta"}
)
_READER_APPLICABLE = (
    ("w2", "raw delimited: .csv .tsv .txt .arff .data .dat and unknown/empty ext; not pq parquet zip xlsx xls json feather sav dta gz(binary inner)"),
    ("tbl", "all paths except .zip"),
    ("fb", "all paths"),
    ("tol", "inner ext .csv .tsv .txt only; runs when triggered (BB non-ok or disagreeing ok row counts) else outcome skipped"),
    ("arff", "inner ext .arff, or .zip with arff members; always runs when applicable"),
    ("zipm", "outer ext .zip only; always runs when applicable"),
)
_TOL_APPLICABLE_EXTS = frozenset({".csv", ".tsv", ".txt"})
_TABULAR_ZIP_EXTS = frozenset({".csv", ".tsv", ".txt", ".dat", ".data", ".xlsx", ".xls", ".arff", ".json"})


def _path_ext_inner(path):
    name = Path(path).name.casefold()
    if name.endswith(".gz"):
        inner = name[:-3]
        return Path(name).suffix.casefold(), Path(inner).suffix.casefold(), True
    ext = Path(name).suffix.casefold()
    return ext, ext, False


def reader_applicable(reader, path):
    outer, inner, is_gz = _path_ext_inner(path)
    if reader == "fb":
        return True
    if reader == "tbl":
        return outer != ".zip"
    if reader == "w2":
        # Spec (D011-25 common table): applicable to the delimited set AND to unknown/empty extensions;
        # only the listed binary/structured formats are exempt.
        ext = inner if is_gz else outer
        return ext not in _W2_NEVER_EXTS
    if reader == "tol":
        ext = inner if is_gz else outer
        return ext in _TOL_APPLICABLE_EXTS
    if reader == "arff":
        ext = inner if is_gz else outer
        if ext == ".arff":
            return True
        if outer == ".zip":
            key = str(path)
            if key not in _ARFF_ZIP_APPLICABLE:
                try:
                    _ARFF_ZIP_APPLICABLE[key] = bool(RG.arff_members(path))
                except Exception:
                    _ARFF_ZIP_APPLICABLE[key] = True
            return _ARFF_ZIP_APPLICABLE[key]
        return False
    if reader == "zipm":
        return outer == ".zip"
    raise ValueError(reader)


# Per-process memo of "zip has arff members" (bool only; avoids re-reading members on every applicability call).
_ARFF_ZIP_APPLICABLE = {}


def _path_rowcount_class(path):
    outer, inner, is_gz = _path_ext_inner(path)
    ext = inner if is_gz else outer
    if ext in _TOL_APPLICABLE_EXTS:
        return "csv"
    if ext in (".pq", ".parquet"):
        return "parquet"
    if ext == ".arff":
        return "arff"
    if outer == ".zip":
        return "zip"
    return "other"


def _extension_class(path):
    outer, inner, is_gz = _path_ext_inner(path)
    if is_gz:
        return "gzip"
    ext = outer
    if ext == ".zip":
        return "zip"
    if ext in (".pq", ".parquet"):
        return "parquet"
    if ext in (".xlsx", ".xls"):
        return "ole2"
    if ext in (".csv", ".tsv", ".txt", ".arff", ".data", ".dat", ".json"):
        return "text"
    return "binary"


def _magic_ext_mismatch(path):
    try:
        head = Path(path).read_bytes()[:4096]
    except OSError:
        return None
    magic = RG._magic_class(head)
    extc = _extension_class(path)
    if magic == extc:
        return None
    return extc, magic


def _outcome_label(hr, exc):
    if exc is not None:
        return f"exc:{type(exc).__name__}"
    if hr is None or not hr[1]:
        return "empty"
    return "ok"


def _read_reader_once(fn, path):
    try:
        return fn(path), None
    except (MemoryError, TimeoutError):
        raise
    except Exception as e:
        return None, e


def _read_reader_retry(reader, fn, path):
    applicable = reader_applicable(reader, path)
    hr, exc = _read_reader_once(fn, path)
    outcome = _outcome_label(hr, exc)
    retried = False
    if applicable and outcome != "ok":
        retried = True
        hr2, exc2 = _read_reader_once(fn, path)
        if exc2 is not None:
            hr, exc, outcome = None, exc2, f"exc:{type(exc2).__name__}"
        else:
            hr, exc, outcome = hr2, None, _outcome_label(hr2, None)
    return hr, outcome, applicable, retried, exc


def _read_tol_once(path):
    try:
        raw = RG.open_bytes(path)
        txt = RG.decode_text(raw)
        name = os.path.basename(str(path))
        variants, header_consumed, mode = RG.read_tolerant_text(txt, name)
        return variants, header_consumed, mode, None
    except (MemoryError, TimeoutError):
        raise
    except Exception as e:
        return None, True, "delim", e


def _tol_triggered(path, outcomes, bb_hrs):
    if not reader_applicable("tol", path):
        return False
    for rd in ("w2", "tbl", "fb"):
        if reader_applicable(rd, path) and outcomes[rd] != "ok":
            return True
    ok_counts = []
    for rd in ("w2", "tbl", "fb"):
        if reader_applicable(rd, path) and outcomes[rd] == "ok":
            hr = bb_hrs.get(rd)
            if hr is not None and hr[1]:
                ok_counts.append(len(hr[1]))
    return len(ok_counts) >= 2 and len(set(ok_counts)) > 1


def _read_tol_retry(path, triggered):
    applicable = reader_applicable("tol", path)
    if not applicable:
        return None, "skipped", applicable, False, None, True, "delim"
    if not triggered:
        return None, "skipped", applicable, False, None, True, "delim"
    variants, header_consumed, mode, exc = _read_tol_once(path)
    if exc is not None:
        outcome = f"exc:{type(exc).__name__}"
        retried = False
        if applicable and outcome != "ok":
            retried = True
            variants2, hc2, mode2, exc2 = _read_tol_once(path)
            if exc2 is not None:
                variants, exc, outcome = None, exc2, f"exc:{type(exc2).__name__}"
                header_consumed, mode = True, "delim"
            else:
                variants, exc, outcome = variants2, None, "ok" if variants2 else "empty"
                header_consumed, mode = hc2, mode2
        return variants, outcome, applicable, retried, exc, header_consumed, mode
    outcome = "ok" if variants else "empty"
    retried = False
    if applicable and outcome != "ok":
        retried = True
        variants2, hc2, mode2, exc2 = _read_tol_once(path)
        if exc2 is not None:
            variants, exc, outcome = None, exc2, f"exc:{type(exc2).__name__}"
            header_consumed, mode = True, "delim"
        else:
            variants, exc, outcome = variants2, None, "ok" if variants2 else "empty"
            header_consumed, mode = hc2, mode2
    return variants, outcome, applicable, retried, exc, header_consumed, mode


def _read_arff_once(path):
    try:
        return RG.read_arff_path(path), None
    except (MemoryError, TimeoutError):
        raise
    except Exception as e:
        return None, e


def _read_arff_retry(path):
    applicable = reader_applicable("arff", path)
    if not applicable:
        return None, "skipped", applicable, False, None
    tables, exc = _read_arff_once(path)
    if exc is not None:
        outcome = f"exc:{type(exc).__name__}"
        retried = False
        if applicable and outcome != "ok":
            retried = True
            tables2, exc2 = _read_arff_once(path)
            if exc2 is not None:
                tables, exc, outcome = None, exc2, f"exc:{type(exc2).__name__}"
            else:
                tables, exc, outcome = tables2, None, "ok" if tables2 else "empty"
        return tables, outcome, applicable, retried, exc
    outcome = "ok" if tables else "empty"
    retried = False
    if applicable and outcome != "ok":
        retried = True
        tables2, exc2 = _read_arff_once(path)
        if exc2 is not None:
            tables, exc, outcome = None, exc2, f"exc:{type(exc2).__name__}"
        else:
            tables, exc, outcome = tables2, None, "ok" if tables2 else "empty"
    return tables, outcome, applicable, retried, exc


def _read_zipm_once(path, on_table=None):
    try:
        return RG.read_zipm(path, BB.TEXT_EXT, BB.SKIP_NAME_PARTS, on_table=on_table), None
    except (MemoryError, TimeoutError):
        raise
    except Exception as e:
        return None, e


def _read_zipm_retry(path, on_table=None, on_retry=None):
    """D011-27 B5: exc:member is a deterministic per-member verdict (every member class is counted), so it is not
    retried (a retry doubled the wall of the largest failing records); exceptions and other outcomes retry once.
    on_retry() is called before a retry so a streaming caller can reset what it collected."""
    applicable = reader_applicable("zipm", path)
    if not applicable:
        return None, "skipped", applicable, False, None
    zm, exc = _read_zipm_once(path, on_table)
    if exc is not None:
        outcome = f"exc:{type(exc).__name__}"
        retried = False
        if applicable and outcome != "ok":
            retried = True
            if on_retry is not None:
                on_retry()
            zm2, exc2 = _read_zipm_once(path, on_table)
            if exc2 is not None:
                zm, exc, outcome = None, exc2, f"exc:{type(exc2).__name__}"
            else:
                zm, exc, outcome = zm2, None, zm2["outcome"] if zm2 else "empty"
        return zm, outcome, applicable, retried, exc
    outcome = zm["outcome"] if zm else "empty"
    retried = False
    if applicable and outcome not in ("ok", "skipped", "exc:member"):
        retried = True
        if on_retry is not None:
            on_retry()
        zm2, exc2 = _read_zipm_once(path, on_table)
        if exc2 is not None:
            zm, exc, outcome = None, exc2, f"exc:{type(exc2).__name__}"
        elif zm2:
            zm, exc, outcome = zm2, None, zm2["outcome"]
    return zm, outcome, applicable, retried, exc


def _aggregate_hash_triples(tables, hash_by_ck, pre_triples=None):
    """pre_triples (D011-27 B5): per-table (raw_h, prep_h, tabs_h) already computed while streaming zipm members."""
    empty_h = _hash_keyset(set())
    if not tables and not pre_triples:
        return empty_h, empty_h, empty_h
    raws, preps, tabss = [], [], []
    for raw_h, prep_h, tabs_h in pre_triples or []:
        raws.append(raw_h)
        preps.append(prep_h)
        tabss.append(tabs_h)
    for h, r in tables:
        if not r:
            continue
        ck = _hr_content_key(h, r)
        if ck in hash_by_ck:
            raw_h, prep_h, tabs_h = hash_by_ck[ck]
        else:
            raw_h, prep_h, tabs_h = _reader_hash_triple(h, r)
            hash_by_ck[ck] = (raw_h, prep_h, tabs_h)
        raws.append(raw_h)
        preps.append(prep_h)
        tabss.append(tabs_h)

    def _comb(xs):
        if not xs:
            return empty_h
        return hashlib.sha256("|".join(sorted(xs)).encode()).hexdigest()[:16]

    return _comb(raws), _comb(preps), _comb(tabss)


# open_l.tables.read_table's delimited width error (exact text; D011-26 coverage (a)).
_TBL_WIDTH_MSG = "delimited row width does not match header"


def _bb_coverage(
    path,
    outcomes,
    excs,
    tol_outcome,
    arff_outcome,
    arff_tables,
    tol_pad_rows=None,
    tol_header_consumed=True,
    zipm_outcome=None,
    zipm_members_ok=0,
):
    covered = {"w2": None, "tbl": None, "fb": None}
    outer, inner, is_gz = _path_ext_inner(path)
    delimited = (inner if is_gz else outer) in _TOL_APPLICABLE_EXTS
    tol_ok = tol_outcome == "ok"
    arff_ok = arff_outcome == "ok"
    indep = _independent_rowcount(path) if (delimited and tol_ok) else None
    tol_rows_ok = False
    if tol_ok and indep is not None:
        try:
            n_tol = tol_pad_rows if tol_pad_rows is not None else RG.tolerant_data_rows(path)
            need_tol = indep if not tol_header_consumed else indep - 1
            tol_rows_ok = n_tol >= need_tol
        except Exception:
            tol_rows_ok = False
    if delimited and tol_ok and tol_rows_ok:
        exc = excs.get("tbl")
        if reader_applicable("tbl", path) and outcomes["tbl"] != "ok":
            if isinstance(exc, ValueError) and str(exc) == _TBL_WIDTH_MSG:
                covered["tbl"] = "tol"
        if reader_applicable("w2", path) and outcomes["w2"] == "empty":
            covered["w2"] = "tol"
    if arff_ok and arff_tables:
        exc = excs.get("fb")
        if (
            reader_applicable("fb", path)
            and outcomes["fb"] != "ok"
            and isinstance(exc, ValueError)
            and str(exc) == "zip without text table"
        ):
            ok_lines = True
            try:
                member_bytes = {lbl: raw for lbl, raw in RG.arff_members(path)}
                for label, _h, rows in arff_tables:
                    raw = member_bytes.get(label)
                    if raw is None or len(rows) != RG.arff_data_lines(raw):
                        ok_lines = False
                        break
            except Exception:
                ok_lines = False
            if ok_lines:
                covered["fb"] = "arff"
    if (
        reader_applicable("fb", path)
        and outcomes["fb"] != "ok"
        and covered.get("fb") is None
        and isinstance(excs.get("fb"), ValueError)
        and str(excs.get("fb")) == "zip without text table"
        and zipm_outcome == "ok"
        and zipm_members_ok >= 1
    ):
        covered["fb"] = "zipm"
    return covered


def _reader_fail_count(path, outcomes, covered):
    n = 0
    for rd in ("w2", "tbl", "fb", "tol", "arff", "zipm"):
        if not reader_applicable(rd, path):
            continue
        o = outcomes[rd]
        if o in ("ok", "skipped"):
            continue
        if rd in covered and covered[rd]:
            continue
        n += 1
    return n


def _hash_keyset(keyset):
    return hashlib.sha256(b"".join(sorted(keyset))).hexdigest()[:16]


def _reader_hash_triple(h, r):
    raw_k, _ = union_rowkeys(r)
    tabs = union_tablekeys(r)
    prep_k = set()
    try:
        pt = g2_prep_det.prep_table_det(h, r, collections.Counter())
    except Exception:
        pt = None
    if pt:
        pk, _ = union_rowkeys(pt[1])
        prep_k = pk
        tabs = tabs | union_tablekeys(pt[1])
    return _hash_keyset(raw_k), _hash_keyset(prep_k), _hash_keyset(tabs)


def _path_rowcount_check(path, maxrows, outcomes, bb_hrs, arff_tables, tol_pad_rows=None, tol_header_consumed=True, zipm_meta=None):
    cls = _path_rowcount_class(path)
    bb_maxrows = max(
        (len(hr[1]) for hr in bb_hrs.values() if hr is not None and hr[1]),
        default=0,
    )
    if cls == "csv":
        indep = _independent_rowcount(path)
        if indep is None:
            return 0, 0
        need_bb = indep - 1
        bb_ok = bb_maxrows >= need_bb
        tol_ok = False
        if outcomes.get("tol") == "ok" and tol_pad_rows is not None:
            need_tol = indep if not tol_header_consumed else indep - 1
            tol_ok = tol_pad_rows >= need_tol
        if bb_ok or tol_ok:
            return 1, 0
        return 1, 1
    if cls == "parquet":
        try:
            n = RG.parquet_rows(path)
        except Exception:
            return 0, 0
        if maxrows < n:
            return 1, 1
        return 1, 0
    if cls == "arff":
        try:
            members = RG.arff_members(path)
        except Exception:
            return 0, 0
        for label, raw in members:
            n_lines = RG.arff_data_lines(raw)
            n_rows = 0
            if arff_tables:
                for lbl, _h, rows in arff_tables:
                    if lbl == label:
                        n_rows = len(rows)
                        break
            if n_rows != n_lines:
                return 1, 1
        return 1, 0
    if cls == "zip":
        zm = zipm_meta or {}
        ctr = zm.get("counters") or {}
        try:
            members = RG.arff_members(path)
        except Exception:
            members = []
        n_text = int(ctr.get("zipm_members_text", 0))
        n_arff = int(ctr.get("zipm_members_arff", 0))
        has_sheet_json = int(ctr.get("zipm_members_sheet", 0)) or int(ctr.get("zipm_members_json", 0))
        if not members and n_text == 0 and n_arff == 0:
            if has_sheet_json:
                return 0, 0
            if zm.get("outcome") == "skipped":
                return 0, 0
        if members:
            for label, raw in members:
                n_lines = RG.arff_data_lines(raw)
                n_rows = 0
                if arff_tables:
                    for lbl, _h, rows in arff_tables:
                        if lbl == label:
                            n_rows = len(rows)
                            break
                if n_rows != n_lines:
                    return 1, 1
        if zm.get("text_rowcount_bad"):
            return 1, 1
        if n_text == 0 and not members:
            if has_sheet_json:
                return 0, 0
            return 0, 0
        return 1, 0
    return 0, 0


def _zip_tabular_unread(path, zipm_meta, arff_tables, arff_outcome):
    if zipm_meta is None:
        return _zip_side_census_legacy(path, arff_tables, arff_outcome)
    tabular = set(zipm_meta.get("tabular_labels") or ())
    read_ok = set(zipm_meta.get("ok_tabular_labels") or ())
    if arff_outcome == "ok" and arff_tables:
        for label, _h, _r in arff_tables:
            read_ok.add(label)
    return len(tabular - read_ok)


def _zip_side_census_legacy(path, arff_tables, arff_outcome):
    read_labels = set()
    if arff_outcome == "ok" and arff_tables:
        for label, _h, _r in arff_tables:
            read_labels.add(label)
    census = RG.zip_member_census(path)
    tab_unread = 0
    z = zipfile.ZipFile(path)
    for info in z.infolist():
        if info.is_dir():
            continue
        ext = os.path.splitext(info.filename)[1].casefold()
        if ext not in _TABULAR_ZIP_EXTS:
            continue
        label = hashlib.sha256(info.filename.encode("utf-8")).hexdigest()[:12]
        if label not in read_labels:
            tab_unread += 1
    return census["members"], tab_unread, census["nested_archives"]


def _zip_side_census(path, zipm_meta, arff_tables, arff_outcome):
    census = RG.zip_member_census(path)
    tab_unread = _zip_tabular_unread(path, zipm_meta, arff_tables, arff_outcome)
    return census["members"], tab_unread, census["nested_archives"]


def _reader_outcomes_accum(outcomes, path, acc):
    for rd in ("w2", "tbl", "fb", "tol", "arff", "zipm"):
        o = outcomes[rd]
        if reader_applicable(rd, path):
            acc[f"{rd}:{o}"] += 1
        else:
            acc[f"na:{rd}:{o}"] += 1


def _san_info_counter_part(s):
    return re.sub(r"[^A-Za-z0-9_]", "_", s)


def _accumulate_reader_info_counters(C, sd, reader_outcomes):
    for k, v in reader_outcomes.items():
        if k.startswith("na:"):
            rest = k[3:]
            rd, _, out = rest.partition(":")
            ck = f"info_reader_na_{sd}_{_san_info_counter_part(rd)}_{_san_info_counter_part(out)}"
        else:
            rd, _, out = k.partition(":")
            ck = f"info_reader_{sd}_{_san_info_counter_part(rd)}_{_san_info_counter_part(out)}"
        C[ck] += v


def _apply_reader_fail_open(C, drop_fam, hold_reader_fail, rid, f, sd, t, s):
    if s in ("timeout", "oom", "unread") or t is None:
        return
    rf = int(t.get("reader_fail", 0))
    if rf <= 0:
        return
    if sd == "H":
        C["STOP_hold_reader_fail"] += 1
        bad = {}
        for ent in t.get("reader_log") or []:
            for rd in ent:
                if not isinstance(rd, dict):
                    continue
                if rd.get("applicable") and rd.get("outcome") != "ok":
                    bad[rd["reader"]] = rd["outcome"]
        hold_reader_fail.append(
            {
                "id12": hashlib.sha256(str(rid).encode()).hexdigest()[:12],
                "outcomes": bad,
            }
        )
    else:
        drop_fam[f].add("readerfail")


def _readers_tagged_full(pth):
    """Returns (readers list, primary chain, outcomes dict, retried dict)."""
    path = pth[0]
    bundle = _read_path_readers(pth, on_hr=None, hash_by_ck={})
    w2, tbl, fb = bundle["bb_hrs"]["w2"], bundle["bb_hrs"]["tbl"], bundle["bb_hrs"]["fb"]
    readers_out = []
    for hr in (w2, tbl, fb):
        if hr is not None and hr[1]:
            readers_out.append(hr)
    if pth[1] == "w2":
        chain = w2 if w2 is not None else fb
    else:
        chain = tbl if tbl is not None else fb
    return readers_out, chain, bundle["outcomes"], bundle["retried"]


def _read_path_readers(pth, on_hr=None, hash_by_ck=None):
    path = pth[0]
    if hash_by_ck is None:
        hash_by_ck = {}
    w2, ow, aw, rw, ew = _read_reader_retry("w2", BB.read_w2, path)
    if on_hr is not None and w2 is not None and w2[1]:
        on_hr(*w2)
    tbl, ot, at, rt, et = _read_reader_retry("tbl", BB.read_table, path)
    if on_hr is not None and tbl is not None and tbl[1]:
        on_hr(*tbl)
    fb, of, af, rf, ef = _read_reader_retry("fb", BB.read_fallback, path)
    if on_hr is not None and fb is not None and fb[1]:
        on_hr(*fb)
    bb_hrs = {"w2": w2, "tbl": tbl, "fb": fb}
    bb_outcomes = {"w2": ow, "tbl": ot, "fb": of}
    excs = {"w2": ew, "tbl": et, "fb": ef}
    triggered = _tol_triggered(path, bb_outcomes, bb_hrs)
    variants, otol, _at, rtol, _et, tol_header_consumed, tol_mode = _read_tol_retry(path, triggered)
    tol_tables = []
    tol_pad_rows = None
    if variants:
        for _variant, h, r in variants:
            if _variant == "pad":
                tol_pad_rows = len(r)
            tol_tables.append((h, r))
            if on_hr is not None:
                on_hr(h, r)
    arff_tables, oarff, _aa, r_arff, _ea = _read_arff_retry(path)
    if arff_tables and on_hr is not None:
        for _label, h, r in arff_tables:
            on_hr(h, r)
    zipm_tables = []
    zipm_triples = []
    if on_hr is not None:
        # D011-27 B5: stream zipm member tables into on_hr (peak memory = one member) and keep only hash triples.
        def _zipm_on_table(_label, h, r):
            on_hr(h, r)
            ck = _hr_content_key(h, r)
            if ck not in hash_by_ck:
                hash_by_ck[ck] = _reader_hash_triple(h, r)
            zipm_triples.append(hash_by_ck[ck])

        zipm_meta, ozm, _az, rzipm, _ez = _read_zipm_retry(path, _zipm_on_table, zipm_triples.clear)
    else:
        zipm_meta, ozm, _az, rzipm, _ez = _read_zipm_retry(path)
        if zipm_meta:
            for _label, h, r in zipm_meta.get("tables") or []:
                zipm_tables.append((h, r))
    if pth[1] == "w2":
        chain = w2 if w2 is not None else fb
    else:
        chain = tbl if tbl is not None else fb
    outcomes = {**bb_outcomes, "tol": otol, "arff": oarff, "zipm": ozm}
    retried = {"w2": rw, "tbl": rt, "fb": rf, "tol": rtol, "arff": r_arff, "zipm": rzipm}
    zipm_members_ok = int((zipm_meta or {}).get("members_read_ok", 0))
    covered = _bb_coverage(
        path,
        outcomes,
        excs,
        otol,
        oarff,
        arff_tables,
        tol_pad_rows,
        tol_header_consumed,
        ozm,
        zipm_members_ok,
    )
    readers_hr = (("w2", w2), ("tbl", tbl), ("fb", fb), ("tol", None), ("arff", None), ("zipm", None))
    rlog = _path_group_reader_log(
        path, readers_hr, outcomes, retried, hash_by_ck, covered, tol_tables, arff_tables or [], zipm_tables,
        zipm_triples=zipm_triples,
    )
    zip_census = None
    zip_fb_short = 0
    if Path(path).suffix.casefold() == ".zip":
        zip_census = _zip_side_census(path, zipm_meta, arff_tables or [], oarff)
        if of == "ok" and fb is not None and fb[1]:
            try:
                _lbl, indep_fb = RG.zip_fallback_member_independent(path, (BB.TEXT_EXT, BB.SKIP_NAME_PARTS))
                if len(fb[1]) + 1 < indep_fb:
                    zip_fb_short = 1
            except Exception:
                pass
    return {
        "chain": chain,
        "outcomes": outcomes,
        "retried": retried,
        "rlog": rlog,
        "covered": covered,
        "bb_hrs": bb_hrs,
        "arff_tables": arff_tables or [],
        "zip_census": zip_census,
        "zipm_meta": zipm_meta,
        "tol_pad_rows": tol_pad_rows,
        "tol_header_consumed": tol_header_consumed,
        "tol_mode": tol_mode,
        "zip_fb_short": zip_fb_short,
    }


def _readers_tagged(pth):
    """One BB read per reader; returns (D4.readers list, primary-chain (h,r) or None)."""
    readers_out, chain, _, _ = _readers_tagged_full(pth)
    return readers_out, chain


def _path_group_reader_log(path, readers_hr, outcomes, retried, hash_by_ck, covered, tol_tables, arff_tables, zipm_tables=None, zipm_triples=None):
    empty_h = _hash_keyset(set())
    log = []
    tol_h = _aggregate_hash_triples(tol_tables, hash_by_ck) if outcomes.get("tol") == "ok" else (empty_h,) * 3
    arff_h = _aggregate_hash_triples([(h, r) for _l, h, r in (arff_tables or [])], hash_by_ck) if outcomes.get("arff") == "ok" else (empty_h,) * 3
    zipm_h = (
        _aggregate_hash_triples(zipm_tables or [], hash_by_ck, zipm_triples)
        if outcomes.get("zipm") == "ok"
        else (empty_h,) * 3
    )
    extra_hashes = {"tol": tol_h, "arff": arff_h, "zipm": zipm_h}
    for reader, hr in readers_hr:
        applicable = reader_applicable(reader, path)
        outcome = outcomes[reader]
        if reader in extra_hashes:
            raw_h, prep_h, tabs_h = extra_hashes[reader]
        elif hr is not None and hr[1]:
            ck = _hr_content_key(*hr)
            if ck in hash_by_ck:
                raw_h, prep_h, tabs_h = hash_by_ck[ck]
            else:
                raw_h, prep_h, tabs_h = _reader_hash_triple(*hr)
                hash_by_ck[ck] = (raw_h, prep_h, tabs_h)
        else:
            raw_h = prep_h = tabs_h = empty_h
        ent = {
            "reader": reader,
            "applicable": applicable,
            "outcome": outcome,
            "retried": retried[reader],
            "raw_h": raw_h,
            "prep_h": prep_h,
            "tabs_h": tabs_h,
        }
        if reader in ("w2", "tbl", "fb"):
            ent["covered_by"] = covered.get(reader)
        log.append(ent)
    return log


def _path_key(pth):
    return (os.path.realpath(str(pth[0])), pth[1])


_ROW_CHUNK = 50000
_MATCH_FINAL = f"{H}/c26bl/match_result_final.json"
_MATCH_HUBONLY = f"{H}/c26bl/match_result_hubonly.json"
_UNIVERSE_OPEN = f"{H}/fam/union/families_union_open.parquet"


def load_final_universe():
    try:
        import pandas as pd

        d = pd.read_parquet(_UNIVERSE_OPEN, columns=["record_id"])
        return set(map(str, d.record_id))
    except Exception:
        return None


def _final_unread_ids(final_mr):
    if "unread" in final_mr:
        return set(map(str, final_mr["unread"]))
    if "unread_record_ids" in final_mr:
        return set(map(str, final_mr["unread_record_ids"]))
    return set()


def hold_c26_stop_and_stale(hold_recs, members, hold, final_mr, hubonly_mr, universe):
    """STOP_hold_c26_excluded_records and info_hold_c26_hubonly_stale (D011-17 stale hubonly input)."""
    final_exc = set(map(str, final_mr.get("excluded_record_ids", [])))
    hubonly_exc = set(map(str, hubonly_mr.get("excluded_record_ids", [])))
    final_unread = _final_unread_ids(final_mr)
    cand_recs = set(map(str, (final_mr.get("candidates") or {}).keys())) | set(
        map(str, (hubonly_mr.get("candidates") or {}).keys())
    )
    fam_with_cand = {f for f in hold if members.get(f, set()) & cand_recs}
    fam_of = {r: f for f in hold for r in members.get(f, ())}

    def triggers(r):
        if r in final_exc:
            return True
        if fam_of.get(r) in fam_with_cand:
            return True
        if r in hubonly_exc:
            if universe is None:
                return True
            if r in final_unread or r not in universe:
                return True
        return False

    stop = sum(1 for r in hold_recs if triggers(r))
    stale = sum(1 for r in hold_recs if r in hubonly_exc and not triggers(r))
    return stop, stale


def _content_len(n):
    return n.to_bytes(4, "big")


def _content_encode(x):
    if x is None:
        return b"\x00N"
    if isinstance(x, str):
        b = x.encode("utf-8", "surrogatepass")
        return b"\x00S" + _content_len(len(b)) + b
    b = repr(x).encode("utf-8")
    return b"\x00R" + _content_len(len(b)) + b


def _hr_content_key(h, r):
    dig = hashlib.sha256()
    dig.update(_content_len(len(h)))
    for x in h:
        dig.update(_content_encode(x))
    dig.update(_content_len(len(r)))
    for row in r:
        dig.update(_content_len(len(row)))
        for x in row:
            dig.update(_content_encode(x))
    return dig.digest()


def _colvals_accumulate(acc, rows):
    if not rows:
        return
    ncol = max(len(r) for r in rows)
    for j in range(ncol):
        for eu in (False, True):
            slot = acc.setdefault((j, eu), set())
            for row in rows:
                if j < len(row) and row[j] is not None:
                    c = cnorm5(row[j], eu)
                    if c not in MISSING:
                        slot.add(c)


def _colkeys_emit(acc):
    out = set()
    for vals in acc.values():
        if len(vals) >= 3:
            out.add(hk("colv\x1f" + "\x1f".join(sorted(vals))))
    return out


def _rowkey_vocab_parts(rows):
    k3, v3 = D3.rowkeys(rows)
    k4, v4 = D4.rowkeys(rows)
    k5, v5 = _rowkeys_v5(rows)
    return k3 | k4 | k5, (v3, v4, v5)


def _key_rows_chunked(rows, keys, cols, vocab):
    col_acc = {}
    vsum = [0, 0, 0]
    for i in range(0, len(rows), _ROW_CHUNK):
        part = rows[i : i + _ROW_CHUNK]
        _colvals_accumulate(col_acc, part)
        k, (v3, v4, v5) = _rowkey_vocab_parts(part)
        keys |= k
        vsum[0] += v3
        vsum[1] += v4
        vsum[2] += v5
    cols |= _colkeys_emit(col_acc)
    vocab = max(vocab, max(vsum))
    return vocab


def _group_paths_by_realpath(ps):
    order, by_rp = [], {}
    for p in ps:
        rp = os.path.realpath(str(p[0]))
        if rp not in by_rp:
            order.append(rp)
            by_rp[rp] = []
        by_rp[rp].append(p)
    return order, by_rp


def _read_path_sequential(pth, on_hr, hash_by_ck=None):
    """Read all readers one at a time; invoke on_hr(h,r) per table; return chain and reader metadata."""
    bundle = _read_path_readers(pth, on_hr=on_hr, hash_by_ck=hash_by_ck)
    return (
        bundle["chain"],
        bundle["outcomes"],
        bundle["retried"],
        bundle["rlog"],
        bundle["covered"],
        bundle["bb_hrs"],
        bundle["arff_tables"],
        bundle["zip_census"],
        bundle.get("zipm_meta"),
        bundle.get("tol_pad_rows"),
        bundle.get("tol_header_consumed", True),
        bundle.get("zip_fb_short", 0),
    )


def _ingest_hr(h, r, keys, tabs, cols, c26, c26sig, vocab, n, nread, nprep, seen_content, prep_track, nsum, hash_sink=None):
    """hash_sink (C27-G2-17 review): when given, record (raw_h, prep_h, tabs_h) for this content key from the keys actually
    ingested, so the per-reader log costs no second keying pass (the 5M-row HOLD record runs near its wall)."""
    nread += 1
    n = max(n, len(r))
    ck = _hr_content_key(h, r)
    try:
        pt = g2_prep_det.prep_table_det(h, r, collections.Counter())
    except Exception:
        prep_track["exc"] = True
        prep_track["exc_n"] = prep_track.get("exc_n", 0) + 1
        pt = None
    else:
        if pt:
            prep_track["ok"] = True
            nprep += 1
    if ck in seen_content:
        return vocab, n, nread, nprep, nsum
    seen_content.add(ck)
    nsum += len(r)
    rk = set()
    vocab = _key_rows_chunked(r, rk, cols, vocab)
    rt = union_tablekeys(r)
    keys |= rk
    tabs |= rt
    c26.add(
        c26sig(
            list(h),
            [[("" if x is None else x) for x in row] for row in r],
        )["canon_sha"]
    )
    pk = set()
    if pt:
        vocab = _key_rows_chunked(pt[1], pk, cols, vocab)
        pt_t = union_tablekeys(pt[1])
        keys |= pk
        tabs |= pt_t
        rt = rt | pt_t
    if hash_sink is not None and ck not in hash_sink:
        hash_sink[ck] = (_hash_keyset(rk), _hash_keyset(pk), _hash_keyset(rt))
    return vocab, n, nread, nprep, nsum


def _primary_ok_path(pth, chain_hr=None):
    if chain_hr is None:
        _, chain_hr = _readers_tagged(pth)
    if chain_hr is None:
        return False
    h, r = chain_hr
    try:
        return bool(g2_prep_det.prep_table_det(h, r, collections.Counter()))
    except Exception:
        return False


_P = None
_BP = None


def _vmpeak_kb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmPeak:"):
                    return int(line.split()[1])
    except OSError:
        pass
    return 0


def _vmpeak_over_as_threshold():
    # VmPeak backstop: build_bundle readers may swallow MemoryError; we cannot wrap them here.
    try:
        soft, _hard = resource.getrlimit(resource.RLIMIT_AS)
    except (ValueError, OSError):
        return False
    if soft == resource.RLIM_INFINITY:
        return False
    return _vmpeak_kb() * 1024 >= int(0.90 * soft)


def _fail_closed_outcome(rid, t0, fail_prim):
    global _ALARM_FIRED
    if _ALARM_FIRED:
        return str(rid), None, "timeout", time.time() - t0, *fail_prim
    if _vmpeak_over_as_threshold():
        return str(rid), None, "oom", time.time() - t0, *fail_prim
    return None


def _independent_rowcount(path):
    n = RG.independent_logical_records(path)
    if n is not None:
        return n
    return None


def _open_outcome_counts(side, status, payload):
    """Counter deltas for one open-read outcome (mirrors main aggregation)."""
    out = collections.Counter()
    if status in ("timeout", "oom", "unread") and payload is None:
        if status == "timeout":
            out[f"open_timeout_{side}"] = 1
        elif status == "oom":
            out[f"open_oom_{side}"] = 1
        if side == "H":
            out["STOP_hold_open_unread"] = 1
        else:
            out["_trainside_drop_unread"] = 1
        return out
    out[f"open_read_{status}_{side}"] = 1
    if side == "H":
        if status != "ok":
            out["STOP_hold_open_unread"] = 1
    elif status != "ok":
        out["_trainside_drop_unread"] = 1
    return out


def _alarm_handler(signum, frame):
    global _ALARM_FIRED
    _ALARM_FIRED = True
    raise TimeoutError("record wall-clock limit")


def _worker_init(active, started, lock, outdir, record_limit_s=None, as_limit=None):
    global _ACTIVE, _STARTED, _ACTIVE_LOCK, _OUTDIR, _WORKER_RECORD_LIMIT_S
    _ACTIVE, _STARTED, _ACTIVE_LOCK, _OUTDIR = active, started, lock, outdir
    _WORKER_RECORD_LIMIT_S = record_limit_s if record_limit_s is not None else _RECORD_LIMIT_S
    lim = as_limit if as_limit is not None else _AS_LIMIT
    try:
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
    except (ValueError, OSError):
        pass
    signal.signal(signal.SIGALRM, _alarm_handler)


def read_open(rid, need_prim=False):
    global _P, _BP, _ACTIVE, _STARTED, _ACTIVE_LOCK, _ALARM_FIRED
    _ALARM_FIRED = False
    pid = os.getpid()
    t0 = time.time()
    fail_prim = (True, True) if need_prim else (None, None)
    if _ACTIVE_LOCK is not None:
        with _ACTIVE_LOCK:
            _ACTIVE[pid] = (str(rid), t0)
            _STARTED[str(rid)] = (pid, t0)
    signal.alarm(_WORKER_RECORD_LIMIT_S)
    try:
        if _P is None:
            _P = paths()
        ps = [p for p in _P.get(str(rid).casefold(), []) if p[0].exists()]
        keys, tabs, cols, c26, vocab, n, nread, nprep = set(), set(), set(), set(), 0, 0, 0, 0
        path_primary = {}
        seen_content = set()
        prep_track = {"ok": False, "exc": False, "exc_n": 0}
        nsum = 0
        from sig import sig as c26sig

        rp_order, by_rp = _group_paths_by_realpath(ps)
        rc_checked, rc_short = 0, 0
        rc_class_checked = collections.Counter()
        rc_class_unchecked = collections.Counter()
        reader_fail = 0
        reader_outcomes = collections.Counter()
        reader_log = []
        magic_ext = []
        zip_members_total = 0
        zip_tabular_unread = 0
        zip_nested = 0
        zip_fb_short = 0
        zipm_payload = {}
        hash_by_ck = {}
        for rp in rp_order:
            pgroup = by_rp[rp]
            rep = pgroup[0]
            maxrows = 0

            def _on_hr(h, r):
                nonlocal vocab, n, nread, nprep, maxrows, nsum
                maxrows = max(maxrows, len(r))
                vocab, n, nread, nprep, nsum = _ingest_hr(
                    h, r, keys, tabs, cols, c26, c26sig, vocab, n, nread, nprep, seen_content, prep_track, nsum,
                    hash_sink=hash_by_ck,
                )

            (
                chain,
                outcomes,
                _retried,
                rlog,
                covered,
                bb_hrs,
                arff_tables,
                zip_census,
                zipm_meta,
                tol_pad_rows,
                tol_header_consumed,
                path_zip_fb_short,
            ) = _read_path_sequential(rep, _on_hr, hash_by_ck)
            reader_fail += _reader_fail_count(rep[0], outcomes, covered)
            _reader_outcomes_accum(outcomes, rep[0], reader_outcomes)
            reader_log.append(rlog)
            pcls = _path_rowcount_class(rep[0])
            chk, sh = _path_rowcount_check(
                rep[0],
                maxrows,
                outcomes,
                bb_hrs,
                arff_tables,
                tol_pad_rows=tol_pad_rows,
                tol_header_consumed=tol_header_consumed,
                zipm_meta=zipm_meta,
            )
            if chk:
                rc_checked += 1
                rc_class_checked[pcls] += 1
                if sh:
                    rc_short += 1
            else:
                rc_class_unchecked[pcls] += 1
            mm = _magic_ext_mismatch(rep[0])
            if mm is not None:
                magic_ext.append({"path": str(rep[0]), "ext": mm[0], "magic": mm[1]})
            if zip_census is not None:
                zip_members_total += zip_census[0]
                zip_tabular_unread += zip_census[1]
                zip_nested += zip_census[2]
            zip_fb_short += int(path_zip_fb_short or 0)
            if zipm_meta:
                ctr = zipm_meta.get("counters") or {}
                for k, v in ctr.items():
                    zipm_payload[k] = zipm_payload.get(k, 0) + int(v)
                for ext, v in (zipm_meta.get("nontab_by_ext") or {}).items():
                    ek = f"nontab_{ext}"
                    zipm_payload[ek] = zipm_payload.get(ek, 0) + int(v)
            if need_prim:
                for p in pgroup:
                    path_primary[_path_key(p)] = _primary_ok_path(p, chain)
        status = "ok" if nread else ("missing" if not ps else "error")
        werk_el = time.time() - t0
        prim_bb, prim_all = fail_prim
        if need_prim:
            prim_all = any(path_primary.values())
            if _BP is None:
                _BP = BB.open_paths()
            pth = _BP.get(str(rid)) or _BP.get(str(rid).casefold())
            if pth and pth[0].exists():
                prim_bb = path_primary.get(_path_key(pth))
                if prim_bb is None:
                    bundle = _read_path_readers(pth, on_hr=None, hash_by_ck={})
                    chain = bundle["chain"]
                    reader_fail += _reader_fail_count(pth[0], bundle["outcomes"], bundle["covered"])
                    _reader_outcomes_accum(bundle["outcomes"], pth[0], reader_outcomes)
                    prim_bb = _primary_ok_path(pth, chain)
            else:
                prim_bb = False
        guarded = _fail_closed_outcome(rid, t0, fail_prim)
        if guarded is not None:
            return guarded
        if nprep > 0:
            prep_fail_reason = None
        elif prep_track["exc"] and not prep_track["ok"]:
            prep_fail_reason = "prep_exception"
        else:
            prep_fail_reason = "prep_empty"
        return (
            str(rid),
            {
                "rows": keys,
                "tabs": tabs,
                "cols": cols,
                "c26": c26,
                "vocab": vocab,
                "n": n,
                "nsum": nsum,
                "nprep": nprep,
                "nread": nread,
                "rc_checked": rc_checked,
                "rc_short": rc_short,
                "rc_class_checked": dict(rc_class_checked),
                "rc_class_unchecked": dict(rc_class_unchecked),
                "prep_fail_reason": prep_fail_reason,
                "prep_exc_n": int(prep_track.get("exc_n", 0)),
                "reader_fail": reader_fail,
                "reader_outcomes": dict(reader_outcomes),
                "reader_log": reader_log,
                "magic_ext": magic_ext,
                "zip_members_total": zip_members_total,
                "zip_tabular_unread": zip_tabular_unread,
                "zip_nested": zip_nested,
                "zip_fb_short": zip_fb_short,
                "zipm": zipm_payload,
                "keys_h": _hash_keyset(keys),
                "tabs_h": _hash_keyset(tabs),
            },
            status,
            werk_el,
            prim_bb,
            prim_all,
        )
    except MemoryError:
        return str(rid), None, "oom", time.time() - t0, *fail_prim
    except TimeoutError:
        return str(rid), None, "timeout", time.time() - t0, *fail_prim
    except Exception:
        return str(rid), None, "unread", time.time() - t0, *fail_prim
    finally:
        signal.alarm(0)
        if _ACTIVE_LOCK is not None:
            with _ACTIVE_LOCK:
                _ACTIVE.pop(pid, None)


def read_open_budgeted(rid, need_prim=False):
    if not g2_budget.enabled():
        return read_open(rid, need_prim)
    i12 = g2_budget.id12(rid)
    gib = g2_budget.as_gib_for(i12)
    lim = int(gib * (1024 ** 3))
    if lim > _AS_LIMIT_BIG:
        raise ValueError("budget AS exceeds worker init limit")
    g2_budget.acquire(i12, gib, "det5.phase2")
    try:
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        return read_open(rid, need_prim)
    finally:
        g2_budget.release()


def c26_sets():
    return D4.c26_sets()


def load_g2_exclusion_config():
    """D011-34: optional sha-pinned family exclusion manifest (fail closed if misconfigured)."""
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
    exp_f = obj.get("expected_families_n", len(fams))
    exp_r = obj.get("expected_records_n")
    if exp_f != len(fams) or (exp_r is not None and (not isinstance(exp_r, int) or exp_r < 0)):
        print("REFUSE: C27_G2_EXCLUDE expected counts invalid", flush=True)
        sys.exit(2)
    return {
        "path_basename": os.path.basename(path),
        "sha256": got,
        "families": [str(x) for x in fams],
        "families_n": len(fams),
        "expected_records_n": exp_r,
    }


def exclusion_result_meta(exc):
    if not exc:
        return None
    return {"path_basename": exc["path_basename"], "sha256": exc["sha256"], "families_n": exc["families_n"]}


def apply_family_exclusion_sets(fams, trainside, hold, neither, exc_fams):
    """Remove excluded families from hold/trainside/neither; return STOP/info exclusion counters."""
    all_fids = {str(f["family_id"]) for f in fams}
    out = {}
    if not exc_fams:
        return out
    out["info_excluded_families"] = len(exc_fams)
    out["info_excluded_hold_families"] = sum(1 for f in exc_fams if f in hold)
    out["info_excluded_trainside_families"] = sum(1 for f in exc_fams if f in trainside)
    out["STOP_excluded_family_unknown"] = sum(1 for f in exc_fams if f not in all_fids)
    out["STOP_excluded_family_trainside"] = sum(1 for f in exc_fams if f in trainside)
    hold -= exc_fams
    trainside -= exc_fams
    neither -= exc_fams
    return out


def count_excluded_record_shared(exc_fams, hold, trainside):
    import pandas as pd

    active = hold | trainside
    shared = 0
    for p in (
        f"{H}/fam/union/families_union_open.parquet",
        f"{H}/fam/union/families_union_dsld_fdc.parquet",
        f"{H}/fam/w2/families_w2.parquet",
    ):
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        by_rid = collections.defaultdict(set)
        for rid, fid in zip(map(str, d.record_id), map(str, d.family_id)):
            by_rid[rid].add(fid)
        for fids in by_rid.values():
            if not (fids & exc_fams):
                continue
            if fids & active:
                shared += 1
    return shared


def members_of(hold, trainside, excluded_families=frozenset()):
    if not excluded_families:
        m, rs, unk = D4.members_of(hold, trainside)
        return m, rs, unk, 0
    import pandas as pd

    members = collections.defaultdict(set)
    rec_side = collections.defaultdict(set)
    unk = 0
    exc_rows = 0
    for p in (
        f"{H}/fam/union/families_union_open.parquet",
        f"{H}/fam/union/families_union_dsld_fdc.parquet",
        f"{H}/fam/w2/families_w2.parquet",
    ):
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(map(str, d.record_id), map(str, d.family_id)):
            if fid in excluded_families:
                exc_rows += 1
                continue
            sd = "H" if fid in hold else ("T" if fid in trainside else None)
            if sd:
                members[fid].add(rid)
                rec_side[rid].add(sd)
            else:
                unk += 1
    return members, rec_side, unk, exc_rows


def products(need, C):
    prodk = {}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip")
    names = set(z.namelist())
    for r in (x for x in need if x.startswith("dsld:")):
        n = f"DSLD-full-database-JSON/{r.split(':', 1)[1]}.json"
        if n not in names:
            continue
        d = json.loads(z.read(n))
        cap, full, _ = parse_dsld_label(d)
        prodk[r] = (union_txkeys(cap, full), gtins(d.get("upcSku")))
    import ijson

    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:" + str(it.get("fdcId"))
            if r in need:
                cap, full, _ = parse_fdc_ingredients(it.get("ingredients"))
                prodk[r] = (union_txkeys(cap, full), gtins(it.get("gtinUpc")))
    return prodk


def units_open(up, want):
    return D4.units_open(up, want)


STOPS = list(D4.STOPS) + [
    "STOP_hold_units_tables_short_allpaths",
    "STOP_hold_reader_rowcount_short",
    "STOP_hold_reader_fail",
    "STOP_hold_prep_exception",
    "STOP_excluded_family_trainside",
    "STOP_excluded_family_unknown",
    "STOP_excluded_record_shared",
    "STOP_excluded_record_count_mismatch",
]
STOPS = list(dict.fromkeys(STOPS))


def wjson(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _write_sorted_keys(path, keys):
    tmp = path + ".tmp"
    with open(tmp, "wb") as fo:
        for k in sorted(keys):
            fo.write(k)
        fo.flush()
        os.fsync(fo.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _write_keyhash_jsonl(path, rows):
    tmp = path + ".tmp"
    with open(tmp, "w") as fo:
        for line in rows:
            fo.write(json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n")
        fo.flush()
        os.fsync(fo.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _rss_kb_for_pid(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except OSError:
        pass
    return 0


def _max_rss_kb_workers(active, lock):
    with lock:
        pids = list(active.keys())
    return max((_rss_kb_for_pid(pid) for pid in pids), default=0)


def _started_info(started, lock, rid):
    now = time.time()
    rid_s = str(rid)
    with lock:
        ent = started.get(rid_s)
        if ent is not None:
            pid, t0 = ent
            return True, pid, now - t0
    return False, None, 0.0


def _pid_alive(pid):
    return pid is not None and os.path.exists(f"/proc/{pid}")


def _remove_started_rid(started, lock, rid):
    with lock:
        started.pop(str(rid), None)


def _remove_active_rid(active, lock, rid):
    rid_s = str(rid)
    with lock:
        for pid in list(active.keys()):
            if active[pid][0] == rid_s:
                del active[pid]


class _CollectWallCapExceeded(Exception):
    pass


def _worker_elapsed_within_limit(ret, record_limit_s, idx=3):
    lim = _RECORD_LIMIT_S if record_limit_s is None else record_limit_s
    try:
        if not isinstance(ret, tuple) or len(ret) <= idx:
            return False
        el = ret[idx]
        if isinstance(el, bool) or not isinstance(el, (int, float)):
            return False
        return float(el) <= lim
    except Exception:
        return False


def _dead_worker_grace_get(ar, wall_deadline, record_limit_s):
    grace_end = time.time() + _RESULT_GRACE_S
    while True:
        if wall_deadline is not None and time.time() > wall_deadline:
            raise _CollectWallCapExceeded()
        now = time.time()
        remaining_grace = grace_end - now
        if remaining_grace <= 0:
            return None
        poll = min(_TASK_POLL_S, remaining_grace)
        if wall_deadline is not None:
            wall_rem = wall_deadline - now
            if wall_rem <= 0:
                raise _CollectWallCapExceeded()
            poll = min(poll, wall_rem)
        try:
            ret = ar.get(timeout=poll)
        except MPTimeoutError:
            continue
        except _CollectWallCapExceeded:
            raise
        except (MemoryError, TimeoutError):
            raise
        except Exception:
            return None
        if _worker_elapsed_within_limit(ret, record_limit_s, 3):
            return ret
        return None


def _collect_async(
    ar,
    rid,
    started,
    active,
    lock,
    on_timeout,
    wall_deadline=None,
    task_timeout_s=None,
    record_limit_s=None,
    not_started_limit_s=None,
):
    if task_timeout_s is None:
        task_timeout_s = _TASK_TIMEOUT_S
    if not_started_limit_s is None:
        not_started_limit_s = _NOT_STARTED_LIMIT_S
    t_begin = time.time()
    while True:
        if wall_deadline is not None and time.time() > wall_deadline:
            raise _CollectWallCapExceeded()
        try:
            ret = ar.get(timeout=_TASK_POLL_S)
            _remove_started_rid(started, lock, rid)
            return ret
        except MPTimeoutError:
            st, pid, elapsed = _started_info(started, lock, rid)
            if st and elapsed > task_timeout_s:
                _remove_started_rid(started, lock, rid)
                _remove_active_rid(active, lock, rid)
                return on_timeout()
            if st and not _pid_alive(pid):
                ret = _dead_worker_grace_get(ar, wall_deadline, record_limit_s)
                _remove_started_rid(started, lock, rid)
                if ret is None:
                    _remove_active_rid(active, lock, rid)
                    return on_timeout()
                return ret
            if not st:
                if time.time() - t_begin > not_started_limit_s:
                    _remove_started_rid(started, lock, rid)
                    _remove_active_rid(active, lock, rid)
                    _COLLECT_STATS["never_started"] = _COLLECT_STATS.get("never_started", 0) + 1
                    return on_timeout()
                if wall_deadline is not None and time.time() > wall_deadline:
                    raise _CollectWallCapExceeded()
                continue
        except _CollectWallCapExceeded:
            raise
        except (MemoryError, TimeoutError):
            raise
        except Exception:
            st, pid, elapsed = _started_info(started, lock, rid)
            if st and elapsed > task_timeout_s:
                _remove_started_rid(started, lock, rid)
                _remove_active_rid(active, lock, rid)
                return on_timeout()
            if st and not _pid_alive(pid):
                ret = _dead_worker_grace_get(ar, wall_deadline, record_limit_s)
                _remove_started_rid(started, lock, rid)
                if ret is None:
                    _remove_active_rid(active, lock, rid)
                    return on_timeout()
                return ret
            if not st:
                if time.time() - t_begin > not_started_limit_s:
                    _remove_started_rid(started, lock, rid)
                    _remove_active_rid(active, lock, rid)
                    _COLLECT_STATS["never_started"] = _COLLECT_STATS.get("never_started", 0) + 1
                    return on_timeout()
                if wall_deadline is not None and time.time() > wall_deadline:
                    raise _CollectWallCapExceeded()
                continue
            _remove_started_rid(started, lock, rid)
            _remove_active_rid(active, lock, rid)
            return on_timeout()


def _collect_pool_asyncs(
    pool,
    asyncs,
    started,
    active,
    lock,
    on_timeout_for_rid,
    wall_t0=None,
    task_timeout_s=None,
    record_limit_s=None,
    not_started_limit_s=None,
    wall_cap_s=None,
):
    if wall_t0 is None:
        wall_t0 = time.time()
    cap = _COLLECT_WALL_CAP_S if wall_cap_s is None else wall_cap_s
    wall_deadline = wall_t0 + cap
    res = []
    for i, (rid, ar) in enumerate(asyncs):
        if time.time() > wall_deadline:
            pool.terminate()
            pool.join()
            for rj, _ in asyncs[i:]:
                _remove_started_rid(started, lock, rj)
                _remove_active_rid(active, lock, rj)
                res.append(on_timeout_for_rid(rj))
            return res
        try:
            item = _collect_async(
                ar,
                rid,
                started,
                active,
                lock,
                lambda r=rid: on_timeout_for_rid(r),
                wall_deadline=wall_deadline,
                task_timeout_s=task_timeout_s,
                record_limit_s=record_limit_s,
                not_started_limit_s=not_started_limit_s,
            )
        except _CollectWallCapExceeded:
            pool.terminate()
            pool.join()
            _remove_started_rid(started, lock, rid)
            _remove_active_rid(active, lock, rid)
            res.append(on_timeout_for_rid(rid))
            for rj, _ in asyncs[i + 1 :]:
                _remove_started_rid(started, lock, rj)
                _remove_active_rid(active, lock, rj)
                res.append(on_timeout_for_rid(rj))
            return res
        res.append(item)
    return res


def _zip_largest_member_bytes(pth):
    if Path(pth).suffix.casefold() != ".zip":
        return None
    try:
        with zipfile.ZipFile(pth) as z:
            return max((i.file_size for i in z.infolist() if not i.is_dir()), default=0)
    except Exception:
        return None


# D011-27 B5 class J: zipm reads every member, so a record is "big" (phase 2: 8 h, 384 GiB, own worker) when the
# zip's total uncompressed bytes exceed 1 GiB, or a nested archive / compressed member exceeds 128 MiB (its expansion
# is invisible to the outer directory), besides the original single-member > 1 GiB rule.
HEAVY_TOTAL_BYTES = 1024 ** 3
HEAVY_PACKED_MEMBER_BYTES = 128 * 1024 ** 2
_PACKED_EXT = (".zip", ".rar", ".7z", ".tar", ".tgz", ".gz", ".z", ".bz2", ".xz")
PHASE2_WORKERS = 1


def _zip_heavy(pth):
    if Path(pth).suffix.casefold() != ".zip":
        return False
    try:
        with zipfile.ZipFile(pth) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
    except Exception:
        return False
    if sum(i.file_size for i in infos) > HEAVY_TOTAL_BYTES:
        return True
    return any(i.filename.casefold().endswith(_PACKED_EXT) and i.file_size > HEAVY_PACKED_MEMBER_BYTES for i in infos)


def _record_oversize(rid, pmap):
    ps = pmap.get(str(rid).casefold(), [])
    for p in ps:
        pth = p[0]
        if not pth.exists():
            continue
        mx = _zip_largest_member_bytes(pth)
        if mx is not None and mx > OVERSIZE_MEMBER_BYTES:
            return True
        if _zip_heavy(pth):
            return True
    return False


def _progress_loop(plog, active, lock, total, done_ctr, stop_evt):
    while not stop_evt.wait(60):
        with lock:
            running = len(active)
            elapsed = [time.time() - t0 for _, t0 in active.values()]
        mx_el = max(elapsed) if elapsed else 0
        rss = _max_rss_kb_workers(active, lock)
        if rss > done_ctr.get("max_rss", 0):
            done_ctr["max_rss"] = rss
        plog.write(
            f"heartbeat done={done_ctr['n']}/{total} running={running} max_elapsed={mx_el:.1f}s max_rss_kb={done_ctr.get('max_rss', 0)}\n"
        )
        plog.flush()


def _watchdog(active, lock, stop_evt, limits_holder):
    while not stop_evt.wait(10):
        now = time.time()
        record_lim = limits_holder.get("record_limit_s", _RECORD_LIMIT_S)
        kill_after = record_lim + _WATCH_GRACE_S
        with lock:
            victims = []
            for pid, (rid, t0) in list(active.items()):
                if not os.path.exists(f"/proc/{pid}"):
                    del active[pid]
                    continue
                if now - t0 > kill_after:
                    victims.append(pid)
        for pid in victims:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


def _pool_map_read_open(orecs, out, fam_of, hold):
    global _COLLECT_STATS
    _COLLECT_STATS = {"never_started": 0}
    plog_path = f"{out}/progress.log"
    with open(plog_path, "w") as plog:
        pmap = paths()
        oversize = {rid for rid in orecs if _record_oversize(rid, pmap)}
        n_os_h = sum(1 for rid in oversize if fam_of.get(rid) in hold)
        n_os_t = len(oversize) - n_os_h
        plog.write(f"oversize side=H count={n_os_h}\n")
        plog.write(f"oversize side=T count={n_os_t}\n")
        plog.flush()
        phase1_recs = [rid for rid in orecs if rid not in oversize]
        phase2_recs = [rid for rid in orecs if rid in oversize]
        mgr = Manager()
        active = mgr.dict()
        started = mgr.dict()
        lock = mgr.Lock()
        limits_holder = mgr.dict({"record_limit_s": _RECORD_LIMIT_S})
        done_ctr = mgr.dict({"n": 0, "max_rss": 0})
        stop_evt = threading.Event()
        t_prog = threading.Thread(target=_progress_loop, args=(plog, active, lock, len(orecs), done_ctr, stop_evt), daemon=True)
        t_watch = threading.Thread(target=_watchdog, args=(active, lock, stop_evt, limits_holder), daemon=True)
        t_prog.start()
        t_watch.start()

        def _on_timeout(r):
            return (
                (str(r), None, "timeout", 0.0, True, True)
                if fam_of.get(r) in hold
                else (str(r), None, "timeout", 0.0, None, None)
            )

        def _done_cb(_res, _done=done_ctr, _lock=lock):
            with _lock:
                _done["n"] = _done["n"] + 1

        def _process_collected(collected):
            for item in collected:
                rid, worker_el = item[0], item[3]
                by_rid[rid] = item
                rss = _max_rss_kb_workers(active, lock)
                if rss > done_ctr.get("max_rss", 0):
                    done_ctr["max_rss"] = rss
                if worker_el > 30:
                    side = "H" if fam_of.get(rid) in hold else "T"
                    rows = item[1]["n"] if item[1] else 0
                    h12 = hashlib.sha256(str(rid).encode()).hexdigest()[:12]
                    plog.write(f"slow id={h12} side={side} rows={rows} elapsed={worker_el:.1f}s rss_kb={rss}\n")
                    plog.flush()

        by_rid = {}
        plog.write("phase=1\n")
        plog.flush()
        limits_holder["record_limit_s"] = _RECORD_LIMIT_S
        if phase1_recs:
            wall_t0 = time.time()
            with Pool(
                64,
                maxtasksperchild=1,
                initializer=_worker_init,
                initargs=(active, started, lock, out),
            ) as pool:
                asyncs = [
                    (
                        rid,
                        pool.apply_async(
                            read_open,
                            (rid, fam_of.get(rid) in hold),
                            callback=_done_cb,
                        ),
                    )
                    for rid in phase1_recs
                ]
                collected = _collect_pool_asyncs(
                    pool,
                    asyncs,
                    started,
                    active,
                    lock,
                    _on_timeout,
                    wall_t0=wall_t0,
                    task_timeout_s=_TASK_TIMEOUT_S,
                    record_limit_s=_RECORD_LIMIT_S,
                )
                _process_collected(collected)
        plog.write("phase=2\n")
        plog.flush()
        limits_holder["record_limit_s"] = _RECORD_LIMIT_BIG_S
        if phase2_recs:
            wall_t0 = time.time()
            p2_n = len(phase2_recs)
            p2_workers = min(8, p2_n) if g2_budget.enabled() else min(PHASE2_WORKERS, p2_n)
            p2_wall = _phase2_wall_cap_s(p2_n)
            p2_collect_kw = dict(
                wall_t0=wall_t0,
                task_timeout_s=_TASK_TIMEOUT_BIG_S,
                record_limit_s=_RECORD_LIMIT_BIG_S,
                wall_cap_s=p2_wall,
            )
            if g2_budget.enabled():
                p2_collect_kw["not_started_limit_s"] = p2_wall
            with Pool(
                p2_workers,
                maxtasksperchild=1,
                initializer=_worker_init,
                initargs=(active, started, lock, out, _RECORD_LIMIT_BIG_S, _AS_LIMIT_BIG),
            ) as pool:
                asyncs = [
                    (
                        rid,
                        pool.apply_async(
                            read_open_budgeted,
                            (rid, fam_of.get(rid) in hold),
                            callback=_done_cb,
                        ),
                    )
                    for rid in phase2_recs
                ]
                collected = _collect_pool_asyncs(
                    pool,
                    asyncs,
                    started,
                    active,
                    lock,
                    _on_timeout,
                    **p2_collect_kw,
                )
                _process_collected(collected)
        stop_evt.set()
        t_prog.join(timeout=2)
        t_watch.join(timeout=2)
        res = [by_rid[rid] for rid in orecs]
    os.chmod(plog_path, 0o600)
    return res


def _keyhash_row_for_open(rid, sd, s, t):
    return {
        "id12": hashlib.sha256(str(rid).encode()).hexdigest()[:12],
        "side": sd,
        "status": s,
        "keys_h": (t or {}).get("keys_h") or _hash_keyset(set()),
        "tabs_h": (t or {}).get("tabs_h") or _hash_keyset(set()),
        "reader_log": (t or {}).get("reader_log") or [],
    }


def _aggregate_open_reader_fields(C, drop_fam, hold_reader_fail, rid, f, sd, t, s):
    if t:
        _accumulate_reader_info_counters(C, sd, t.get("reader_outcomes") or {})
    _apply_reader_fail_open(C, drop_fam, hold_reader_fail, rid, f, sd, t, s)


def main(sf, tp, up, out):
    if os.path.exists(out) and os.listdir(out):
        print("REFUSE: OUTDIR not empty")
        sys.exit(2)
    os.makedirs(out, exist_ok=True)
    os.chmod(out, 0o700)
    nonce = secrets.token_hex(8)
    exc_cfg = load_g2_exclusion_config()
    exc_fams = frozenset(exc_cfg["families"]) if exc_cfg else frozenset()
    fams, trainside, hold, neither, st = D4.sides(sf, tp)
    fam_split = {str(f["family_id"]): f.get("split", "H") for f in fams}
    C = collections.Counter({k: 0 for k in STOPS})
    if exc_fams:
        for k, v in apply_family_exclusion_sets(fams, trainside, hold, neither, set(exc_fams)).items():
            C[k] = v
        C["STOP_excluded_record_shared"] = count_excluded_record_shared(exc_fams, hold, trainside)
    C["hold_families"] = len(hold)
    C["trainside_families"] = len(trainside)
    C["STOP_family_neither_side"] = len(neither)
    C["STOP_family_both_sides"] = len(hold & trainside)
    C["STOP_tpa_conflict"] = D4.TPA_CONFLICT
    C["info_hold_open_unprepped"] = 0
    C["info_hold_c26_hubonly_stale"] = 0
    members, rec_side, C["parquet_rows_off_sides"], exc_parq = members_of(hold, trainside, exc_fams)
    if exc_fams:
        C["info_excluded_parquet_rows"] = exc_parq
        if exc_cfg.get("expected_records_n") is not None:
            C["STOP_excluded_record_count_mismatch"] = int(exc_parq != exc_cfg["expected_records_n"])
    C["STOP_hold_family_no_members"] = sum(1 for f in hold if not members.get(f))
    C["info_trainside_family_no_members"] = sum(1 for f in trainside if not members.get(f))
    C["STOP_record_in_both_sides"] = sum(len(v) == 2 for v in rec_side.values())
    _, touched, c26canon = c26_sets()
    hold_recs = {r for f in hold for r in members.get(f, ())}
    final_mr = json.load(open(_MATCH_FINAL))
    hubonly_mr = json.load(open(_MATCH_HUBONLY))
    stop_c26, stale_c26 = hold_c26_stop_and_stale(
        hold_recs, members, hold, final_mr, hubonly_mr, load_final_universe()
    )
    C["STOP_hold_c26_excluded_records"] = stop_c26
    C["info_hold_c26_hubonly_stale"] = stale_c26
    C["STOP_hold_dsld_purge_touched"] = sum(
        hashlib.sha256(f"dsld:{int(r.split(':')[1])}".encode()).hexdigest()[:16] in touched
        for r in hold_recs
        if r.startswith("dsld:")
    )
    ofams = {f for f in members if st[f] == "open"}
    orecs = sorted(r for f in ofams for r in members[f])
    fam_of = {r: f for f in ofams for r in members[f]}
    res = _pool_map_read_open(orecs, out, fam_of, hold)
    C["open_never_started"] = _COLLECT_STATS.get("never_started", 0)
    prim_bb = {}
    prim_all = {}
    U = units_open(up, ofams)
    KH, TH, CH = set(), set(), set()
    KT = collections.defaultdict(set)
    TT = collections.defaultdict(set)
    TC = collections.defaultdict(set)
    drop_fam = collections.defaultdict(set)
    hold_rowcount_short_ids = []
    hold_unprepped = []
    hold_reader_fail = []
    hold_reader_covered = []
    hold_prep_exception = []
    magic_ext_mismatch = []
    keyhash_rows = []
    C["info_reader_rowcount_checked_H"] = 0
    C["info_reader_rowcount_checked_T"] = 0
    C["info_trainside_reader_rowcount_short"] = 0
    C["info_hold_reader_rowcount_unchecked"] = 0
    C["info_zip_members_H_total"] = 0
    C["info_zip_members_T_total"] = 0
    C["info_zip_members_H_tabular_unread"] = 0
    C["info_zip_members_T_tabular_unread"] = 0
    C["info_zip_nested_archives_H"] = 0
    C["info_zip_nested_archives_T"] = 0
    C["info_zip_fb_short_H"] = 0
    C["info_zip_fb_short_T"] = 0
    C["info_magic_ext_mismatch_H"] = 0
    C["info_magic_ext_mismatch_T"] = 0
    C["trainside_open_families_dropped_prepexc"] = 0
    for _rccls in ("csv", "parquet", "arff", "zip", "other"):
        C[f"info_rowcount_checked_H_{_rccls}"] = 0
        C[f"info_rowcount_checked_T_{_rccls}"] = 0
        C[f"info_rowcount_unchecked_H_{_rccls}"] = 0
        C[f"info_rowcount_unchecked_T_{_rccls}"] = 0
    for rid, t, s, _werk, pbb, pall in res:
        f = fam_of[rid]
        sd = "H" if f in hold else "T"
        id12 = hashlib.sha256(str(rid).encode()).hexdigest()[:12]
        keyhash_rows.append(_keyhash_row_for_open(rid, sd, s, t))
        rc_checked = int((t or {}).get("rc_checked", 0))
        rc_short = int((t or {}).get("rc_short", 0))
        C[f"info_reader_rowcount_checked_{sd}"] += rc_checked
        for _rccls, v in (t or {}).get("rc_class_checked", {}).items():
            C[f"info_rowcount_checked_{sd}_{_rccls}"] += int(v)
        for _rccls, v in (t or {}).get("rc_class_unchecked", {}).items():
            C[f"info_rowcount_unchecked_{sd}_{_rccls}"] += int(v)
        # Coverage of the independent row-count backstop (csv/tsv/txt[.gz] only; hunt 5 H5-1).
        if sd == "H" and int((t or {}).get("nread", 0)) > 0 and rc_checked == 0:
            C["info_hold_reader_rowcount_unchecked"] += 1
        if rc_short > 0 and sd == "H":
            C["STOP_hold_reader_rowcount_short"] += 1
            hold_rowcount_short_ids.append(
                hashlib.sha256(str(rid).encode()).hexdigest()[:12] + sd
            )
        elif rc_short > 0 and sd == "T":
            C["info_trainside_reader_rowcount_short"] += 1
            drop_fam[f].add("rowcount")
        if pbb is not None:
            prim_bb[rid] = pbb
        if pall is not None:
            prim_all[rid] = pall
        oc = _open_outcome_counts(sd, s, t)
        for k, v in oc.items():
            if k == "_trainside_drop_unread":
                drop_fam[f].add("unread")
            else:
                C[k] += v
        _aggregate_open_reader_fields(C, drop_fam, hold_reader_fail, rid, f, sd, t, s)
        if t:
            for path_group in t.get("reader_log") or []:
                for ent in path_group:
                    if not isinstance(ent, dict):
                        continue
                    cb = ent.get("covered_by")
                    if cb:
                        C[f"info_reader_covered_{sd}_{ent['reader']}_by_{cb}"] += 1
                        if sd == "H":
                            hold_reader_covered.append(
                                {
                                    "id12": id12,
                                    "reader": ent["reader"],
                                    "outcome": ent["outcome"],
                                    "by": cb,
                                }
                            )
            for ment in t.get("magic_ext") or []:
                C[f"info_magic_ext_mismatch_{sd}"] += 1
                magic_ext_mismatch.append(
                    {"id12": id12, "ext": ment["ext"], "magic": ment["magic"]}
                )
            C[f"info_zip_members_{sd}_total"] += int(t.get("zip_members_total", 0))
            C[f"info_zip_members_{sd}_tabular_unread"] += int(t.get("zip_tabular_unread", 0))
            C[f"info_zip_nested_archives_{sd}"] += int(t.get("zip_nested", 0))
            C[f"info_zip_fb_short_{sd}"] += int(t.get("zip_fb_short", 0))
            zm = t.get("zipm") or {}
            for k, v in sorted(zm.items()):
                if k.startswith("nontab_"):
                    ext = k[7:]
                    C[f"info_zipm_{sd}_nontab_{ext}"] += int(v)
                else:
                    C[f"info_zipm_{sd}_{k.replace('zipm_', '', 1)}"] += int(v)
            prep_exc_n = int(t.get("prep_exc_n", 0))
            if prep_exc_n > 0 and s == "ok":
                if sd == "H":
                    C["STOP_hold_prep_exception"] += 1
                    hold_prep_exception.append({"id12": id12, "n": prep_exc_n})
                else:
                    drop_fam[f].add("prepexc")
        if s in ("timeout", "oom", "unread") and t is None:
            continue
        if sd == "H":
            if s != "ok":
                continue
            KH |= t["rows"]
            TH |= t["tabs"]
            CH |= hold_cols_for_aggregate(t["nread"], t["nprep"], t.get("cols"))
            C["hold_open_raw_rows"] += t["n"]
            C["hold_open_raw_rows_sum"] += t.get("nsum", 0)
            C["hold_open_vocab_rows"] += t["vocab"]
            C["hold_open_records_reprepped"] += bool(t["nprep"])
            if t["nread"] > 0 and t["nprep"] == 0:
                C["info_hold_open_unprepped"] += 1
                hold_unprepped.append(
                    {
                        "id12": hashlib.sha256(str(rid).encode()).hexdigest()[:12],
                        "split": fam_split.get(f, "H"),
                        "reason": t.get("prep_fail_reason"),
                        "raw_rows": t["n"],
                        "raw_rowkeys": len(t["rows"]),
                    }
                )
            C["STOP_hold_table_c26_canon"] += bool(t["c26"] & c26canon)
        else:
            if s != "ok":
                continue
            KT[f] |= t["rows"]
            TT[f] |= t["tabs"]
            TC[f] |= trainside_cols_for_aggregate(t.get("cols"))
    C["hold_open_rowkeys_reads"] = len(KH)
    for f in hold & ofams:
        tabs = U.get(f, [])
        need_bb = sum(prim_bb.get(r, False) for r in members[f])
        need_all = sum(prim_all.get(r, False) for r in members[f])
        if len(tabs) < need_bb:
            C["STOP_hold_units_tables_short"] += 1
        if len(tabs) < need_all:
            C["STOP_hold_units_tables_short_allpaths"] += 1
        for rows in tabs:
            KH |= union_rowkeys(rows)[0]
            TH |= union_tablekeys(rows)
            C["hold_units_rows"] += len(rows)
    C["hold_rowkeys_total"] = len(KH)
    for f in trainside & ofams:
        for rows in U.get(f, []):
            KT[f] |= union_rowkeys(rows)[0]
            TT[f] |= union_tablekeys(rows)
            C["trainside_units_rows"] += len(rows)
    for f in trainside & ofams:
        for why in trainside_open_drop_reasons(TT[f], TH, KT[f], KH, TC[f], CH):
            if why == "table":
                C["STOP_shared_table_canon_or_colset"] += 1
            drop_fam[f].add(why)
    for why in ("unread", "row", "table", "col", "rowcount"):
        C[f"trainside_open_families_dropped_{why}"] = sum(why in v for v in drop_fam.values())
    C["trainside_open_families_dropped_prepexc"] = sum(
        "prepexc" in v for v in drop_fam.values()
    )
    C["trainside_open_families_dropped_readerfail"] = sum(
        "readerfail" in v for v in drop_fam.values()
    )
    C["trainside_open_families"] = len(trainside & ofams)
    C["trainside_open_families_dropped"] = len(drop_fam)
    need = {r for f in members if st[f] != "open" for r in members[f]}
    prodk = products(need, C)
    hold_p = {r for r in need if "H" in rec_side[r]}
    C["hold_products"] = len(hold_p)
    C["STOP_hold_products_unkeyed"] = len(hold_p - set(prodk))
    C["info_hold_products_vocab_only"] = sum(
        1 for r in hold_p & set(prodk) if not prodk[r][0] and not prodk[r][1]
    )
    HT, HG = set(), set()
    for r in hold_p & set(prodk):
        HT |= prodk[r][0]
        HG |= prodk[r][1]
    drop_prod = []
    # Products whose record id is on both sides are in hold_p, hence never emitted as TRAIN-side (excluded by id);
    # STOP_record_in_both_sides also fires for them. id_shared below is the defensive drop (structurally empty).
    C["trainside_products_dropped_by_id"] = sum(1 for r in need if len(rec_side[r]) == 2)
    id_shared = {r for r in (need - hold_p) if "H" in rec_side[r]}
    for r in sorted(need - hold_p):
        C["trainside_products"] += 1
        if r in id_shared:
            drop_prod.append(r)
            C["trainside_products_dropped"] += 1
            continue
        if r not in prodk:
            drop_prod.append(r)
            C["trainside_products_dropped_unkeyed"] += 1
            continue
        tx, g = prodk[r]
        why = (["tx"] if tx & HT else []) + (["gtin"] if g & HG else [])
        if why:
            drop_prod.append(r)
            C["trainside_products_dropped"] += 1
            for w in why:
                C[f"trainside_products_dropped_by_{w}"] += 1
    flt = {"nonce": nonce, "key_version": "g2v5", "drop_open_families": sorted(drop_fam), "drop_products": drop_prod}
    wjson(f"{out}/trainside_filter.staging.json", flt)
    _write_sorted_keys(f"{out}/hold_keys.bin", KH | HT | {gkey(g) for g in HG})
    _write_sorted_keys(f"{out}/hold_tabs.bin", TH)
    keyhash_path = f"{out}/keyhash_det.jsonl"
    _write_keyhash_jsonl(keyhash_path, sorted(keyhash_rows, key=lambda r: r["id12"]))
    keyhash_sha = hashlib.sha256(open(keyhash_path, "rb").read()).hexdigest()
    C["G2_DET_STOPS_ZERO"] = int(all(C[k] == 0 for k in STOPS))
    if C["G2_DET_STOPS_ZERO"]:
        os.replace(f"{out}/trainside_filter.staging.json", f"{out}/trainside_filter.json")
        os.chmod(f"{out}/trainside_filter.json", 0o600)
    C["info_hold_unprepped_rowkeys"] = sum(e["raw_rowkeys"] for e in hold_unprepped)
    filter_path = f"{out}/trainside_filter.json" if C["G2_DET_STOPS_ZERO"] else f"{out}/trainside_filter.staging.json"
    res_out = {
        "version": "g2_det5",
        "nonce": nonce,
        "exclusions": exclusion_result_meta(exc_cfg),
        "counts": dict(sorted(C.items())),
        "filter_sha256": hashlib.sha256(open(filter_path, "rb").read()).hexdigest(),
        "hold_keys_sha256": hashlib.sha256(open(f"{out}/hold_keys.bin", "rb").read()).hexdigest(),
        "hold_tabs_sha256": hashlib.sha256(open(f"{out}/hold_tabs.bin", "rb").read()).hexdigest(),
        "hold_rowcount_short_ids": sorted(hold_rowcount_short_ids),
        "hold_unprepped": hold_unprepped,
        "hold_reader_fail": hold_reader_fail,
        "hold_reader_covered": sorted(hold_reader_covered, key=lambda e: (e["id12"], e["reader"])),
        "hold_prep_exception": sorted(hold_prep_exception, key=lambda e: e["id12"]),
        "magic_ext_mismatch": sorted(magic_ext_mismatch, key=lambda e: (e["id12"], e["ext"], e["magic"])),
        "keyhash_sha256": keyhash_sha,
    }
    wjson(f"{out}/g2_det_result.json", res_out)
    print(json.dumps(res_out, sort_keys=True), flush=True)
    sys.exit(0 if C["G2_DET_STOPS_ZERO"] else 1)


if __name__ == "__main__":
    main(*sys.argv[1:5])
