"""D011-15 G2 second pass v4: verify2 ∪ verify3 ∪ v5 canon; independent recounts (D5). Usage: g2_verify4.py SF TP UP RUNDIR"""
import os, sys, json, hashlib, collections, zipfile, re, unicodedata, glob, signal, resource, time, threading, csv, gzip, io
import bz2, lzma, shutil, subprocess, tarfile, tempfile
from pathlib import Path
# D011-26: optional output suffix so a repeat verify4 (different PYTHONHASHSEED) can run into the same rundir without overwriting.
_SFX = os.environ.get("G2V4_OUTSUFFIX", "")
if not re.fullmatch(r"[A-Za-z0-9_]{0,16}", _SFX):
    raise SystemExit("G2V4_OUTSUFFIX invalid")
from multiprocessing import Pool, Manager, TimeoutError as MPTimeoutError

sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src"))
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_bundle as BB
from c27.parse import parse_dsld_label, parse_fdc_ingredients
import g2_verify2 as V2
import g2_verify3 as V3
import g2_prep_det
import g2_budget

H = os.path.expanduser("~/c27_data")
EMPTY = V3.EMPTY
_MIN5 = {0x2212: "-", 0x2010: "-", 0x2011: "-", 0x2012: "-", 0x2013: "-", 0x2014: "-", 0xFE63: "-", 0xFF0D: "-"}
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


def canon_cell5(x, eu=False):
    t = unicodedata.normalize("NFKC", "%s" % x).strip().strip("'\"").strip()
    t = re.sub(r"\s+", " ", t).casefold()
    t_ap = t.translate(_APOST_TO_ASCII)
    if _APOST_THOU.fullmatch(t_ap):
        t = t_ap.replace("'", "")
    t2 = t.translate(_MIN5)
    if t2 != t and any(ch.isdigit() for ch in t2):
        t = t2
    if re.fullmatch(r"\s*[+-]?\d{1,3}(?:[ \u00a0\u202f\u2009]\d{3})+(?:[.,]\d+)?\s*", t):
        t = re.sub(r"[ \u00a0\u202f\u2009]", "", t)
    t = t.strip()
    if eu and re.fullmatch(r"[+-]?\d{1,3}(?:\.\d{3})+(?:,\d+)?", t):
        t = t.replace(".", "").replace(",", ".")
    elif eu and re.fullmatch(r"[+-]?\d*,\d+", t):
        t = t.replace(",", ".")
    elif re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
        t = t.replace(",", "")
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?", t):
        # float canon rounded to 15 sig. digits (det5 uses Decimal prec 15); may over-merge (stricter verify).
        try:
            f = float(t)
            f = float("%.15g" % f)  # 15 significant digits: merges float-export artifacts (hunt 5 H5-3)
            if f == int(f) and abs(f) < 1e15:
                return str(int(f))
            return repr(f)
        except (ValueError, OverflowError):
            pass
    return t


from canon_memo import memo_canon

canon_cell5 = memo_canon(canon_cell5)


def key(kind, items):
    return hashlib.sha1(json.dumps([kind, items], ensure_ascii=False).encode()).digest()


def vrows5(row):
    out = set()
    for eu in (False, True):
        c = sorted(v for v in (canon_cell5(x, eu) for x in row if x is not None) if v not in EMPTY)
        if len(c) >= 3:
            out.add(key("r", c))
    return out


def vrowset5(rows):
    out = set()
    for r in rows:
        out |= vrows5(r)
    return out


def vtables5(rows):
    return _vt5(rows, False) | _vt5(rows, True)


def _vt5(rows, eu):
    R = [["" if x is None else canon_cell5(x, eu) for x in r] for r in rows]
    w = max((len(r) for r in R), default=0)
    if len(R) < 3 or w < 2:
        return set()
    a = key("T", sorted(json.dumps(sorted(r)) for r in R))
    b = key("C", sorted(json.dumps(sorted(r[j] if j < len(r) else "" for r in R)) for j in range(w)))
    return {a, b}


def vtx5(items):
    out = set()
    for eu in (False, True):
        s = sorted(set(canon_cell5(x, eu) for x in items) - EMPTY)
        if len(s) >= 3:
            out.add(key("t", s))
    return out


def vcolkeys(rows):
    if not rows:
        return set()
    ncol = max(len(r) for r in rows)
    out = set()
    for j in range(ncol):
        for eu in (False, True):
            vals = set()
            for r in rows:
                if j < len(r) and r[j] is not None:
                    c = canon_cell5(r[j], eu)
                    if c not in EMPTY:
                        vals.add(c)
            if len(vals) >= 3:
                out.add(key("c", sorted(vals)))
    return out


def union_vrowset(rows):
    out = set()
    for r in rows:
        if V2.vrow(r):
            out.add(V2.vrow(r))
        out |= V3.vrows(r)
        out |= vrows5(r)
    return out


def union_vtables(rows):
    return V2.vtables(rows) | V3.vtables(rows) | vtables5(rows)


def union_vtx(cap):
    out = set()
    k2 = V2.vtx(cap)
    if k2:
        out.add(k2)
    out |= V3.vtx(cap)
    out |= vtx5(cap)
    return out


def pmap():
    return V3.pmap()


_W2_NEVER_EXTS = frozenset(
    {".pq", ".parquet", ".zip", ".xlsx", ".xls", ".json", ".feather", ".sav", ".dta"}
)
_TOL_APPLICABLE_EXTS = frozenset({".csv", ".tsv", ".txt"})
_TBL_WIDTH_MSG = "delimited row width does not match header"
_V_DELIM_CANDS = (",", ";", "\t", "|")
_V_RE_NUM_TOKEN = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")
_V_ARCHIVE_UNSUPPORTED_EXT = frozenset({".rar", ".7z", ".z", ".tar", ".tgz", ".bz2", ".xz"})
_V_SHEET_EXT = frozenset({".xlsx", ".xls"})
_V_ZIPM_READERS = ("w2", "tbl", "fb", "tol", "arff", "zipm")
_V_ARFF_HEAD_BYTES = 65536
_V_ARFF_APPLIC_CACHE = {}
_V_ARFF_MEMBERS_CACHE = {}
_V_RE_ARFF_REL = re.compile(r"^\s*@relation\b", re.I)
_V_RE_ARFF_DATA = re.compile(r"^\s*@data\b", re.I)
_V_RE_ARFF_ATTR = re.compile(
    r"^\s*@attribute\s+(?:'([^']*)'|\"([^\"]*)\"|(\S+))\s+(.+?)\s*$",
    re.I,
)
_V_RE_ARFF_SPARSE = re.compile(r"^\s*\{(.+)\}\s*$")


def _v_csv_field_limit():
    lim = sys.maxsize
    while True:
        try:
            csv.field_size_limit(lim)
            return
        except OverflowError:
            lim = int(lim / 10)


_v_csv_field_limit()


def _v_decode_text(raw):
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _v_load_path_bytes(path):
    p = Path(path)
    raw = p.read_bytes()
    if p.name.casefold().endswith(".gz"):
        raw = gzip.decompress(raw)
    return raw


def _v_basename_inner_ext(name):
    n = name
    if n.casefold().endswith(".gz"):
        n = n[:-3]
    return os.path.splitext(n)[1].casefold()


def _v_first_nonempty_line(txt):
    for line in txt.splitlines():
        if line.strip():
            return line
    return ""


def _v_pick_delim(txt, basename):
    if _v_basename_inner_ext(basename) == ".tsv":
        return "\t"
    first = _v_first_nonempty_line(txt)
    best = _V_DELIM_CANDS[0]
    best_n = -1
    for d in _V_DELIM_CANDS:
        n = first.count(d)
        if n > best_n:
            best_n = n
            best = d
    return best


def _v_csv_rows(txt, delim, quoting=csv.QUOTE_MINIMAL):
    import io

    # D011-27 B6 (verify4's own): newline="" so CR, LF and CRLF all end a record (a bare CR no longer raises).
    return list(csv.reader(io.StringIO(txt, newline=""), delimiter=delim, quoting=quoting))


def _v_phys_lines(txt):
    """D011-27 B6: physical lines as the csv module sees them (CR, LF, CRLF), via io's newline="" splitting."""
    import io

    return [ln[:-2] if ln.endswith("\r\n") else ln[:-1] if ln.endswith(("\r", "\n")) else ln
            for ln in io.StringIO(txt, newline="")]


def _v_csv_logical_records(txt, delim):
    """D011-27 B6 class G (verify4's own): logical records by a whole-text regex, csv QUOTE_MINIMAL semantics
    (quote opens a field only at its first character; '""' literal inside; text after the closing quote stays in the
    field; quoted fields span line breaks; EOF closes). A record counts when a cell holds non-whitespace. Records
    made only of whitespace, quotes and delimiters are decided by an exact per-field check."""
    d = re.escape(delim)
    if '"' not in txt:
        content = re.compile(r"[^\s%s]" % d)
        return sum(1 for ln in _v_phys_lines(txt) if content.search(ln))
    fld = r'(?:"(?:[^"]+|"")*(?:"|\Z)[^%s\r\n]*|[^"%s\r\n][^%s\r\n]*|)' % (d, d, d)
    rec = re.compile(r"%s(?:%s%s)*(?:\r\n|\r|\n|\Z)" % (fld, d, fld), re.S)
    one = re.compile(r'"((?:[^"]+|"")*)(?:"|\Z)([^%s\r\n]*)|([^%s\r\n]*)' % (d, d), re.S)
    quick = re.compile(r'[^\s"%s]' % d)
    n = len(txt)
    pos = 0
    count = 0
    while pos < n:
        m = rec.match(txt, pos)
        end = m.end()
        if end == pos:
            raise ValueError("record scan stalled")
        r = txt[pos:end]
        pos = end
        if quick.search(r):
            count += 1
            continue
        body = r.rstrip("\r\n")
        p = 0
        has = False
        while True:
            f = one.match(body, p)
            if f.group(1) is not None:
                cell = f.group(1).replace('""', '"') + f.group(2)
            else:
                cell = f.group(3)
            if cell.strip():
                has = True
                break
            p = f.end()
            if p >= len(body):
                break
            p += 1  # the delimiter
        if has:
            count += 1
    return count


def _v_rows_nonempty(rows):
    kept = []
    for r in rows:
        if any((c or "").strip() for c in r):
            kept.append(r)
    return kept


def _v_table_sig(headers, rows):
    return (tuple(headers), tuple(tuple(r) for r in rows))


def _v_pad_table(header, data, width):
    w = len(header)
    headers = list(header) + ["_g2x%d" % j for j in range(w, width)]
    out = []
    for r in data:
        row = list(r)
        if len(row) < width:
            row.extend([None] * (width - len(row)))
        out.append(row)
    return headers, out


def _v_jointail_table(header, data, delim):
    w = len(header)
    out = []
    for r in data:
        if len(r) > w:
            out.append([*(r[: w - 1]), delim.join(r[w - 1 :])])
        else:
            row = list(r)
            if len(row) < w:
                row.extend([None] * (w - len(row)))
            out.append(row)
    return list(header), out


def _v_detect_ws_mode(txt, basename):
    if _v_basename_inner_ext(basename) == ".tsv":
        return False
    first = _v_first_nonempty_line(txt)
    if not first:
        return False
    if any(d in first for d in _V_DELIM_CANDS):
        return False
    return len(first.split()) >= 2


def _v_read_tolerant_text(txt, basename):
    if _v_detect_ws_mode(txt, basename):
        lines = [ln for ln in _v_phys_lines(txt) if ln.strip()]
        if not lines:
            raise ValueError("no rows")
        rows = [ln.split() for ln in lines]
        m = max(len(r) for r in rows)
        if m < 2:
            raise ValueError("header too narrow")
        if len(rows) == 1 or all(_V_RE_NUM_TOKEN.fullmatch(t) for t in rows[0]):
            # D011-27 B6 class G3: one record = one headerless data row.
            headers = ["_g2c%d" % j for j in range(m)]
            data = rows
            header_consumed = False
        else:
            # D011-27 B6 class G2: a narrow first line is still the header (padded to m).
            headers = rows[0]
            data = rows[1:]
            header_consumed = True
        hp, rp = _v_pad_table(headers, data, m)
        return [("pad", hp, rp)], header_consumed, "ws"
    delim = _v_pick_delim(txt, basename)
    kept = _v_rows_nonempty(_v_csv_rows(txt, delim))
    if not kept:
        raise ValueError("no rows")
    header = kept[0]
    m = max(len(r) for r in kept)
    hc = True
    if m == 1:
        # D011-27 B5 (verify4's own): single-column table; a numeric lone first cell is a data row.
        if _V_RE_NUM_TOKEN.fullmatch(header[0].strip()):
            header, data, hc = ["_g2c0"], kept, False
        else:
            data = kept[1:]
    else:
        data = kept[1:]  # D011-27 B6 class G2: a narrow header is padded (_g2x*), not an error
    if not data:
        header, data, hc = ["_g2c%d" % j for j in range(m)], kept, False  # B6 class G3: single record
    wider = any(len(r) > len(header) for r in data)
    out = []
    seen = set()

    def _add(variant, headers, rows):
        sig = _v_table_sig(headers, rows)
        if sig in seen:
            return
        seen.add(sig)
        out.append((variant, headers, rows))

    hp, rp = _v_pad_table(header, data, m)
    _add("pad", hp, rp)
    if wider:
        hj, rj = _v_jointail_table(header, data, delim)
        _add("jointail", hj, rj)
    if '"' in txt:
        kept_q = _v_rows_nonempty(_v_csv_rows(txt, delim, quoting=csv.QUOTE_NONE))
        if kept_q and len(kept_q[0]) >= 2 and len(kept_q) > 1:
            hq = kept_q[0]
            dq = kept_q[1:]
            mq = max(len(r) for r in kept_q)
            hpq, rpq = _v_pad_table(hq, dq, mq)
            _add("qnone", hpq, rpq)
    return out, hc, "delim"


def _v_tol_read(path):
    raw = _v_load_path_bytes(path)
    txt = _v_decode_text(raw)
    base = os.path.basename(str(path))
    variants, _hc, _mode = _v_read_tolerant_text(txt, base)
    return variants


def _v_indep_for_text_bytes(data, name):
    txt = _v_decode_text(data)
    base = os.path.basename(name)
    if _v_detect_ws_mode(txt, base):
        return sum(1 for ln in _v_phys_lines(txt) if ln.strip())
    return _v_csv_logical_records(txt, _v_pick_delim(txt, base))


def _v_magic_class(data):
    if len(data) >= 4 and data[:4] == b"PK\x03\x04":
        return "zip"
    if len(data) >= 2 and data[:2] == b"\x1f\x8b":
        return "gzip"
    if len(data) >= 4 and data[:4] == b"PAR1":
        return "parquet"
    if len(data) >= 4 and data[:4] == b"\xd0\xcf\x11\xe0":
        return "ole2"
    if len(data) >= 4 and data[:4] == b"Rar!":
        return "rar"
    if len(data) >= 6 and data[:6] == b"\x37\x7a\xbc\xaf\x27\x1c":
        return "7z"
    if len(data) >= 5 and data[:5] == b"%PDF-":
        return "pdf"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    sample = data[:4096]
    try:
        sample.decode("utf-8")
        return "text"
    except UnicodeDecodeError:
        return "binary"


def _v_zipm_text_ext_set():
    ext_set = {e.casefold() for e in BB.TEXT_EXT}
    ext_set |= {".csv", ".tsv", ".txt", ".dat", ".data"}
    return ext_set


def _v_zipm_nontab_ext_key(ext):
    s = re.sub(r"[^a-z0-9_]", "", ext.lstrip(".").casefold())
    return s or "noext"


def _v_zipm_empty_counters():
    return {
        "zipm_members_text": 0,
        "zipm_members_sheet": 0,
        "zipm_members_json": 0,
        "zipm_members_arff": 0,
        "zipm_members_nested_zip": 0,
        "zipm_members_archive": 0,
        "zipm_members_nontab": 0,
        "zipm_text_ok": 0,
        "zipm_text_empty": 0,
        "zipm_archive_exc": 0,
        "zipm_nested_bad": 0,
        "zipm_text_short": 0,
        "zipm_text_exc": 0,
        "zipm_sheet_ok": 0,
        "zipm_sheet_exc": 0,
        "zipm_sheet_unsupported": 0,
        "zipm_json_unsupported": 0,
        "zipm_archive_unsupported": 0,
        "zipm_text_binary": 0,
        "zipm_text_long": 0,
        "zipm_members_doc": 0,
        "zipm_too_deep": 0,
        "zipm_bad_gz": 0,
        "zipm_unchecked_sheet": 0,
        "zipm_unchecked_json": 0,
        "zipm_nontab_by_ext": {},
        "zip_members_total": 0,
        "zip_tabular_unread": 0,
        "zip_nested": 0,
    }


def _v_member_chain_label(chain_name):
    return hashlib.sha256(chain_name.encode("utf-8")).hexdigest()[:12]


def _v_sniff_arff_head_bytes(data):
    txt = _v_decode_text(data[:65536])
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        return bool(_V_RE_ARFF_REL.match(s))
    return False


def _v_is_xml_workbook(data):
    """D011-27 B6 class H (verify4's own): Excel 2003 XML (SpreadsheetML) saved as .xls."""
    t = data[:65536]
    if t.startswith(b"\xef\xbb\xbf"):
        t = t[3:]
    return t.strip()[:1] == b"<" and b"urn:schemas-microsoft-com:office:spreadsheet" in t


def _v_read_xml_workbook(data):
    """verify4's SpreadsheetML reader (whole-tree ElementTree); blank rows dropped as in verify4's xls/xlsx path."""
    import xml.etree.ElementTree as ET

    ns = "{urn:schemas-microsoft-com:office:spreadsheet}"
    root = ET.fromstring(data)
    tables = []
    for ws in root.iter(ns + "Worksheet"):
        rows = []
        for tb in ws.iter(ns + "Table"):
            for row in tb.findall(ns + "Row"):
                vals = {}
                col = 0
                for cell in row.findall(ns + "Cell"):
                    ix = cell.get(ns + "Index")
                    col = int(ix) - 1 if ix else col
                    dnode = cell.find(ns + "Data")
                    v = "".join(dnode.itertext()) if dnode is not None else ""
                    if v != "":
                        vals[col] = v
                    col += 1 + int(cell.get(ns + "MergeAcross", "0"))
                rows.append((vals, col))
        width = max([c for _, c in rows], default=0)
        rows_raw = [[vals.get(j) for j in range(width)] for vals, _ in rows]
        rows_raw = [r for r in rows_raw if any(c is not None and str(c).strip() for c in r)]
        if not rows_raw:
            continue
        tables.append((list(rows_raw[0]), [list(r) for r in rows_raw[1:]]))
    return tables


def _v_read_sheet_member(data, ext):
    if ext == ".xlsx":
        try:
            import openpyxl
        except ImportError:
            raise ValueError("sheet_unsupported")
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        tables = []
        for ws in wb.worksheets:
            rows_raw = []
            for row in ws.iter_rows(values_only=True):
                if any(c is not None and str(c).strip() for c in row):
                    rows_raw.append(row)
            if not rows_raw:
                continue
            header = [str(c) if c is not None else None for c in rows_raw[0]]
            body = [[str(c) if c is not None else None for c in r] for r in rows_raw[1:]]
            tables.append((header, body))
        wb.close()
        return tables
    if ext == ".xls" and _v_is_xml_workbook(data):
        return _v_read_xml_workbook(data)
    if ext == ".xls":
        try:
            import xlrd
        except ImportError:
            raise ValueError("sheet_unsupported")
        book = xlrd.open_workbook(file_contents=data)
        tables = []
        for si in range(book.nsheets):
            sh = book.sheet_by_index(si)
            rows_raw = []
            for ri in range(sh.nrows):
                row = sh.row_values(ri)
                if any(c is not None and str(c).strip() for c in row):
                    rows_raw.append(row)
            if not rows_raw:
                continue
            header = [str(c) if c is not None else None for c in rows_raw[0]]
            body = [[str(c) if c is not None else None for c in r] for r in rows_raw[1:]]
            tables.append((header, body))
        return tables
    raise ValueError("sheet_unsupported")


_V_NOT_TEXT_PREFIXES = {
    b"PK\x03\x04": "zip", b"\x1f\x8b": "gzip", b"PAR1": "parquet", b"\xd0\xcf\x11\xe0": "ole2", b"Rar!": "rar",
    b"7z\xbc\xaf\x27\x1c": "7z", b"%PDF-": "pdf", b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg",
    b"\x1f\x9d": "compress", b"BZh": "bzip2", b"\xfd7zXZ\x00": "xz",
}
_V_APPLEDOUBLE = frozenset({b"\x00\x05\x16\x07", b"\x00\x05\x16\x00"})
_V_MULTI_ARCHIVE_EXT = frozenset({".rar", ".7z", ".tar", ".tgz"})


def _v_zipm_textlike(data):
    """D011-27 B5/B6 (verify4's own test): text unless a known binary signature leads or control bytes exceed 1% of 64 KiB."""
    for sig in _V_NOT_TEXT_PREFIXES:
        if data[: len(sig)] == sig:
            return False
    # D011-27 B6 class G7 (verify4's own): <= 1% control bytes (0x00-0x08, 0x0E-0x1F, 0x7F) in the first 64 KiB.
    head = data[:65536]
    return len(_V_CTRL_RE.findall(head)) * 100 <= len(head)


_V_CTRL_RE = re.compile(rb"[\x00-\x08\x0e-\x1f\x7f]")


def _v_unpack_stream(name, raw):
    """Returns (effective_name, bytes) or raises ValueError('bad_stream'). verify4 decodes .Z with gzip(1) -dc,
    independently of det5's in-process LZW decoder."""
    low = name.casefold()
    if low.endswith(".gz"):
        if raw[:2] != b"\x1f\x8b":
            return name[:-3], raw
        try:
            return name[:-3], gzip.decompress(raw)
        except Exception:
            raise ValueError("bad_stream")
    if low.endswith(".z") and raw[:2] == b"\x1f\x9d":
        pr = subprocess.run(["gzip", "-dc"], input=raw, capture_output=True, timeout=7200)
        if pr.returncode != 0:
            raise ValueError("bad_stream")
        return name[:-2], pr.stdout
    if low.endswith(".bz2") and raw[:3] == b"BZh":
        try:
            return name[:-4], bz2.decompress(raw)
        except Exception:
            raise ValueError("bad_stream")
    if low.endswith(".xz") and raw[:6] == b"\xfd7zXZ\x00":
        try:
            return name[:-3], lzma.decompress(raw)
        except Exception:
            raise ValueError("bad_stream")
    return name, raw


def _v_zipm_classify(chain_name, effective_name, data, depth, counters):
    eff_ext = os.path.splitext(effective_name)[1].casefold()
    if data[:4] in _V_APPLEDOUBLE or (
        os.path.basename(effective_name).startswith("._") and not _v_zipm_textlike(data)
    ):
        counters["zipm_members_doc"] += 1
        return "doc", False
    is_zip = eff_ext == ".zip" or data[:4] == b"PK\x03\x04"
    is_multi = (not is_zip) and (
        eff_ext in _V_MULTI_ARCHIVE_EXT or data[:4] == b"Rar!" or data[:6] == b"7z\xbc\xaf\x27\x1c"
    )
    if is_zip or is_multi:
        if depth > 3:
            counters["zipm_too_deep"] += 1
            counters["zip_tabular_unread"] += 1
            return "zip_too_deep", True
        if depth > 0:
            counters["zip_nested"] += 1
        counters["zipm_members_nested_zip" if is_zip else "zipm_members_archive"] += 1
        return ("zip" if is_zip else "archive"), False
    if eff_ext in _V_ARCHIVE_UNSUPPORTED_EXT:
        counters["zipm_archive_unsupported"] += 1
        counters["zip_tabular_unread"] += 1
        return "archive_unsupported", True
    if eff_ext == ".arff" or _v_sniff_arff_head_bytes(data):
        counters["zipm_members_arff"] += 1
        return "arff", False
    skip = BB.SKIP_NAME_PARTS
    if any(x in chain_name.casefold() for x in skip):
        counters["zipm_members_doc"] += 1
        return "doc", False
    text_exts = _v_zipm_text_ext_set()
    if eff_ext in text_exts:
        if not _v_zipm_textlike(data):
            if eff_ext == "":
                counters["zipm_members_nontab"] += 1
                ek = _v_zipm_nontab_ext_key(eff_ext)
                counters["zipm_nontab_by_ext"][ek] = counters["zipm_nontab_by_ext"].get(ek, 0) + 1
                return "nontab", False
            counters["zipm_text_binary"] += 1
            counters["zip_tabular_unread"] += 1
            return "text_binary", True
        counters["zipm_members_text"] += 1
        return "text", False
    if eff_ext in _V_SHEET_EXT:
        counters["zipm_members_sheet"] += 1
        return "sheet", False
    if eff_ext == ".json":
        counters["zipm_members_json"] += 1
        return "json", False
    counters["zipm_members_nontab"] += 1
    ek = _v_zipm_nontab_ext_key(eff_ext)
    counters["zipm_nontab_by_ext"][ek] = counters["zipm_nontab_by_ext"].get(ek, 0) + 1
    return "nontab", False


def _v_tmp_base():
    base = os.environ.get("G2_ZIPM_TMP") or os.path.join(os.path.expanduser("~"), "c27_data", "tmp_zipm")
    try:
        os.makedirs(base, mode=0o700, exist_ok=True)
    except OSError:
        return None
    return base


def _v_bsdtar_path():
    for cand in ("/opt/tljh/user/bin/bsdtar", "/usr/bin/bsdtar"):
        if os.access(cand, os.X_OK):
            return cand
    return shutil.which("bsdtar")


def _v_unpack_multi(data, eff_ext, workdir):
    """Unpack a multi-member archive into workdir/m. tar/tgz: Python tarfile (regular files only); rar/7z: bsdtar
    (the only RAR/7z reader on the Hub; shared with det5, disclosed)."""
    dst = os.path.join(workdir, "m")
    os.mkdir(dst, 0o700)
    if eff_ext in (".tar", ".tgz") and data[:4] != b"Rar!":
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tf:
            for mem in tf.getmembers():
                if not mem.isreg():
                    continue
                parts = [x for x in mem.name.replace("\\", "/").split("/") if x not in ("", ".", "..")]
                if not parts:
                    continue
                target = os.path.join(dst, *parts)
                os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
                fh = tf.extractfile(mem)
                with open(target, "wb") as out:
                    shutil.copyfileobj(fh, out)
    else:
        exe = _v_bsdtar_path()
        if not exe:
            raise ValueError("no_archive_tool")
        arc = os.path.join(workdir, "in.bin")
        with open(arc, "wb") as fh:
            fh.write(data)
        pr = subprocess.run([exe, "-xf", arc, "-C", dst], stdin=subprocess.DEVNULL, capture_output=True, timeout=7200)
        os.remove(arc)
        if pr.returncode != 0:
            raise ValueError("archive_extract")
    found = []
    for root, _dirs, files in os.walk(dst):
        for fn in files:
            full = os.path.join(root, fn)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            found.append(os.path.relpath(full, dst).replace(os.sep, "/"))
    found.sort(key=lambda r: (r.casefold(), r))
    return dst, found


def _v_zipm_walk_members(members, chain_prefix, depth, counters, sink, failures):
    """members: list of (name, read_fn) sorted. sink(label, h, r) receives each accepted table (streamed)."""
    for mname, read_fn in members:
        chain = mname if not chain_prefix else chain_prefix + "!" + mname
        raw = read_fn()
        try:
            effective_name, raw = _v_unpack_stream(mname, raw)
        except ValueError:
            counters["zipm_bad_gz"] += 1
            counters["zip_tabular_unread"] += 1
            failures.append("member")
            continue
        cls, fail = _v_zipm_classify(chain, effective_name, raw, depth, counters)
        if cls == "zip":
            try:
                inner = zipfile.ZipFile(io.BytesIO(raw))
            except zipfile.BadZipFile:
                counters["zipm_nested_bad"] = counters.get("zipm_nested_bad", 0) + 1
                counters["zip_tabular_unread"] += 1
                failures.append("member")
                continue
            with inner:
                _v_zipm_walk_zipfile(inner, chain, depth + 1, counters, sink, failures)
            continue
        if cls == "archive":
            work = tempfile.mkdtemp(prefix="v4zipm_", dir=_v_tmp_base())
            try:
                try:
                    root, rels = _v_unpack_multi(raw, os.path.splitext(effective_name)[1].casefold(), work)
                except (MemoryError, TimeoutError):
                    raise
                except Exception:
                    counters["zipm_archive_exc"] = counters.get("zipm_archive_exc", 0) + 1
                    counters["zip_tabular_unread"] += 1
                    failures.append("member")
                    continue
                raw = None
                counters["zip_members_total"] += len(rels)
                _v_zipm_walk_members(
                    [(r, (lambda rp=os.path.join(root, r): Path(rp).read_bytes())) for r in rels],
                    chain, depth + 1, counters, sink, failures,
                )
            finally:
                shutil.rmtree(work, ignore_errors=True)
            continue
        if fail:
            failures.append("member")
            continue
        if cls == "arff" or cls == "doc" or cls == "nontab":
            continue
        label = _v_member_chain_label(chain)
        if cls == "text":
            txt = _v_decode_text(raw)
            indep = _v_indep_for_text_bytes(raw, effective_name) if txt.strip() else 0
            if indep == 0:
                counters["zipm_text_empty"] = counters.get("zipm_text_empty", 0) + 1
                counters["_read_ok"] = counters.get("_read_ok", 0) + 1
                continue
            try:
                variants, header_consumed, _mode = _v_read_tolerant_text(txt, effective_name)
            except (MemoryError, TimeoutError):
                raise
            except Exception:
                counters["zipm_text_exc"] += 1
                counters["zip_tabular_unread"] += 1
                failures.append("member")
                continue
            del txt
            raw = None
            pad_rows = None
            for variant, h, r in variants:
                if variant == "pad":
                    pad_rows = len(r)
                    break
            if pad_rows is None:
                counters["zipm_text_exc"] += 1
                counters["zip_tabular_unread"] += 1
                failures.append("member")
                continue
            need_rows = pad_rows + (1 if header_consumed else 0)
            if need_rows < indep:
                counters["zipm_text_short"] += 1
                counters["zip_tabular_unread"] += 1
                failures.append("member")
                continue
            if need_rows > indep:
                counters["zipm_text_long"] += 1
                counters["zip_tabular_unread"] += 1
                failures.append("member")
                continue
            counters["zipm_text_ok"] += 1
            counters["_read_ok"] = counters.get("_read_ok", 0) + 1
            for variant, h, r in variants:
                if r:
                    sink(label, h, r)
            del variants
        elif cls == "sheet":
            try:
                sheet_tables = _v_read_sheet_member(raw, os.path.splitext(effective_name)[1].casefold())
            except (MemoryError, TimeoutError):
                raise
            except ValueError as e:
                if str(e) == "sheet_unsupported":
                    counters["zipm_sheet_unsupported"] += 1
                else:
                    counters["zipm_sheet_exc"] += 1
                counters["zip_tabular_unread"] += 1
                counters["zipm_unchecked_sheet"] += 1
                failures.append("member")
                continue
            except Exception:
                counters["zipm_sheet_exc"] += 1
                counters["zip_tabular_unread"] += 1
                counters["zipm_unchecked_sheet"] += 1
                failures.append("member")
                continue
            counters["zipm_sheet_ok"] += 1
            counters["_read_ok"] = counters.get("_read_ok", 0) + 1
            for h, r in sheet_tables:
                if r:
                    sink(label, h, r)
        elif cls == "json":
            counters["zipm_json_unsupported"] += 1
            counters["zip_tabular_unread"] += 1
            counters["zipm_unchecked_json"] += 1
            failures.append("member")


def _v_zipm_walk_zipfile(z, chain_prefix, depth, counters, sink, failures):
    infos = [i for i in z.infolist() if not i.is_dir()]
    infos.sort(key=lambda i: (i.filename.casefold(), i.filename))
    counters["zip_members_total"] += len(infos)
    _v_zipm_walk_members(
        [(i.filename, (lambda ii=i: z.read(ii))) for i in infos], chain_prefix, depth, counters, sink, failures
    )


def _v_zipm_walk(data, chain_prefix, depth, counters, tables_out, failures):
    """Back-compat entry (bytes in, tables appended to a list)."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        failures.append("BadZipFile")
        return
    with z:
        _v_zipm_walk_zipfile(z, chain_prefix, depth, counters, lambda l, h, r: tables_out.append((l, h, r)), failures)


def _v_zipm_read_path(path, sink=None):
    """D011-27 B5: the outer zip is opened from disk (not read into memory); with sink given, member tables stream
    to it and the returned table list stays empty."""
    counters = _v_zipm_empty_counters()
    tables = []
    failures = []
    if sink is None:
        sink = lambda l, h, r: tables.append((l, h, r))
    try:
        z = zipfile.ZipFile(str(path))
    except zipfile.BadZipFile:
        return None, "exc:BadZipFile", counters, tables, ["BadZipFile"]
    except OSError as e:
        return None, "exc:%s" % type(e).__name__, counters, tables, failures
    try:
        with z:
            _v_zipm_walk_zipfile(z, "", 0, counters, sink, failures)
    except (MemoryError, TimeoutError):
        raise
    except Exception:
        return None, "exc:member", counters, tables, failures + ["member"]
    has_tabular = (
        counters["zipm_members_text"]
        + counters["zipm_members_sheet"]
        + counters["zipm_members_json"]
        > 0
    )
    if failures:
        return tables, "exc:member", counters, tables, failures
    if not has_tabular:
        return tables, "skipped", counters, tables, failures
    return tables, "ok", counters, tables, failures


def _read_zipm_once(path, sink=None):
    try:
        tables, outcome, counters, _t, failures = _v_zipm_read_path(path, sink)
        return tables, outcome, counters, None
    except (MemoryError, TimeoutError):
        raise
    except Exception as e:
        return None, "exc:%s" % type(e).__name__, _v_zipm_empty_counters(), e


def _read_zipm_retry(path, sink=None, reset=None):
    """exc:member is deterministic (all member classes counted) and is not retried (D011-27 B5)."""
    applicable = reader_applicable("zipm", path)
    if not applicable:
        return None, "skipped", applicable, False, None, _v_zipm_empty_counters()
    tables, outcome, counters, exc = _read_zipm_once(path, sink)
    retried = False
    if applicable and outcome not in ("ok", "skipped", "exc:member"):
        retried = True
        if reset is not None:
            reset()
        tables2, outcome2, counters2, exc2 = _read_zipm_once(path, sink)
        tables, outcome, counters, exc = tables2, outcome2, counters2, exc2
    return tables, outcome, applicable, retried, exc, counters


def _v_arff_cell(s):
    s = s.strip()
    if s == "?":
        return None
    return s


# D011-27 B1 (review fix): a field is a run of quoted segments ('..' / ".." with backslash escapes inside)
# and unquoted non-comma chars, exactly like the reference splitter (quotes toggle anywhere in a field).
_V_ARFF_SEG = re.compile(r"'((?:\\.|[^'\\])*)'|\"((?:\\.|[^\"\\])*)\"|([^,'\"]+)", re.S)
_V_ARFF_UNESC = re.compile(r"\\(.)", re.S)


def _v_arff_split_escaped(line):
    values = []
    cur = []
    pos = 0
    end = len(line)
    while pos < end:
        ch = line[pos]
        if ch == ",":
            values.append("".join(cur).strip())
            cur = []
            pos += 1
            continue
        m = _V_ARFF_SEG.match(line, pos)
        if m is None:
            raise ValueError("unterminated quoted ARFF value")
        if m.group(3) is not None:
            cur.append(m.group(3))
        else:
            inner = m.group(1) if m.group(1) is not None else m.group(2)
            cur.append(_V_ARFF_UNESC.sub(lambda mm: mm.group(1), inner))
        pos = m.end()
    values.append("".join(cur).strip())
    return values


def _v_arff_dense(line, n):
    import io

    for qc in ("'", '"'):
        try:
            row = next(
                csv.reader(
                    io.StringIO(line),
                    delimiter=",",
                    quotechar=qc,
                    skipinitialspace=True,
                )
            )
        except csv.Error:
            continue
        if len(row) == n:
            return [_v_arff_cell(c) for c in row]
    try:
        values = _v_arff_split_escaped(line)
    except ValueError:
        raise ValueError("arff row width mismatch") from None
    if len(values) == n:
        return [_v_arff_cell(c) for c in values]
    raise ValueError("arff row width mismatch")


def _v_arff_sparse(line, n):
    m = _V_RE_ARFF_SPARSE.match(line.strip())
    if not m:
        raise ValueError("arff sparse line invalid")
    row = ["0"] * n
    body = m.group(1).strip()
    if body:
        for part in body.split(","):
            part = part.strip()
            if not part:
                continue
            bits = part.split()
            if len(bits) != 2:
                raise ValueError("arff sparse token invalid")
            idx = int(bits[0])
            if idx < 0 or idx >= n:
                raise ValueError("arff sparse index out of range")
            row[idx] = _v_arff_cell(bits[1])
    return row


def _v_parse_arff_bytes(raw):
    txt = _v_decode_text(raw)
    attrs = []
    rows = []
    phase = "head"
    saw_data = False
    for line in txt.splitlines():
        if phase == "data":
            s = line.strip()
            if not s or s.startswith("%"):
                continue
            if s.startswith("{"):
                rows.append(_v_arff_sparse(s, len(attrs)))
            else:
                rows.append(_v_arff_dense(s, len(attrs)))
            continue
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        if _V_RE_ARFF_DATA.match(s):
            phase = "data"
            saw_data = True
            continue
        if _V_RE_ARFF_REL.match(s):
            continue
        am = _V_RE_ARFF_ATTR.match(line)
        if am:
            name = am.group(1) or am.group(2) or am.group(3)
            if name is None:
                raise ValueError("arff attribute invalid")
            attrs.append(name)
            continue
        raise ValueError("arff header line invalid")
    if not attrs:
        raise ValueError("arff without attributes")
    if not saw_data:
        raise ValueError("arff without data")
    return attrs, rows


def _v_arff_member_label(name):
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]


def _v_sniff_arff_bytes(data):
    txt = _v_decode_text(data)
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        return bool(_V_RE_ARFF_REL.match(s))
    return False


def _v_zip_arff_scan(zpath):
    picked = []
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            fn = info.filename
            if fn.casefold().endswith(".arff"):
                picked.append((fn, _v_arff_member_label(fn), z.read(info)))
                continue
            with z.open(info) as fh:
                head = fh.read(_V_ARFF_HEAD_BYTES)
            if _v_sniff_arff_bytes(head):
                picked.append((fn, _v_arff_member_label(fn), z.read(info)))
    picked.sort(key=lambda t: t[0].casefold())
    return [(lbl, data) for _fn, lbl, data in picked]


def _v_arff_collect_members(path):
    rp = os.path.realpath(str(path))
    if rp in _V_ARFF_MEMBERS_CACHE:
        return _V_ARFF_MEMBERS_CACHE[rp]
    p = Path(path)
    low = p.name.casefold()
    if low.endswith(".arff") or low.endswith(".arff.gz"):
        out = [("self", _v_load_path_bytes(path))]
    elif low.endswith(".zip"):
        out = _v_zip_arff_scan(p)
    else:
        raise ValueError("not an arff path")
    _V_ARFF_MEMBERS_CACHE[rp] = out
    return out


def _v_arff_zip_applicable(path):
    rp = os.path.realpath(str(path))
    if rp in _V_ARFF_APPLIC_CACHE:
        return _V_ARFF_APPLIC_CACHE[rp]
    try:
        ok = bool(_v_arff_collect_members(path))
    except Exception:
        ok = True
    _V_ARFF_APPLIC_CACHE[rp] = ok
    return ok


def _v_arff_read(path):
    members = _v_arff_collect_members(path)
    if not members:
        raise ValueError("no arff members")
    tables = []
    for label, raw in members:
        headers, rows = _v_parse_arff_bytes(raw)
        tables.append((label, headers, rows))
    return tables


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
            try:
                return _v_arff_zip_applicable(path)
            except Exception:
                return True
        return False
    if reader == "zipm":
        return outer == ".zip"
    raise ValueError(reader)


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


def _outcome_label(hr, exc_name=None):
    if exc_name:
        return "exc:%s" % exc_name
    if hr is None:
        return "empty"
    try:
        _h, rows = hr
    except (TypeError, ValueError):
        return "empty"
    if not rows:
        return "empty"
    return "ok"


def _counter_outcome_suffix(outcome):
    return re.sub(r"[^A-Za-z0-9_]", "_", outcome)


def _hash_keyset(keys):
    blobs = []
    for k in sorted(keys, key=lambda x: (0, x) if isinstance(x, bytes) else (1, str(x))):
        if isinstance(k, bytes):
            blobs.append(k)
        else:
            blobs.append(str(k).encode("utf-8"))
    return hashlib.sha256(b"".join(blobs)).hexdigest()[:16]


def _invoke_bb_reader(reader, path):
    fn = {"w2": BB.read_w2, "tbl": BB.read_table, "fb": BB.read_fallback}[reader]
    try:
        hr = fn(path)
        return hr, _outcome_label(hr), None
    except (MemoryError, TimeoutError):
        raise
    except Exception as e:
        return None, _outcome_label(None, type(e).__name__), e


def _read_bb_reader_retry(reader, path):
    applicable = reader_applicable(reader, path)
    hr, outcome, exc = _invoke_bb_reader(reader, path)
    retried = False
    if applicable and outcome != "ok":
        retried = True
        hr2, outcome2, exc2 = _invoke_bb_reader(reader, path)
        hr, outcome, exc = hr2, outcome2, exc2
    return hr, outcome, applicable, retried, exc


def _read_tol_once(path):
    try:
        raw = _v_load_path_bytes(path)
        txt = _v_decode_text(raw)
        base = os.path.basename(str(path))
        variants, header_consumed, mode = _v_read_tolerant_text(txt, base)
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
        outcome = "exc:%s" % type(exc).__name__
        retried = False
        if applicable and outcome != "ok":
            retried = True
            variants2, hc2, mode2, exc2 = _read_tol_once(path)
            if exc2 is not None:
                variants, exc, outcome = None, exc2, "exc:%s" % type(exc2).__name__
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
            variants, exc, outcome = None, exc2, "exc:%s" % type(exc2).__name__
            header_consumed, mode = True, "delim"
        else:
            variants, exc, outcome = variants2, None, "ok" if variants2 else "empty"
            header_consumed, mode = hc2, mode2
    return variants, outcome, applicable, retried, exc, header_consumed, mode


def _read_arff_once(path):
    try:
        return _v_arff_read(path), None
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
        outcome = "exc:%s" % type(exc).__name__
        retried = False
        if applicable and outcome != "ok":
            retried = True
            tables2, exc2 = _read_arff_once(path)
            if exc2 is not None:
                tables, exc, outcome = None, exc2, "exc:%s" % type(exc2).__name__
            else:
                tables, exc, outcome = tables2, None, "ok" if tables2 else "empty"
        return tables, outcome, applicable, retried, exc
    outcome = "ok" if tables else "empty"
    retried = False
    if applicable and outcome != "ok":
        retried = True
        tables2, exc2 = _read_arff_once(path)
        if exc2 is not None:
            tables, exc, outcome = None, exc2, "exc:%s" % type(exc2).__name__
        else:
            tables, exc, outcome = tables2, None, "ok" if tables2 else "empty"
    return tables, outcome, applicable, retried, exc


def _aggregate_hash_triples_v4(tables, ck_cache, precomputed=None):
    empty_h = _hash_keyset(set())
    if not tables and not precomputed:
        return empty_h, empty_h, empty_h
    raws, preps, tabss = [], [], []
    for trip in precomputed or ():
        raws.append(trip[0])
        preps.append(trip[1])
        tabss.append(trip[2])
    for h, r in tables:
        if not r:
            continue
        raw_h, prep_h, tabs_h = _reader_hashes_for_hr(h, r, ck_cache)
        raws.append(raw_h)
        preps.append(prep_h)
        tabss.append(tabs_h)

    def _comb(xs):
        if not xs:
            return empty_h
        return hashlib.sha256("|".join(sorted(xs)).encode()).hexdigest()[:16]

    return _comb(raws), _comb(preps), _comb(tabss)


def _bb_coverage(path, outcomes, excs, tol_outcome, arff_outcome, arff_tables, tol_pad_rows=None, tol_header_consumed=True, zipm_outcome=None, zipm_read_ok=0):
    covered = {"w2": None, "tbl": None, "fb": None}
    outer, inner, is_gz = _path_ext_inner(path)
    delimited = (inner if is_gz else outer) in _TOL_APPLICABLE_EXTS
    tol_ok = tol_outcome == "ok"
    arff_ok = arff_outcome == "ok"
    indep = _v_indep_rows2(path) if (delimited and tol_ok) else None
    tol_rows_ok = False
    if tol_ok and indep is not None:
        try:
            n_tol = tol_pad_rows
            if n_tol is not None:
                need = indep if not tol_header_consumed else indep - 1
                tol_rows_ok = n_tol >= need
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
                member_bytes = {lbl: raw for lbl, raw in _v_arff_collect_members(path)}
                for label, _h, rows in arff_tables:
                    raw = member_bytes.get(label)
                    if raw is None or len(rows) != _v_arff_lines(raw):
                        ok_lines = False
                        break
            except Exception:
                ok_lines = False
            if ok_lines:
                covered["fb"] = "arff"
    if (
        reader_applicable("fb", path)
        and outcomes["fb"] != "ok"
        and isinstance(excs.get("fb"), ValueError)
        and str(excs.get("fb")) == "zip without text table"
        and zipm_outcome == "ok"
        and zipm_read_ok >= 1
    ):
        covered["fb"] = "zipm"
    return covered


def _reader_fail_count(path, outcomes, covered):
    n = 0
    for rd in _V_ZIPM_READERS:
        if not reader_applicable(rd, path):
            continue
        o = outcomes[rd]
        if o in ("ok", "skipped"):
            continue
        if rd in covered and covered[rd]:
            continue
        n += 1
    return n


def _reader_hashes_for_hr(h, r, ck_cache):
    ck = _hr_content_key(h, r)
    if ck in ck_cache:
        return ck_cache[ck]
    row_keys, col_keys = set(), set()
    _key_rows_chunked_v4(r, row_keys, col_keys)
    tab_keys = union_vtables(r)
    raw_h = _hash_keyset(row_keys)
    prep_h = ""
    try:
        pt = g2_prep_det.prep_table_det(h, r, collections.Counter())
    except (MemoryError, TimeoutError):
        raise
    except Exception:
        pt = None
    if pt:
        pk, pc = set(), set()
        _key_rows_chunked_v4(pt[1], pk, pc)
        prep_h = _hash_keyset(pk)
    tabs_h = _hash_keyset(tab_keys)
    ck_cache[ck] = (raw_h, prep_h, tabs_h)
    return ck_cache[ck]


def _read_three_readers(path, on_hr=None, ck_cache=None):
    if ck_cache is None:
        ck_cache = {}
    w2, ow, aw, rw, ew = _read_bb_reader_retry("w2", path)
    if on_hr is not None and w2 is not None and w2[1]:
        on_hr(*w2)
    tbl, ot, at, rt, et = _read_bb_reader_retry("tbl", path)
    if on_hr is not None and tbl is not None and tbl[1]:
        on_hr(*tbl)
    fb, of, af, rf, ef = _read_bb_reader_retry("fb", path)
    if on_hr is not None and fb is not None and fb[1]:
        on_hr(*fb)
    bb_hrs = {"w2": w2, "tbl": tbl, "fb": fb}
    bb_outcomes = {"w2": ow, "tbl": ot, "fb": of}
    excs = {"w2": ew, "tbl": et, "fb": ef}
    triggered = _tol_triggered(path, bb_outcomes, bb_hrs)
    variants, otol, _atol, rtol, _etol, tol_header_consumed, _tol_mode = _read_tol_retry(path, triggered)
    tol_tables = []
    tol_pad_rows = None
    if variants:
        for variant, h, r in variants:
            if variant == "pad":
                tol_pad_rows = len(r)
            tol_tables.append((h, r))
            if on_hr is not None:
                on_hr(h, r)
    arff_tables, oarff, _aarf, r_arff, _earf = _read_arff_retry(path)
    if arff_tables and on_hr is not None:
        for _label, h, r in arff_tables:
            on_hr(h, r)
    zipm_hashes = []
    if on_hr is not None:
        # D011-27 B5: members stream into on_hr; only per-table hash triples are kept for the reader log.
        def _zipm_sink(_label, h, r):
            on_hr(h, r)
            zipm_hashes.append(_reader_hashes_for_hr(h, r, ck_cache))

        zipm_tables, ozm, _azm, r_zm, _ezm, zipm_counters = _read_zipm_retry(path, _zipm_sink, zipm_hashes.clear)
        zipm_tables = []
    else:
        zipm_tables, ozm, _azm, r_zm, _ezm, zipm_counters = _read_zipm_retry(path)
    outcomes = {**bb_outcomes, "tol": otol, "arff": oarff, "zipm": ozm}
    retried = {"w2": rw, "tbl": rt, "fb": rf, "tol": rtol, "arff": r_arff, "zipm": r_zm}
    covered = _bb_coverage(
        path,
        outcomes,
        excs,
        otol,
        oarff,
        arff_tables,
        tol_pad_rows,
        tol_header_consumed,
        zipm_outcome=ozm,
        zipm_read_ok=int(zipm_counters.get("_read_ok", 0)),
    )
    reader_fail = _reader_fail_count(path, outcomes, covered)
    group_outcomes = collections.Counter()
    for rd in _V_ZIPM_READERS:
        o = outcomes[rd]
        if reader_applicable(rd, path):
            group_outcomes["%s:%s" % (rd, o)] += 1
        else:
            group_outcomes["na:%s:%s" % (rd, o)] += 1
    group_log = _path_group_reader_log(
        path, bb_hrs, outcomes, retried, ck_cache, covered, tol_tables, arff_tables or [], zipm_tables or [],
        zipm_hashes=zipm_hashes,
    )
    results = {"w2": w2, "tbl": tbl, "fb": fb}
    path_zipm = {k: v for k, v in zipm_counters.items() if not str(k).startswith("_")}
    path_zipm["zipm_has_text_or_arff"] = int(
        path_zipm.get("zipm_members_arff", 0) + path_zipm.get("zipm_members_text", 0) > 0
    )
    path_zipm["info_zip_fb_short"] = _info_zip_fb_short(path, bb_hrs, outcomes)
    return results, reader_fail, group_outcomes, group_log, outcomes, bb_hrs, arff_tables or [], covered, path_zipm, tol_header_consumed, tol_pad_rows


def _path_group_reader_log(path, bb_hrs, outcomes, retried, ck_cache, covered, tol_tables, arff_tables, zipm_tables, zipm_hashes=None):
    empty_h = _hash_keyset(set())
    log = []
    tol_h = _aggregate_hash_triples_v4(tol_tables, ck_cache) if outcomes.get("tol") == "ok" else (empty_h,) * 3
    arff_h = (
        _aggregate_hash_triples_v4([(h, r) for _l, h, r in (arff_tables or [])], ck_cache)
        if outcomes.get("arff") == "ok"
        else (empty_h,) * 3
    )
    zipm_h = (
        _aggregate_hash_triples_v4([(h, r) for _l, h, r in (zipm_tables or [])], ck_cache, zipm_hashes)
        if outcomes.get("zipm") == "ok"
        else (empty_h,) * 3
    )
    extra_hashes = {"tol": tol_h, "arff": arff_h, "zipm": zipm_h}
    readers_hr = (
        ("w2", bb_hrs.get("w2")),
        ("tbl", bb_hrs.get("tbl")),
        ("fb", bb_hrs.get("fb")),
        ("tol", None),
        ("arff", None),
        ("zipm", None),
    )
    for reader, hr in readers_hr:
        applicable = reader_applicable(reader, path)
        outcome = outcomes[reader]
        if reader in extra_hashes:
            raw_h, prep_h, tabs_h = extra_hashes[reader]
        elif hr is not None and hr[1]:
            raw_h, prep_h, tabs_h = _reader_hashes_for_hr(hr[0], hr[1], ck_cache)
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


def _primary_chain_from_results(results, tag):
    if tag == "w2":
        return results["w2"] if results["w2"] is not None else results["fb"]
    return results["tbl"] if results["tbl"] is not None else results["fb"]


def _readers_tagged(pth):
    seq = _read_three_readers(pth[0])
    results = seq[0]
    readers_out = []
    for hr in (results["w2"], results["tbl"], results["fb"]):
        if hr is not None and hr[1]:
            readers_out.append(hr)
    chain = _primary_chain_from_results(results, pth[1])
    return readers_out, chain


_ROW_CHUNK = 50000
_MATCH_FINAL = f"{H}/c26bl/match_result_final.json"
_MATCH_HUBONLY = f"{H}/c26bl/match_result_hubonly.json"
_UNIVERSE_OPEN = f"{H}/fam/union/families_union_open.parquet"


def _load_final_universe():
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


def verify_hold_c26_excluded_count(hrec, members_h, Hs, final_mr, hubonly_mr, universe):
    final_exc = set(map(str, final_mr.get("excluded_record_ids", [])))
    hubonly_exc = set(map(str, hubonly_mr.get("excluded_record_ids", [])))
    final_unread = _final_unread_ids(final_mr)
    cand_recs = set(map(str, (final_mr.get("candidates") or {}).keys())) | set(
        map(str, (hubonly_mr.get("candidates") or {}).keys())
    )
    fam_with_cand = {f for f in Hs if members_h.get(f, set()) & cand_recs}
    fam_of = {r: f for f in Hs for r in members_h.get(f, ())}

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

    return sum(1 for r in hrec if triggers(r))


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


def _vcolvals_accumulate(acc, rows):
    if not rows:
        return
    ncol = max(len(r) for r in rows)
    for j in range(ncol):
        for eu in (False, True):
            slot = acc.setdefault((j, eu), set())
            for row in rows:
                if j < len(row) and row[j] is not None:
                    c = canon_cell5(row[j], eu)
                    if c not in EMPTY:
                        slot.add(c)


def _vcolkeys_emit(acc):
    out = set()
    for vals in acc.values():
        if len(vals) >= 3:
            out.add(key("c", sorted(vals)))
    return out


def _key_rows_chunked_v4(rows, keys, cols):
    col_acc = {}
    for i in range(0, len(rows), _ROW_CHUNK):
        part = rows[i : i + _ROW_CHUNK]
        _vcolvals_accumulate(col_acc, part)
        keys |= union_vrowset(part)
    cols |= _vcolkeys_emit(col_acc)


def _group_scan_paths(entries):
    order, by_rp = [], {}
    for p, tag in entries:
        rp = os.path.realpath(p)
        if rp not in by_rp:
            order.append(rp)
            by_rp[rp] = []
        by_rp[rp].append((p, tag))
    return order, by_rp


def _info_zip_fb_short(path, bb_hrs, outcomes):
    outer, _inner, _is_gz = _path_ext_inner(path)
    if outer != ".zip":
        return 0
    fb = bb_hrs.get("fb")
    if fb is None or not fb[1]:
        return 0
    try:
        member = _v_zip_fallback_member_bytes(path)
        if member is None:
            return 0
        indep = _v_indep_for_text_bytes(member, "fb_member")
        if indep is None:
            return 0
        if len(fb[1]) + 1 < indep:
            return 1
    except Exception:
        return 0
    return 0


def _csv_rowcount_short(path, bb_hrs, outcomes, tol_outcome, tol_pad_rows, tol_header_consumed):
    indep = _v_indep_rows2(path)
    if indep is None:
        return 0

    def _meets(reader, need):
        if not reader_applicable(reader, path) or outcomes.get(reader) != "ok":
            return False
        hr = bb_hrs.get(reader)
        if hr is None or not hr[1]:
            return False
        return len(hr[1]) >= need

    tol_need = indep if not tol_header_consumed else indep - 1
    tol_ok = False
    if tol_outcome == "ok" and tol_pad_rows is not None:
        tol_ok = tol_pad_rows >= tol_need
    if _meets("w2", indep - 1) or _meets("tbl", indep - 1) or _meets("fb", indep - 1) or tol_ok:
        return 0
    return 1


def _read_path_sequential_v4(pth, on_hr, ck_cache=None):
    if ck_cache is None:
        ck_cache = {}
    seq = _read_three_readers(pth[0], on_hr=on_hr, ck_cache=ck_cache)
    (
        results,
        reader_fail,
        group_outcomes,
        group_log,
        outcomes,
        bb_hrs,
        arff_tables,
        covered,
        path_zipm,
        tol_header_consumed,
        tol_pad_rows,
    ) = seq
    chain = _primary_chain_from_results(results, pth[1])
    return (
        chain,
        reader_fail,
        group_outcomes,
        group_log,
        outcomes,
        bb_hrs,
        arff_tables,
        covered,
        path_zipm,
        tol_header_consumed,
        tol_pad_rows,
    )


def _ingest_hr_v4(h, r, rows, tabs, cols, c26, c26sig, ok, nread, nprep, seen_content, nsum, hash_sink=None, prep_track=None):
    """hash_sink (C27-G2-17 review): record (raw_h, prep_h, tabs_h) per content key from the keys actually ingested,
    so the per-reader log needs no second keying pass."""
    nread += 1
    ok += 1
    ck = _hr_content_key(h, r)
    try:
        pt = g2_prep_det.prep_table_det(h, r, collections.Counter())
    except (MemoryError, TimeoutError):
        raise
    except Exception:
        if prep_track is not None:
            prep_track["exc"] = True
            prep_track["exc_n"] = prep_track.get("exc_n", 0) + 1
        pt = None
    else:
        if pt:
            nprep += 1
            if prep_track is not None:
                prep_track["ok"] = True
    if ck in seen_content:
        return ok, nread, nprep, nsum
    seen_content.add(ck)
    nsum += len(r)
    rk = set()
    _key_rows_chunked_v4(r, rk, cols)
    rt = union_vtables(r)
    rows |= rk
    tabs |= rt
    c26.add(
        c26sig(
            list(h),
            [[("" if x is None else x) for x in row] for row in r],
        )["canon_sha"]
    )
    pk = set()
    if pt:
        _key_rows_chunked_v4(pt[1], pk, cols)
        pt_t = union_vtables(pt[1])
        rows |= pk
        tabs |= pt_t
        rt = rt | pt_t
    if hash_sink is not None and ck not in hash_sink:
        hash_sink[ck] = (_hash_keyset(rk), _hash_keyset(pk), _hash_keyset(rt))
    return ok, nread, nprep, nsum


_PRIMARY_CHAIN_MISSING = object()


def _primary_ok_path(pth, chain_hr=_PRIMARY_CHAIN_MISSING):
    if chain_hr is _PRIMARY_CHAIN_MISSING:
        _, chain_hr = _readers_tagged(pth)
    if chain_hr is None:
        return False
    h, r = chain_hr
    try:
        return bool(g2_prep_det.prep_table_det(h, r, collections.Counter()))
    except (MemoryError, TimeoutError):
        raise
    except Exception:
        return False


_PM = None
_VERIFY_RD = None


def _rid_id12(rid):
    return hashlib.sha256(str(rid).encode()).hexdigest()[:12]


def _write_scan_meta(rd, rid, meta):
    if not rd:
        return
    h12 = _rid_id12(rid)
    tmp = os.path.join(rd, ".verify_scan_meta%s_%s.json.tmp" % (_SFX, h12))
    final = os.path.join(rd, ".verify_scan_meta%s_%s.json" % (_SFX, h12))
    with open(tmp, "w") as f:
        json.dump(meta, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, final)
    os.chmod(final, 0o600)


def _load_scan_meta(rd, rid):
    p = os.path.join(rd, ".verify_scan_meta%s_%s.json" % (_SFX, _rid_id12(rid)))
    if os.path.isfile(p):
        return json.load(open(p))
    return None  # caller fails closed (VERIFY_reader_meta_missing) when the record was read


def _bump_reader_verify_counters(C, side, reader_log):
    for entry in reader_log:
        reader = entry["reader"]
        outcome = entry["outcome"]
        suf = _counter_outcome_suffix(outcome)
        if entry["applicable"]:
            C["v_reader_%s_%s_%s" % (side, reader, suf)] += 1
        else:
            C["v_reader_na_%s_%s_%s" % (side, reader, suf)] += 1


def _verify_open_reader_flags(f, Hs, dropF, reader_fail, ok, C):
    if f in Hs:
        if reader_fail > 0:
            C["VERIFY_hold_reader_fail"] += 1
        if not ok:
            C["VERIFY_hold_open_unread"] += 1
    elif f not in dropF:
        if not ok:
            C["VERIFY_trainside_open_unread_kept"] += 1
        if reader_fail > 0:
            C["VERIFY_trainside_reader_fail_kept"] += 1
    if reader_fail > 0 and f not in Hs:
        C["v_trainside_reader_fail"] += 1


def _write_keyhash_verify_jsonl(rd, lines):
    path = os.path.join(rd, "keyhash_verify%s.jsonl" % _SFX)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        for obj in sorted(lines, key=lambda x: x["id12"]):
            f.write(json.dumps(obj, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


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


def _fail_closed_scan_outcome(rid, t0, fail_prim):
    global _ALARM_FIRED
    if _ALARM_FIRED or _vmpeak_over_as_threshold():
        return str(rid), set(), set(), set(), 0, 0, 0, set(), time.time() - t0, fail_prim, 0, 0, 0
    return None


def _v_byte_logical_records(data, filler=b""):
    """Logical records outside double quotes. D011-27 B5 (uci:813 class I): bytes in `filler` (the record's delimiter)
    are not content, so a line of only delimiters is an empty record, as in every reader. Quote-free input takes a
    C-speed path with identical semantics (line breaks: LF, CR, CRLF)."""
    if 34 not in data:
        strip = b" \t" + filler
        return sum(1 for ln in data.splitlines() if ln.strip(strip))
    fill = set(filler)
    in_quotes = False
    has_content = False
    count = 0
    i = 0
    n = len(data)
    while i < n:
        b = data[i]
        if b == 34:
            in_quotes = not in_quotes
        elif not in_quotes and b in (10, 13):
            if has_content:
                count += 1
            has_content = False
            if b == 13 and i + 1 < n and data[i + 1] == 10:
                i += 1
        elif b not in (9, 10, 13, 32) and (in_quotes or b not in fill):
            has_content = True
        i += 1
    if has_content:
        count += 1
    return count


def _v_open_path_bytes(path):
    p = Path(path)
    raw = p.read_bytes()
    if p.name.casefold().endswith(".gz"):
        return gzip.decompress(raw)
    return raw


def _v_arff_lines(raw):
    in_data = False
    n = 0
    for line in raw.splitlines():
        s = line.lstrip()
        if not in_data:
            if s.lower().startswith(b"@data"):
                in_data = True
            continue
        if not s or s.startswith(b"%"):
            continue
        n += 1
    return n


def _v_zip_fallback_member_bytes(path):
    z = zipfile.ZipFile(path)
    ext_set = {e.casefold() for e in BB.TEXT_EXT}
    skip = BB.SKIP_NAME_PARTS
    mem = [
        i
        for i in z.infolist()
        if not i.is_dir()
        and os.path.splitext(i.filename)[1].casefold() in ext_set
        and not any(x in i.filename.casefold() for x in skip)
    ]
    if not mem:
        return None
    info = sorted(mem, key=lambda i: (-i.file_size, i.filename))[0]
    return z.read(info)


def _v_nonblank_line_count_bytes(data):
    n = 0
    line_has = False
    for b in data:
        if b in (10, 13):
            if line_has:
                n += 1
            line_has = False
            continue
        if b not in (9, 32):
            line_has = True
    if line_has:
        n += 1
    return n


def _v_indep_rows2(path):
    try:
        outer, inner, is_gz = _path_ext_inner(path)
        ext = inner if is_gz else outer
        if ext in _TOL_APPLICABLE_EXTS:
            return _v_indep_for_text_bytes(_v_open_path_bytes(path), Path(path).name)
        if ext in (".pq", ".parquet"):
            import pyarrow.parquet as pq

            return pq.read_metadata(path).num_rows
        if ext == ".arff":
            return _v_arff_lines(_v_open_path_bytes(path))
        if outer == ".zip":
            try:
                members = _v_arff_collect_members(path)
            except Exception:
                members = []
            if members:
                return sum(_v_arff_lines(raw) for _lbl, raw in members)
            return None
        return None
    except Exception:
        return None


def _path_rowcount_check(
    path,
    maxrows,
    bb_hrs,
    arff_tables,
    outcomes=None,
    tol_outcome=None,
    tol_pad_rows=None,
    tol_header_consumed=True,
    path_zipm=None,
):
    cls = _path_rowcount_class(path)
    if cls == "csv":
        if outcomes is None:
            return 0, 0
        return 1, _csv_rowcount_short(
            path, bb_hrs, outcomes, tol_outcome, tol_pad_rows, tol_header_consumed
        )
    if cls == "parquet":
        indep = _v_indep_rows2(path)
        if indep is None:
            return 0, 0
        if maxrows < indep:
            return 1, 1
        return 1, 0
    if cls == "arff":
        try:
            members = _v_arff_collect_members(path)
        except Exception:
            return 0, 0
        for label, raw in members:
            n_lines = _v_arff_lines(raw)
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
        pz = path_zipm or {}
        has_ta = int(pz.get("zipm_has_text_or_arff", 0)) > 0
        try:
            members = _v_arff_collect_members(path)
        except Exception:
            members = []
        if members:
            for label, raw in members:
                n_lines = _v_arff_lines(raw)
                n_rows = 0
                if arff_tables:
                    for lbl, _h, rows in arff_tables:
                        if lbl == label:
                            n_rows = len(rows)
                            break
                if n_rows != n_lines:
                    return 1, 1
            return 1, 0
        if int(pz.get("zipm_members_sheet", 0)) + int(pz.get("zipm_members_json", 0)) > 0 and not has_ta:
            return 0, 0
        if not has_ta:
            return 0, 0
        short = int(pz.get("zipm_text_short", 0)) + int(pz.get("zipm_text_long", 0))
        if short:
            return 1, 1
        return 1, 0
    return 0, 0


_v_indep_rows = _v_indep_rows2


def _alarm_handler(signum, frame):
    global _ALARM_FIRED
    _ALARM_FIRED = True
    raise TimeoutError("record wall-clock limit")


def _worker_init(active, started, lock, record_limit_s=None, as_limit=None):
    global _ACTIVE, _STARTED, _ACTIVE_LOCK, _WORKER_RECORD_LIMIT_S
    _ACTIVE, _STARTED, _ACTIVE_LOCK = active, started, lock
    _WORKER_RECORD_LIMIT_S = record_limit_s if record_limit_s is not None else _RECORD_LIMIT_S
    lim = as_limit if as_limit is not None else _AS_LIMIT
    try:
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
    except (ValueError, OSError):
        pass
    signal.signal(signal.SIGALRM, _alarm_handler)


def scan(rid, need_prim=False):
    global _PM, _ACTIVE, _STARTED, _ACTIVE_LOCK, _ALARM_FIRED
    _ALARM_FIRED = False
    pid = os.getpid()
    t0 = time.time()
    fail_prim = True if need_prim else None
    if _ACTIVE_LOCK is not None:
        with _ACTIVE_LOCK:
            _ACTIVE[pid] = (str(rid), t0)
            _STARTED[str(rid)] = (pid, t0)
    signal.alarm(_WORKER_RECORD_LIMIT_S)
    try:
        if _PM is None:
            _PM = pmap()
        rows, tabs, cols, ok, nread, nprep, c26 = set(), set(), set(), 0, 0, 0, set()
        path_primary = []
        seen_content = set()
        nsum_raw = 0
        reader_fail_total = 0
        ck_cache = {}
        reader_log_all = []
        reader_outcomes_total = collections.Counter()
        prep_track = {"ok": False, "exc": False, "exc_n": 0}
        rc_class_checked = collections.Counter()
        rc_class_unchecked = collections.Counter()
        zipm_record = _v_zipm_empty_counters()
        info_zip_fb_short_record = 0
        from sig import sig as c26sig

        entries = sorted(_PM.get(str(rid).casefold(), ()))
        rp_order, by_rp = _group_scan_paths([(p, tag) for p, tag in entries if os.path.exists(p)])
        rc_checked, rc_short = 0, 0
        for rp in rp_order:
            pgroup = by_rp[rp]
            rep_p, rep_tag = pgroup[0]
            pth = (Path(rep_p), rep_tag)
            maxrows = 0

            def _on_hr(h, r):
                nonlocal ok, nread, nprep, maxrows, nsum_raw
                maxrows = max(maxrows, len(r))
                ok, nread, nprep, nsum_raw = _ingest_hr_v4(
                    h, r, rows, tabs, cols, c26, c26sig, ok, nread, nprep, seen_content, nsum_raw,
                    hash_sink=ck_cache,
                    prep_track=prep_track,
                )

            seq_ret = _read_path_sequential_v4(pth, _on_hr, ck_cache)
            if len(seq_ret) == 4:
                chain, rf, roc, rlog = seq_ret
                _outcomes, bb_hrs, arff_tables = {}, {}, []
                path_zipm = _v_zipm_empty_counters()
                tol_header_consumed, tol_pad_rows = True, None
            else:
                (
                    chain,
                    rf,
                    roc,
                    rlog,
                    _outcomes,
                    bb_hrs,
                    arff_tables,
                    _cov,
                    path_zipm,
                    tol_header_consumed,
                    tol_pad_rows,
                ) = seq_ret
            reader_fail_total += rf
            reader_outcomes_total.update(roc)
            reader_log_all.append(rlog)
            for k, v in path_zipm.items():
                if k == "zipm_nontab_by_ext":
                    for ek, n in v.items():
                        zipm_record["zipm_nontab_by_ext"][ek] = zipm_record["zipm_nontab_by_ext"].get(ek, 0) + n
                elif k == "info_zip_fb_short":
                    info_zip_fb_short_record += int(v)
                elif k == "zipm_has_text_or_arff":
                    continue
                else:
                    zipm_record[k] = zipm_record.get(k, 0) + int(v)
            pcls = _path_rowcount_class(rep_p)
            chk, sh = _path_rowcount_check(
                rep_p,
                maxrows,
                bb_hrs,
                arff_tables,
                _outcomes,
                _outcomes.get("tol"),
                tol_pad_rows,
                tol_header_consumed,
                path_zipm,
            )
            if chk:
                rc_checked += 1
                rc_class_checked[pcls] += 1
                if sh:
                    rc_short += 1
            else:
                rc_class_unchecked[pcls] += 1
            if need_prim:
                for p, tag in pgroup:
                    path_primary.append(_primary_ok_path((Path(p), tag), chain))
        werk_el = time.time() - t0
        prim_all = (any(path_primary) if need_prim else None)
        guarded = _fail_closed_scan_outcome(rid, t0, fail_prim)
        if guarded is not None:
            return guarded
        meta = {
            "reader_fail": reader_fail_total,
            "reader_outcomes": dict(reader_outcomes_total),
            "reader_log": reader_log_all,
            "keys_h": _hash_keyset(rows),
            "tabs_h": _hash_keyset(tabs),
            "prep_exc_n": int(prep_track.get("exc_n", 0)),
            "rc_class_checked": dict(rc_class_checked),
            "rc_class_unchecked": dict(rc_class_unchecked),
            "info_zip_fb_short": info_zip_fb_short_record,
        }
        for k, v in zipm_record.items():
            if k == "zipm_nontab_by_ext":
                meta[k] = dict(sorted(v.items()))
            else:
                meta[k] = v
        _write_scan_meta(_VERIFY_RD, rid, meta)
        return str(rid), rows, tabs, cols, ok, nread, nprep, c26, werk_el, prim_all, rc_checked, rc_short, nsum_raw
    except MemoryError:
        return str(rid), set(), set(), set(), 0, 0, 0, set(), time.time() - t0, fail_prim, 0, 0, 0
    except TimeoutError:
        return str(rid), set(), set(), set(), 0, 0, 0, set(), time.time() - t0, fail_prim, 0, 0, 0
    except Exception:
        return str(rid), set(), set(), set(), 0, 0, 0, set(), time.time() - t0, fail_prim, 0, 0, 0
    finally:
        signal.alarm(0)
        if _ACTIVE_LOCK is not None:
            with _ACTIVE_LOCK:
                _ACTIVE.pop(pid, None)


def scan_budgeted(rid, need_prim=False):
    if not g2_budget.enabled():
        return scan(rid, need_prim)
    i12 = g2_budget.id12(rid)
    gib = g2_budget.as_gib_for(i12)
    lim = int(gib * (1024 ** 3))
    if lim > _AS_LIMIT_BIG:
        raise ValueError("budget AS exceeds worker init limit")
    g2_budget.acquire(i12, gib, "verify4.phase2")
    try:
        resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        return scan(rid, need_prim)
    finally:
        g2_budget.release()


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


def _worker_elapsed_within_limit(ret, record_limit_s, idx=8):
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
        if _worker_elapsed_within_limit(ret, record_limit_s, 8):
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


_V_BIG_SUM = 1 << 30
_V_BIG_PACKED = 1 << 27
_V_PACKED_SUFFIXES = frozenset({".zip", ".rar", ".7z", ".tar", ".tgz", ".gz", ".z", ".bz2", ".xz"})
_V_PHASE2_POOL = 1


def _v_zip_needs_phase2(pth):
    """D011-27 B5 (verify4's own rule): all-members zipm makes a zip big when its members sum > 1 GiB or any packed
    member (nested archive / compressed stream) is > 128 MiB."""
    if Path(pth).suffix.casefold() != ".zip":
        return False
    try:
        with zipfile.ZipFile(pth) as z:
            total = 0
            for info in z.infolist():
                if info.is_dir():
                    continue
                total += info.file_size
                if os.path.splitext(info.filename)[1].casefold() in _V_PACKED_SUFFIXES and info.file_size > _V_BIG_PACKED:
                    return True
            return total > _V_BIG_SUM
    except Exception:
        return False


def _record_oversize(rid, pmap):
    ps = pmap.get(str(rid).casefold(), set())
    for p, _tag in ps:
        pth = Path(p)
        if not pth.exists():
            continue
        mx = _zip_largest_member_bytes(pth)
        if mx is not None and mx > OVERSIZE_MEMBER_BYTES:
            return True
        if _v_zip_needs_phase2(pth):
            return True
    return False


def _hold_cols_for_aggregate(nread, nprep, cols):
    if nread > 0 and nprep == 0:
        return cols or set()
    return set()


def _progress_loop(plog, active, lock, total, done_ctr, stop_evt):
    while not stop_evt.wait(60):
        with lock:
            running = len(active)
            elapsed = [time.time() - t0 for _, t0 in active.values()]
        mx_el = max(elapsed) if elapsed else 0
        plog.write(
            f"heartbeat done={done_ctr['n']}/{total} running={running} max_elapsed={mx_el:.1f}s\n"
        )
        plog.flush()


def _watchdog(active, lock, stop_evt, limits_holder):
    while not stop_evt.wait(10):
        now = time.time()
        record_lim = limits_holder.get("record_limit_s", _RECORD_LIMIT_S)
        kill_after = record_lim + _WATCH_GRACE_S
        with lock:
            victims = []
            for pid, (_, t0) in list(active.items()):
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


def _pool_scan(orecs, rd, fam_of, Hs):
    global _COLLECT_STATS, _VERIFY_RD
    _COLLECT_STATS = {"never_started": 0}
    _VERIFY_RD = rd
    plog_path = f"{rd}/progress_verify{_SFX}.log"
    with open(plog_path, "w") as plog:
        pm = pmap()
        oversize = {rid for rid in orecs if _record_oversize(rid, pm)}
        n_os_h = sum(1 for rid in oversize if fam_of.get(rid) in Hs)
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
        done_ctr = mgr.dict({"n": 0})
        stop_evt = threading.Event()
        t_prog = threading.Thread(target=_progress_loop, args=(plog, active, lock, len(orecs), done_ctr, stop_evt), daemon=True)
        t_watch = threading.Thread(target=_watchdog, args=(active, lock, stop_evt, limits_holder), daemon=True)
        t_prog.start()
        t_watch.start()

        def _on_timeout(r):
            return (
                (str(r), set(), set(), set(), 0, 0, 0, set(), 0.0, True, 0, 0, 0)
                if fam_of.get(r) in Hs
                else (str(r), set(), set(), set(), 0, 0, 0, set(), 0.0, None, 0, 0, 0)
            )

        def _done_cb(_res, _done=done_ctr, _lock=lock):
            with _lock:
                _done["n"] = _done["n"] + 1

        by_rid = {}

        def _process_collected(collected):
            for item in collected:
                rid, worker_el = item[0], item[8]
                by_rid[rid] = item
                if worker_el > 30:
                    h12 = hashlib.sha256(str(rid).encode()).hexdigest()[:12]
                    plog.write(f"slow id={h12} elapsed={worker_el:.1f}s\n")
                    plog.flush()

        plog.write("phase=1\n")
        plog.flush()
        limits_holder["record_limit_s"] = _RECORD_LIMIT_S
        if phase1_recs:
            wall_t0 = time.time()
            with Pool(
                64,
                maxtasksperchild=1,
                initializer=_worker_init,
                initargs=(active, started, lock),
            ) as pool:
                asyncs = [
                    (rid, pool.apply_async(scan, (rid, fam_of.get(rid) in Hs), callback=_done_cb))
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
            if g2_budget.enabled():
                p2_workers = max(1, min(8, p2_n))
            else:
                p2_workers = max(1, min(_V_PHASE2_POOL, p2_n))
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
                initargs=(active, started, lock, _RECORD_LIMIT_BIG_S, _AS_LIMIT_BIG),
            ) as pool:
                asyncs = [
                    (
                        rid,
                        pool.apply_async(
                            scan_budgeted,
                            (rid, fam_of.get(rid) in Hs),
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


def count_excluded_record_shared_verify(exc_fams, hold, trainside):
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


def main(sf, tp, up, rd):
    exc_cfg = load_g2_exclusion_config()
    exc_fams = frozenset(exc_cfg["families"]) if exc_cfg else frozenset()
    filt_path = f"{rd}/trainside_filter.json"
    C = collections.Counter(
        {
            k: 0
            for k in [
                "VERIFY_shared_rows_after",
                "VERIFY_shared_table_after",
                "VERIFY_shared_tx_after",
                "VERIFY_shared_gtin_after",
                "VERIFY_hold_open_unread",
                "VERIFY_family_neither_side",
                "VERIFY_record_in_both_sides",
                "VERIFY_hold_product_unkeyed",
                "VERIFY_trainside_product_unkeyed_kept",
                "VERIFY_trainside_open_unread_kept",
                "VERIFY_nonce_mismatch",
                "VERIFY_det_not_pass",
                "VERIFY_filter_missing",
                "VERIFY_hold_family_no_members",
                "VERIFY_tpa_conflict",
                "VERIFY_hold_c26_excluded_records",
                "VERIFY_hold_dsld_purge_touched",
                "VERIFY_hold_units_tables_short",
                "VERIFY_hold_table_c26_canon",
                "VERIFY_hold_reader_fail",
                "VERIFY_trainside_col_kept",
                "VERIFY_trainside_reader_fail_kept",
                "VERIFY_reader_meta_missing",
                "VERIFY_hold_prep_exception",
                "VERIFY_trainside_prep_exception_kept",
                "VERIFY_excluded_family_trainside",
                "VERIFY_excluded_family_unknown",
                "VERIFY_excluded_record_shared",
                "VERIFY_exclusion_mismatch",
                "VERIFY_excluded_record_count_mismatch",
            ]
        }
    )
    if not os.path.isfile(filt_path):
        C["VERIFY_filter_missing"] = 1
        res = {"version": "g2_verify4", "counts": dict(sorted(C.items()))}
        wjson = f"{rd}/g2_verify_result{_SFX}.json.tmp"
        with open(wjson, "w") as f:
            json.dump(res, f, indent=1, sort_keys=True)
        os.replace(wjson, f"{rd}/g2_verify_result{_SFX}.json")
        print(json.dumps(res, sort_keys=True), flush=True)
        sys.exit(1)
    det = json.load(open(f"{rd}/g2_det_result.json"))
    flt = json.load(open(filt_path))
    C["VERIFY_det_not_pass"] = int(det["counts"].get("G2_DET_STOPS_ZERO") != 1)
    det_exc = det.get("exclusions")
    my_exc = exclusion_result_meta(exc_cfg)
    C["VERIFY_exclusion_mismatch"] = int(det_exc != my_exc)
    C["VERIFY_nonce_mismatch"] = int(
        det.get("nonce") != flt.get("nonce")
        or det.get("filter_sha256") != hashlib.sha256(open(filt_path, "rb").read()).hexdigest()
    )
    import pandas as pd

    fams = json.load(open(sf))["families"]
    tpa = json.load(open(tp))
    all_fids = {str(f["family_id"]) for f in fams}
    T = set(map(str, tpa["TRAIN"])) | set(map(str, tpa["PILOT"])) | {"%s" % f["family_id"] for f in fams if f["forced"] == "TRAIN"}
    Hs = {"%s" % f["family_id"] for f in fams if f["forced"] is None} - T
    if exc_fams:
        C["excluded_families_n"] = len(exc_fams)
        C["excluded_hold_families_n"] = sum(1 for f in exc_fams if f in Hs)
        C["VERIFY_excluded_family_unknown"] = sum(1 for f in exc_fams if f not in all_fids)
        C["VERIFY_excluded_family_trainside"] = sum(1 for f in exc_fams if f in T)
        T -= exc_fams
        Hs -= exc_fams
        C["VERIFY_excluded_record_shared"] = count_excluded_record_shared_verify(exc_fams, Hs, T)
    src = {"%s" % f["family_id"]: f["source_type"] for f in fams}
    C["VERIFY_family_neither_side"] = len(set(src) - exc_fams - T - Hs)
    fz = {"%s" % f["family_id"]: f["forced"] for f in fams}
    tT = set(map(str, tpa["TRAIN"]))
    tP = set(map(str, tpa["PILOT"]))
    C["VERIFY_tpa_conflict"] = (
        len(tT & tP)
        + sum(fz.get(x, "?") not in (None, "TRAIN") for x in tT)
        + sum(fz.get(x, "?") not in (None, "PILOT") for x in tP)
    )
    fam_of = {}
    side = collections.defaultdict(set)
    members_h = collections.defaultdict(set)
    exc_rows_v = 0
    for p in ("fam/union/families_union_open.parquet", "fam/union/families_union_dsld_fdc.parquet", "fam/w2/families_w2.parquet"):
        d = pd.read_parquet(f"{H}/{p}", columns=["record_id", "family_id"])
        for r, f in zip(map(str, d.record_id), map(str, d.family_id)):
            if f in exc_fams:
                exc_rows_v += 1
                continue
            if f in Hs or f in T:
                side[r].add("H" if f in Hs else "T")
                fam_of.setdefault(r, f)
                if f in Hs:
                    members_h[f].add(r)
    if exc_fams:
        C["excluded_parquet_rows_n"] = exc_rows_v
        if exc_cfg.get("expected_records_n") is not None:
            C["VERIFY_excluded_record_count_mismatch"] = int(exc_rows_v != exc_cfg["expected_records_n"])
    C["VERIFY_record_in_both_sides"] = sum(len(v) > 1 for v in side.values())
    C["VERIFY_hold_family_no_members"] = len(Hs - {fam_of[r] for r in side if "H" in side[r]})
    hrec = {r for r in side if "H" in side[r]}
    final_mr = json.load(open(_MATCH_FINAL))
    hubonly_mr = json.load(open(_MATCH_HUBONLY))
    C["VERIFY_hold_c26_excluded_records"] = verify_hold_c26_excluded_count(
        hrec, members_h, Hs, final_mr, hubonly_mr, _load_final_universe()
    )
    th = set()
    for fn in ("dsld_ids_c26_all.json", "dsld_ids_c26_hub.json", "dsld_ids_c26_main.json"):
        for v in json.load(open(f"{H}/c26bl/{fn}")).get("id_hashes_by_pattern", {}).values():
            th |= set(v)
    C["VERIFY_hold_dsld_purge_touched"] = sum(
        hashlib.sha256(("dsld:%d" % int(r[5:])).encode()).hexdigest()[:16] in th for r in hrec if r.startswith("dsld:")
    )
    c26canon = set()
    for fn in ("blocklist_c26_all.json", "blocklist_c26_hub.json", "blocklist_c26_main.json"):
        c26canon |= {t["canon_sha"] for t in json.load(open(f"{H}/c26bl/{fn}"))["tables"]}
    dropF = set(map(str, flt["drop_open_families"]))
    dropP = set(map(str, flt["drop_products"]))
    orecs = sorted(r for r in side if src[fam_of[r]] == "open")
    res = _pool_scan(orecs, rd, fam_of, Hs)
    C["v_open_never_started"] = _COLLECT_STATS.get("never_started", 0)
    prim_all = {}
    HK, HT, HC = set(), set(), set()
    TK = collections.defaultdict(set)
    TTb = collections.defaultdict(set)
    TC = collections.defaultdict(set)
    C["v_reader_rowcount_checked"] = 0
    C["VERIFY_hold_reader_rowcount_short"] = 0
    C["VERIFY_trainside_rowcount_short_kept"] = 0
    C["v_hold_open_raw_rows_sum"] = 0
    C["v_hold_reader_rowcount_unchecked"] = 0
    C["v_trainside_reader_fail"] = 0
    _zipm_counter_names = [k for k in _v_zipm_empty_counters() if k != "zipm_nontab_by_ext"]
    keyhash_lines = []
    for rid, rows, tabs, cols, ok, nread, nprep, c26, _werk, pall, rc_checked, rc_short, nsum_raw in res:
        f = fam_of[rid]
        meta = _load_scan_meta(rd, rid)
        if meta is None:
            # Review fix (C27-G2-17): a read record without its reader sidecar must not pass as reader_fail 0.
            if ok and (f in Hs or f not in dropF):
                C["VERIFY_reader_meta_missing"] += 1
            meta = {"reader_fail": 0, "reader_log": [], "reader_outcomes": {}}
        reader_fail = int(meta.get("reader_fail", 0))
        reader_log = meta.get("reader_log") or []
        side_code = "H" if f in Hs else "T"
        for path_log in reader_log:
            _bump_reader_verify_counters(C, side_code, path_log)
            for ent in path_log:
                if not isinstance(ent, dict):
                    continue
                cb = ent.get("covered_by")
                if cb:
                    C["v_reader_covered_%s_%s_by_%s" % (side_code, ent["reader"], cb)] += 1
        _verify_open_reader_flags(f, Hs, dropF, reader_fail, ok, C)
        if int(meta.get("info_zip_fb_short", 0)) > 0:
            C["info_zip_fb_short_%s" % side_code] += int(meta.get("info_zip_fb_short", 0))
        for zname in _zipm_counter_names:
            C["info_zipm_%s_%s" % (side_code, zname.replace("zipm_", ""))] += int(meta.get(zname, 0))
        for ext, n in (meta.get("zipm_nontab_by_ext") or {}).items():
            C["info_zipm_%s_nontab_%s" % (side_code, ext)] += int(n)
        C["info_zip_members_%s_total" % side_code] += int(meta.get("zip_members_total", 0))
        C["info_zip_members_%s_tabular_unread" % side_code] += int(meta.get("zip_tabular_unread", 0))
        C["info_zip_nested_%s" % side_code] += int(meta.get("zip_nested", 0))
        kh_status = "fail" if reader_fail > 0 else "ok"
        keyhash_lines.append(
            {
                "id12": _rid_id12(rid),
                "side": side_code,
                "status": kh_status,
                "keys_h": meta.get("keys_h") or _hash_keyset(rows),
                "tabs_h": meta.get("tabs_h") or _hash_keyset(tabs),
                "reader_log": reader_log,
            }
        )
        C["v_reader_rowcount_checked"] += int(rc_checked)
        for cls, n in (meta.get("rc_class_checked") or {}).items():
            C["v_rowcount_checked_%s_%s" % (side_code, cls)] += int(n)
        for cls, n in (meta.get("rc_class_unchecked") or {}).items():
            C["v_rowcount_unchecked_%s_%s" % (side_code, cls)] += int(n)
        prep_exc_n = int(meta.get("prep_exc_n", 0))
        if prep_exc_n > 0 and ok:
            if f in Hs:
                C["VERIFY_hold_prep_exception"] += 1
            elif f not in dropF:
                C["VERIFY_trainside_prep_exception_kept"] += 1
        if f in Hs and nread > 0 and not rc_checked:
            C["v_hold_reader_rowcount_unchecked"] += 1
        if rc_short > 0 and f in Hs:
            C["VERIFY_hold_reader_rowcount_short"] += 1
        elif rc_short > 0 and f not in dropF:
            C["VERIFY_trainside_rowcount_short_kept"] += 1
        if pall is not None:
            prim_all[rid] = pall
        if f in Hs:
            HK |= rows
            HT |= tabs
            HC |= _hold_cols_for_aggregate(nread, nprep, cols)
            C["v_hold_open_raw_rows_sum"] += nsum_raw
            C["VERIFY_hold_table_c26_canon"] += int(bool(c26 & c26canon))
        elif f not in dropF:
            TK[f] |= rows
            TTb[f] |= tabs
            TC[f] |= cols or set()
    C["v_hold_open_rowkeys_reads"] = len(HK)
    Ucnt = {}
    with open(up) as fh:
        for line in fh:
            u = json.loads(line)
            if u["source_type"] == "open":
                Ucnt[str(u["family_id"])] = len(u.get("tables", []))
    for f in Hs:
        if src.get(f) != "open":
            continue
        need = sum(prim_all.get(r, False) for r in members_h.get(f, ()))
        if Ucnt.get(f, 0) < need:
            C["VERIFY_hold_units_tables_short"] += 1
    hk_before_units = len(HK)
    with open(up) as fh:
        for line in fh:
            u = json.loads(line)
            f = str(u["family_id"])
            if u["source_type"] != "open":
                continue
            for t in u.get("tables", []):
                ks = union_vrowset(t["rows"])
                ts = union_vtables(t["rows"])
                if f in Hs:
                    HK |= ks
                    HT |= ts
                elif f in T and f not in dropF:
                    TK[f] |= ks
                    TTb[f] |= ts
    C["v_hold_units_rowkeys_added"] = len(HK) - hk_before_units
    C["v_hold_open_rowkeys"] = len(HK)
    C["v_trainside_open_families_kept"] = len(TK)
    C["VERIFY_shared_rows_after"] = sum(len(v & HK) for v in TK.values())
    C["VERIFY_shared_table_after"] = sum(bool(v & HT) for v in TTb.values())
    C["VERIFY_trainside_col_kept"] = sum(bool(v & HC) for f, v in TC.items() if f not in dropF)
    prods = {r for r in side if src[fam_of[r]] != "open"}
    keys = {}
    z = zipfile.ZipFile(f"{H}/raw/DSLD-full-database-JSON.zip")
    names = set(z.namelist())
    for r in prods:
        n = f"DSLD-full-database-JSON/{r[5:]}.json"
        if r.startswith("dsld:") and n in names:
            d = json.loads(z.read(n))
            cap, full, _ = parse_dsld_label(d)
            keys[r] = (union_vtx(cap) | union_vtx(full), V3.vgtin(d.get("upcSku")))
    import ijson

    z2 = zipfile.ZipFile(f"{H}/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:%s" % it.get("fdcId")
            if r in prods:
                cap, full, _ = parse_fdc_ingredients(it.get("ingredients"))
                keys[r] = (union_vtx(cap) | union_vtx(full), V3.vgtin(it.get("gtinUpc")))
    HTx, HG = set(), set()
    for r in prods:
        if "H" in side[r]:
            if r not in keys:
                C["VERIFY_hold_product_unkeyed"] += 1
                continue
            HTx |= keys[r][0]
            HG |= keys[r][1]
    for r in prods:
        if "H" in side[r] or r in dropP:
            continue
        if r not in keys:
            C["VERIFY_trainside_product_unkeyed_kept"] += 1
            continue
        C["VERIFY_shared_tx_after"] += bool(keys[r][0] & HTx)
        C["VERIFY_shared_gtin_after"] += bool(keys[r][1] & HG)
    hold_prods = {r for r in prods if "H" in side[r]}
    train_prods_kept = {r for r in prods if r not in dropP and "T" in side[r]}
    C["VERIFY_trainside_product_id_shared"] = len(train_prods_kept & hold_prods)
    C["G2_VERIFY_ZERO"] = int(all(v == 0 for k, v in C.items() if k.startswith("VERIFY_")))
    keyhash_sha256 = _write_keyhash_verify_jsonl(rd, keyhash_lines)
    res_out = {
        "version": "g2_verify4",
        "nonce": flt.get("nonce"),
        "exclusions": my_exc,
        "counts": dict(sorted(C.items())),
        "filter_sha256": det.get("filter_sha256"),
        "keyhash_sha256": keyhash_sha256,
    }
    tmp = f"{rd}/g2_verify_result{_SFX}.json.tmp"
    with open(tmp, "w") as f:
        json.dump(res_out, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, f"{rd}/g2_verify_result{_SFX}.json")
    print(json.dumps(res_out, sort_keys=True), flush=True)
    sys.exit(0 if C["G2_VERIFY_ZERO"] else 1)


if __name__ == "__main__":
    main(*sys.argv[1:5])
