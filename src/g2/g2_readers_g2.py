"""G2-owned tolerant CSV and ARFF readers (D011-26 S4a). Stdlib + pyarrow only."""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import os
import bz2
import lzma
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import pyarrow.parquet as pq

_CAND_DELIM = [",", ";", "\t", "|"]
_NUMERIC_TOKEN = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")
_ARCHIVE_UNSUPPORTED_EXT = frozenset({".rar", ".7z", ".z", ".tar", ".tgz", ".bz2", ".xz"})
# D011-27 B5: multi-member archives walked via libarchive bsdtar (only RAR/7z reader on the Hub; shared with verify4,
# disclosed). Single-stream compressors are decompressed in-process and classified under the inner name.
_ZIPM_DIR_ARCHIVE_EXT = frozenset({".rar", ".7z", ".tar", ".tgz"})
_ZIPM_BIN_MAGIC = (b"PK\x03\x04", b"\x1f\x8b", b"PAR1", b"\xd0\xcf\x11\xe0", b"Rar!", b"\x37\x7a\xbc\xaf\x27\x1c",
                   b"%PDF-", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"\x1f\x9d", b"BZh", b"\xfd7zXZ\x00")
_APPLEDOUBLE_MAGIC = (b"\x00\x05\x16\x07", b"\x00\x05\x16\x00")
_BSDTAR_CANDIDATES = ("/opt/tljh/user/bin/bsdtar", "/usr/bin/bsdtar", "/usr/local/bin/bsdtar")
_TEXT_EXT_EXTRA = frozenset({".csv", ".tsv", ".txt", ".dat", ".data"})
_ATTR_LINE = re.compile(
    r"^\s*@attribute\s+"
    r"(?:'([^']*)'|\"([^\"]*)\"|(\S+))\s+(.+?)\s*$",
    re.IGNORECASE,
)
_RELATION = re.compile(r"^\s*@relation\b", re.IGNORECASE)
_DATA = re.compile(r"^\s*@data\b", re.IGNORECASE)
_SPARSE = re.compile(r"^\s*\{(.+)\}\s*$")


def _raise_csv_field_limit() -> None:
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            return
        except OverflowError:
            limit = int(limit / 10)


_raise_csv_field_limit()


def decode_text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def open_bytes(path: os.PathLike[str] | str) -> bytes:
    p = Path(path)
    raw = p.read_bytes()
    name = p.name.casefold()
    if name.endswith(".gz"):
        return gzip.decompress(raw)
    return raw


def _inner_basename(name: str) -> str:
    n = name
    if n.casefold().endswith(".gz"):
        n = n[:-3]
    return n


def choose_delim(txt: str, name: str) -> str:
    inner = _inner_basename(os.path.basename(name))
    ext = os.path.splitext(inner)[1].casefold()
    if ext == ".tsv":
        return "\t"
    first = ""
    for line in txt.splitlines():
        if line.strip():
            first = line
            break
    best = _CAND_DELIM[0]
    best_n = -1
    for d in _CAND_DELIM:
        n = first.count(d)
        if n > best_n:
            best_n = n
            best = d
    return best


def _nonblank_rows(rows: list[list[str]]) -> list[list[str]]:
    out: list[list[str]] = []
    for r in rows:
        if any(c.strip() for c in r):
            out.append(r)
    return out


def _table_sig(headers: list[str], rows: list[list[str | None]]) -> tuple[tuple[str, ...], tuple[tuple[str | None, ...], ...]]:
    return (tuple(headers), tuple(tuple(r) for r in rows))


def _parse_csv_rows(txt: str, delim: str, quoting: int = csv.QUOTE_MINIMAL) -> list[list[str]]:
    # D011-27 B6 class G4: newline="" (as the csv docs require) so a bare CR ends a record instead of raising
    # "new-line character seen in unquoted field"; LF and CRLF input parse exactly as before.
    return list(csv.reader(io.StringIO(txt, newline=""), delimiter=delim, quoting=quoting))


_ULINE_SPLIT = re.compile(r"\r\n|\r|\n")


def _ulines(txt: str) -> list[str]:
    """D011-27 B6: physical lines split on CRLF, CR and LF only (the csv module's record terminators), not on the extra
    separators str.splitlines() knows (VT, FF, FS/GS/RS, NEL, U+2028/9), so ws-mode rows and counts agree."""
    return _ULINE_SPLIT.split(txt)


def _csv_record_count(txt: str, delim: str) -> int:
    """D011-27 B6 class G: det5's independent logical-record count for delimited text, a find()-driven scanner with
    the csv module's QUOTE_MINIMAL / doublequote / non-strict semantics: a quote opens a quoted field only as the first
    character of a field; inside it '""' is a literal quote and a lone quote closes it; characters after the closing
    quote up to the next delimiter or line break belong to the same field; a quoted field may span line breaks and is
    closed by EOF. A record counts when any cell holds a non-whitespace character (as _nonblank_rows)."""
    n = len(txt)
    stop = re.compile("[" + re.escape(delim) + "\r\n]")
    if '"' not in txt:
        content = re.compile("[^\\s" + re.escape(delim) + "]")
        return sum(1 for ln in _ulines(txt) if content.search(ln))
    count = 0
    i = 0
    while i < n:
        has = False
        while True:
            if i < n and txt[i] == '"':
                i += 1
                while True:
                    j = txt.find('"', i)
                    if j < 0:
                        if not has and txt[i:].strip():
                            has = True
                        i = n
                        break
                    if not has and txt[i:j].strip():
                        has = True
                    if j + 1 < n and txt[j + 1] == '"':
                        has = True
                        i = j + 2
                        continue
                    i = j + 1
                    break
            m = stop.search(txt, i)
            k = m.start() if m else n
            if not has and txt[i:k].strip():
                has = True
            i = k
            if i >= n:
                break
            c = txt[i]
            if c == delim:
                i += 1
                continue
            if c == "\r" and i + 1 < n and txt[i + 1] == "\n":
                i += 2
            else:
                i += 1
            break
        if has:
            count += 1
    return count


def _build_pad(header: list[str], data: list[list[str]], m: int) -> tuple[list[str], list[list[str | None]]]:
    w = len(header)
    headers = header + ["_g2x%d" % j for j in range(w, m)]
    rows: list[list[str | None]] = []
    for r in data:
        row: list[str | None] = list(r)
        if len(row) < m:
            row.extend([None] * (m - len(row)))
        rows.append(row)
    return headers, rows


def _build_jointail(header: list[str], data: list[list[str]], delim: str) -> tuple[list[str], list[list[str | None]]]:
    w = len(header)
    rows: list[list[str | None]] = []
    for r in data:
        if len(r) > w:
            joined: list[str | None] = [*(r[: w - 1]), delim.join(r[w - 1 :])]
            rows.append(joined)
        else:
            row: list[str | None] = list(r)
            if len(row) < w:
                row.extend([None] * (w - len(row)))
            rows.append(row)
    return list(header), rows


def _first_nonblank_line(txt: str) -> str:
    for line in txt.splitlines():
        if line.strip():
            return line
    return ""


def tolerant_text_mode(txt: str, name: str) -> str:
    inner = _inner_basename(os.path.basename(name))
    ext = os.path.splitext(inner)[1].casefold()
    if ext == ".tsv":
        return "delim"
    first = _first_nonblank_line(txt)
    if not first:
        return "delim"
    if any(ch in first for ch in _CAND_DELIM):
        return "delim"
    if len(first.split()) >= 2:
        return "ws"
    return "delim"


def read_tolerant_text(
    txt: str, name: str
) -> tuple[list[tuple[str, list[str], list[list[str | None]]]], bool, str]:
    mode = tolerant_text_mode(txt, name)
    if mode == "ws":
        raw_rows = [line.split() for line in _ulines(txt) if line.strip()]
        if not raw_rows:
            raise ValueError("no rows")
        m = max(len(r) for r in raw_rows)
        if m < 2:
            raise ValueError("header too narrow")
        # D011-27 B6 class G3: a file with a single record is one data row (headerless), not a header with no data.
        headerless = all(_NUMERIC_TOKEN.match(t) for t in raw_rows[0]) or len(raw_rows) == 1
        if headerless:
            headers = ["_g2c%d" % j for j in range(m)]
            data = raw_rows
            header_consumed = False
        else:
            headers = raw_rows[0]
            data = raw_rows[1:]
            header_consumed = True
            if not data:
                raise ValueError("no data rows")
        h_pad, r_pad = _build_pad(headers, data, m)
        return [("pad", h_pad, r_pad)], header_consumed, "ws"

    delim = choose_delim(txt, name)
    kept = _nonblank_rows(_parse_csv_rows(txt, delim))
    if not kept:
        raise ValueError("no rows")
    header = kept[0]
    w = len(header)
    m = max(len(r) for r in kept)
    header_consumed = True
    if w < 2 and m < 2:
        # D011-27 B5 class B: a one-column table is a table; a numeric first cell is data, not a header.
        if _NUMERIC_TOKEN.match(header[0].strip()):
            header = ["_g2c0"]
            data = kept
            header_consumed = False
        else:
            data = kept[1:]
    else:
        # D011-27 B6 class G2: a first record narrower than later ones is still the header; _build_pad names the extra
        # columns (_g2x*), so nothing is dropped ("header too narrow" no longer raises).
        data = kept[1:]
    if not data:
        # D011-27 B6 class G3: a single record is one headerless data row.
        header = ["_g2c%d" % j for j in range(m)]
        data = kept
        header_consumed = False
    wider = any(len(r) > w for r in data)

    out: list[tuple[str, list[str], list[list[str | None]]]] = []
    seen: set[tuple[tuple[str, ...], tuple[tuple[str | None, ...], ...]]] = set()

    def add(variant: str, headers: list[str], rows: list[list[str | None]]) -> None:
        sig = _table_sig(headers, rows)
        if sig in seen:
            return
        seen.add(sig)
        out.append((variant, headers, rows))

    h_pad, r_pad = _build_pad(header, data, m)
    add("pad", h_pad, r_pad)
    if wider:
        h_j, r_j = _build_jointail(header, data, delim)
        add("jointail", h_j, r_j)
    if '"' in txt:
        kept_q = _nonblank_rows(_parse_csv_rows(txt, delim, quoting=csv.QUOTE_NONE))
        if kept_q:
            hq = kept_q[0]
            wq = len(hq)
            if wq >= 2 and len(kept_q) > 1:
                dq = kept_q[1:]
                mq = max(len(r) for r in kept_q)
                h_pq, r_pq = _build_pad(hq, dq, mq)
                add("qnone", h_pq, r_pq)
    return out, header_consumed, "delim"


def read_tolerant_csv(path: os.PathLike[str] | str) -> list[tuple[str, list[str], list[list[str | None]]]]:
    raw = open_bytes(path)
    txt = decode_text(raw)
    name = os.path.basename(str(path))
    variants, _hc, _mode = read_tolerant_text(txt, name)
    return variants


def tolerant_data_rows(path: os.PathLike[str] | str) -> int:
    raw = open_bytes(path)
    txt = decode_text(raw)
    name = os.path.basename(str(path))
    variants, _hc, _mode = read_tolerant_text(txt, name)
    for variant, _headers, rows in variants:
        if variant == "pad":
            return len(rows)
    raise ValueError("pad variant missing")


def independent_logical_records_text(txt: str, name: str) -> int:
    """D011-27 B6 class G: counted under the delimiter the reader uses (choose_delim). csv.Sniffer picked a different
    delimiter on prose-like text, which moves quote semantics and blank-record detection and produced false short/long
    results; the count itself is _csv_record_count (own scanner, not the csv module)."""
    if tolerant_text_mode(txt, name) == "ws":
        return sum(1 for line in _ulines(txt) if line.strip())
    return _csv_record_count(txt, choose_delim(txt, name))


def independent_logical_records(path: os.PathLike[str] | str) -> int | None:
    try:
        p = Path(path)
        low = p.name.casefold()
        if not (
            low.endswith(".csv")
            or low.endswith(".tsv")
            or low.endswith(".txt")
            or low.endswith(".csv.gz")
            or low.endswith(".tsv.gz")
            or low.endswith(".txt.gz")
        ):
            return None
        raw = open_bytes(p)
        txt = decode_text(raw)
        return independent_logical_records_text(txt, p.name)
    except Exception:
        return None


def _arff_cell(s: str) -> str | None:
    s = s.strip()
    if s == "?":
        return None
    return s


def _split_escaped(line: str) -> list[str]:
    values: list[str] = []
    current: list[str] = []
    quote: str | None = None
    escaped = False
    for ch in line:
        if escaped:
            current.append(ch)
            escaped = False
        elif ch == "\\" and quote:
            escaped = True
        elif quote:
            if ch == quote:
                quote = None
            else:
                current.append(ch)
        elif ch in ("'", '"'):
            quote = ch
        elif ch == ",":
            values.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if quote:
        raise ValueError("unterminated quoted ARFF value")
    values.append("".join(current).strip())
    return values


def _parse_dense_line(line: str, n: int) -> list[str | None]:
    for quote in ("'", '"'):
        try:
            row = next(
                csv.reader(
                    io.StringIO(line),
                    delimiter=",",
                    quotechar=quote,
                    skipinitialspace=True,
                )
            )
        except csv.Error:
            continue
        if len(row) == n:
            return [_arff_cell(c) for c in row]
    try:
        values = _split_escaped(line)
    except ValueError:
        raise ValueError("arff row width mismatch") from None
    if len(values) == n:
        return [_arff_cell(c) for c in values]
    raise ValueError("arff row width mismatch")


def _parse_sparse_line(line: str, n: int) -> list[str | None]:
    m = _SPARSE.match(line.strip())
    if not m:
        raise ValueError("arff sparse line invalid")
    row: list[str | None] = ["0"] * n
    body = m.group(1).strip()
    if not body:
        if n == 0:
            return row
        return row
    for part in body.split(","):
        part = part.strip()
        if not part:
            continue
        bits = part.split()
        if len(bits) != 2:
            raise ValueError("arff sparse token invalid")
        idx_s, val_s = bits
        idx = int(idx_s)
        if idx < 0 or idx >= n:
            raise ValueError("arff sparse index out of range")
        row[idx] = _arff_cell(val_s)
    return row


def parse_arff(raw: bytes) -> tuple[list[str], list[list[str | None]]]:
    txt = decode_text(raw)
    attrs: list[str] = []
    in_data = False
    rows: list[list[str | None]] = []
    saw_data = False
    for line in txt.splitlines():
        if in_data:
            s = line.strip()
            if not s or s.startswith("%"):
                continue
            if s.startswith("{"):
                rows.append(_parse_sparse_line(s, len(attrs)))
            else:
                rows.append(_parse_dense_line(s, len(attrs)))
            continue
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        if _DATA.match(s):
            in_data = True
            saw_data = True
            continue
        if _RELATION.match(s):
            continue
        m = _ATTR_LINE.match(line)
        if m:
            name = m.group(1) or m.group(2) or m.group(3)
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


def arff_data_lines(raw: bytes) -> int:
    txt = decode_text(raw)
    in_data = False
    n = 0
    for line in txt.splitlines():
        s = line.strip()
        if not in_data:
            if _DATA.match(s):
                in_data = True
            continue
        if not s or s.startswith("%"):
            continue
        n += 1
    return n


def _member_label(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]


def _is_arff_member(name: str, data: bytes) -> bool:
    if name.casefold().endswith(".arff"):
        return True
    txt = decode_text(data)
    for line in txt.splitlines():
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        return bool(_RELATION.match(s))
    return False


def arff_members(path: os.PathLike[str] | str) -> list[tuple[str, bytes]]:
    p = Path(path)
    low = p.name.casefold()
    if low.endswith(".arff") or low.endswith(".arff.gz"):
        return [("self", open_bytes(p))]
    if low.endswith(".zip"):
        z = zipfile.ZipFile(p)
        picked: list[tuple[str, str, bytes]] = []
        for info in z.infolist():
            if info.is_dir():
                continue
            if info.filename.casefold().endswith(".arff"):
                picked.append((info.filename, _member_label(info.filename), z.read(info)))
                continue
            with z.open(info) as fh:
                head = fh.read(65536)
            if _is_arff_member(info.filename, head):
                picked.append((info.filename, _member_label(info.filename), z.read(info)))
        picked.sort(key=lambda t: t[0].casefold())
        return [(label, data) for _name, label, data in picked]
    raise ValueError("not an arff path")


def read_arff_path(path: os.PathLike[str] | str) -> list[tuple[str, list[str], list[list[str | None]]]]:
    members = arff_members(path)
    if not members:
        raise ValueError("no arff members")
    out: list[tuple[str, list[str], list[list[str | None]]]] = []
    for label, raw in members:
        headers, rows = parse_arff(raw)
        out.append((label, headers, rows))
    return out


def parquet_rows(path: os.PathLike[str] | str) -> int:
    return pq.ParquetFile(path).metadata.num_rows


def _magic_class(data: bytes) -> str:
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


def zip_member_census(path: os.PathLike[str] | str) -> dict:
    z = zipfile.ZipFile(path)
    by_ext: dict[str, int] = {}
    by_magic: dict[str, int] = {}
    nested = 0
    n = 0
    for info in z.infolist():
        if info.is_dir():
            continue
        n += 1
        ext = os.path.splitext(info.filename)[1].casefold() or ""
        by_ext[ext] = by_ext.get(ext, 0) + 1
        with z.open(info) as fh:
            head = fh.read(65536)
        cls = _magic_class(head)
        by_magic[cls] = by_magic.get(cls, 0) + 1
        if cls == "zip":
            nested += 1
    return {
        "members": n,
        "by_ext": dict(sorted(by_ext.items())),
        "by_magic": dict(sorted(by_magic.items())),
        "nested_archives": nested,
    }


def _fallback_member(infolist: list[zipfile.ZipInfo], text_ext: tuple[str, ...], skip_parts: tuple[str, ...]) -> zipfile.ZipInfo:
    ext_set = {e.casefold() for e in text_ext}
    mem = [
        i
        for i in infolist
        if not i.is_dir()
        and os.path.splitext(i.filename)[1].casefold() in ext_set
        and not any(x in i.filename.casefold() for x in skip_parts)
    ]
    if not mem:
        raise ValueError("zip without text table")
    return sorted(mem, key=lambda i: (-i.file_size, i.filename))[0]


def zip_text_member_rows(
    path: os.PathLike[str] | str,
    member_selector: tuple[tuple[str, ...], tuple[str, ...]],
) -> tuple[str, int]:
    """member_selector is (TEXT_EXT, SKIP_NAME_PARTS) matching read_fallback filtering."""
    text_ext, skip_parts = member_selector
    z = zipfile.ZipFile(path)
    m = _fallback_member(z.infolist(), text_ext, skip_parts)
    raw = z.read(m)
    txt = decode_text(raw)
    n = sum(1 for line in txt.splitlines() if line.strip())
    return _member_label(m.filename), n


def zip_fallback_member_independent(
    path: os.PathLike[str] | str,
    member_selector: tuple[tuple[str, ...], tuple[str, ...]],
) -> tuple[str, int]:
    text_ext, skip_parts = member_selector
    z = zipfile.ZipFile(path)
    m = _fallback_member(z.infolist(), text_ext, skip_parts)
    raw = z.read(m)
    pair, gz_err = _zipm_decompress(m.filename, raw)
    if gz_err or pair is None:
        raise ValueError("zip fallback member unreadable")
    eff_name, data = pair
    txt = decode_text(data)
    return _member_label(m.filename), independent_logical_records_text(txt, eff_name)


def _zipm_nontab_ext_key(ext: str) -> str:
    s = re.sub(r"[^a-z0-9_]", "_", ext.casefold())
    return s if s else "noext"


def _zipm_text_ext_set(text_ext: tuple[str, ...]) -> set[str]:
    return {e.casefold() for e in text_ext} | _TEXT_EXT_EXTRA


def _zipm_chain_name(prefix: str, filename: str) -> str:
    return f"{prefix}!{filename}" if prefix else filename


def _unlzw(data: bytes) -> bytes:
    """Unix compress (.Z, LZW) decoder, ncompress semantics (code groups of n_bits bytes; realign on width change/CLEAR)."""
    if len(data) < 3 or data[:2] != b"\x1f\x9d":
        raise ValueError("not compress data")
    maxbits = data[2] & 0x1F
    block = bool(data[2] & 0x80)
    if maxbits < 9 or maxbits > 16:
        raise ValueError("bad compress maxbits")
    total = len(data) * 8
    pos = 24
    group0 = pos
    nbits = 9
    entries: list[bytes] = [bytes([i]) for i in range(256)]
    if block:
        entries.append(b"")
    out = bytearray()
    prev: bytes | None = None
    cap = 1 << maxbits

    def _align(p: int, g0: int, nb: int) -> int:
        span = nb * 8
        return g0 + ((p - g0 + span - 1) // span) * span

    while True:
        if len(entries) > (1 << nbits) - 1 and nbits < maxbits:
            pos = _align(pos, group0, nbits)
            nbits += 1
            group0 = pos
        if pos + nbits > total:
            break
        byte_i = pos >> 3
        code = (int.from_bytes(data[byte_i : byte_i + 3], "little") >> (pos & 7)) & ((1 << nbits) - 1)
        pos += nbits
        if block and code == 256:
            pos = _align(pos, group0, nbits)
            group0 = pos
            nbits = 9
            del entries[257:]
            prev = None
            continue
        if prev is None:
            if code >= 256:
                raise ValueError("bad first compress code")
            entry = entries[code]
            out += entry
            prev = entry
            continue
        if code < len(entries):
            entry = entries[code]
            new_ent = prev + entry[:1]
        elif code == len(entries):
            entry = prev + prev[:1]
            new_ent = entry
        else:
            raise ValueError("bad compress code")
        out += entry
        if len(entries) < cap:
            entries.append(new_ent)
        prev = entry
    return bytes(out)


def _zipm_decompress(name: str, data: bytes) -> tuple[tuple[str, bytes] | None, str | None]:
    """Single-stream decompression by extension. D011-27 B5: a '.gz' member without gzip magic is classified as its
    raw bytes under the inner name (class F); '.z' with compress magic is LZW-decoded (class D); '.bz2'/'.xz' likewise."""
    low = name.casefold()
    try:
        if low.endswith(".gz"):
            if data[:2] != b"\x1f\x8b":
                return (name[:-3], data), None
            return (name[:-3], gzip.decompress(data)), None
        if low.endswith(".z") and data[:2] == b"\x1f\x9d":
            return (name[:-2], _unlzw(data)), None
        if low.endswith(".bz2") and data[:3] == b"BZh":
            return (name[:-4], bz2.decompress(data)), None
        if low.endswith(".xz") and data[:6] == b"\xfd7zXZ\x00":
            return (name[:-3], lzma.decompress(data)), None
    except (MemoryError, TimeoutError):
        raise
    except Exception:
        return None, "bad_gz"
    return (name, data), None


def _zipm_is_text(data: bytes) -> bool:
    """D011-27 B5 class A: text = no known binary magic; legacy 8-bit text is text. D011-27 B6 class G7: and at most 1%
    of the first 64 KiB are C0 control bytes (NUL..BS, SO..US, DEL; TAB/LF/VT/FF/CR are text). A CSV with a few stray
    NULs (TRAIN 606ff1b33ef3: 128 NULs in 118 MB) is text; real binary has far more."""
    if any(data.startswith(m) for m in _ZIPM_BIN_MAGIC):
        return False
    sample = data[:65536]
    if not sample:
        return True
    ctrl = len(sample) - len(sample.translate(None, _ZIPM_CTRL_BYTES))
    return ctrl * 100 <= len(sample)


_ZIPM_CTRL_BYTES = bytes(b for b in range(32) if b not in (9, 10, 11, 12, 13)) + b"\x7f"


def _bsdtar() -> str | None:
    for c in _BSDTAR_CANDIDATES:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return shutil.which("bsdtar")


def _zipm_tmp_root() -> str | None:
    root = os.environ.get("G2_ZIPM_TMP") or os.path.expanduser("~/c27_data/tmp_zipm")
    try:
        os.makedirs(root, mode=0o700, exist_ok=True)
        return root
    except OSError:
        return None


def _zipm_extract_archive(data: bytes, ext: str) -> tuple[str, list[str]]:
    """Extract a multi-member archive into a private temp dir; returns (tmpdir, sorted regular-file relpaths)."""
    exe = _bsdtar()
    if exe is None:
        raise ValueError("bsdtar unavailable")
    tmp = tempfile.mkdtemp(prefix="zipm_", dir=_zipm_tmp_root())
    try:
        arc = os.path.join(tmp, "a" + (ext or ".bin"))
        with open(arc, "wb") as fh:
            fh.write(data)
        dst = os.path.join(tmp, "x")
        os.mkdir(dst, 0o700)
        pr = subprocess.run([exe, "-x", "-f", arc, "-C", dst], stdin=subprocess.DEVNULL, capture_output=True, timeout=7200)
        os.unlink(arc)
        if pr.returncode != 0:
            raise ValueError("archive extract failed")
        rels = []
        for dp, dns, fns in os.walk(dst, followlinks=False):
            for fn in fns:
                fp = os.path.join(dp, fn)
                if os.path.isfile(fp) and not os.path.islink(fp):
                    rels.append(os.path.relpath(fp, dst).replace(os.sep, "/"))
        rels.sort(key=lambda r: (r.casefold(), r))
        return tmp, rels
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def _zipm_classify(
    chain_name: str,
    eff_name: str,
    data: bytes,
    text_ext: tuple[str, ...],
    skip_parts: tuple[str, ...],
) -> str:
    eff_ext = os.path.splitext(eff_name)[1].casefold()
    base = os.path.basename(eff_name)
    if data[:4] in _APPLEDOUBLE_MAGIC or (base.startswith("._") and not _zipm_is_text(data)):
        return "doc"  # D011-27 B5 class E: AppleDouble resource-fork stub (macOS metadata), never a table
    if eff_ext == ".zip" or (len(data) >= 4 and data[:4] == b"PK\x03\x04"):
        return "zip"
    if eff_ext in _ZIPM_DIR_ARCHIVE_EXT or data[:4] == b"Rar!" or data[:6] == b"\x37\x7a\xbc\xaf\x27\x1c":
        return "archive"
    if eff_ext in _ARCHIVE_UNSUPPORTED_EXT:
        return "archive_unsupported"
    if eff_ext == ".arff" or _is_arff_member(eff_name, data):
        return "arff"
    cf = chain_name.casefold()
    if any(part in cf for part in skip_parts):
        return "doc"
    tex = _zipm_text_ext_set(text_ext)
    if eff_ext in tex:
        if not _zipm_is_text(data):
            return "nontab" if eff_ext == "" else "text_binary"
        return "text"
    if eff_ext in (".xlsx", ".xls"):
        return "sheet"
    if eff_ext == ".json":
        return "json"
    return "nontab"


_SSML_NS = "urn:schemas-microsoft-com:office:spreadsheet"


def _is_spreadsheetml(data: bytes) -> bool:
    """D011-27 B6 class H: an Excel 2003 XML workbook (SpreadsheetML) saved under .xls; xlrd cannot open it."""
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    return head.startswith(b"<") and _SSML_NS.encode() in data[:65536]


def _read_spreadsheetml(data: bytes) -> list[tuple[list[str], list[list[str | None]]]]:
    """det5's SpreadsheetML reader (iterparse). Worksheet > Table > Row > Cell > Data; ss:Index (1-based) places a
    row/cell, ss:MergeAcross occupies further empty cells. Same table shape as the .xls path: leading blank rows are
    skipped, the first row is the header, None for empty cells."""
    import xml.etree.ElementTree as ET

    q = "{%s}" % _SSML_NS
    out: list[tuple[list[str], list[list[str | None]]]] = []
    rows: list[list[str | None]] | None = None
    cur: list[str | None] | None = None
    for ev, el in ET.iterparse(io.BytesIO(data), events=("start", "end")):
        tag = el.tag
        if ev == "start":
            if tag == q + "Worksheet":
                rows = []
            elif tag == q + "Row" and rows is not None:
                idx = el.get(q + "Index")
                if idx is not None:
                    while len(rows) < int(idx) - 1:
                        rows.append([])
                cur = []
            continue
        if tag == q + "Cell" and cur is not None:
            idx = el.get(q + "Index")
            if idx is not None:
                while len(cur) < int(idx) - 1:
                    cur.append(None)
            val = None
            for ch in el:
                if ch.tag == q + "Data":
                    val = "".join(ch.itertext())
            cur.append(None if val is None or val == "" else val)
            for _ in range(int(el.get(q + "MergeAcross") or 0)):
                cur.append(None)
            el.clear()
        elif tag == q + "Row" and rows is not None and cur is not None:
            rows.append(cur)
            cur = None
            el.clear()
        elif tag == q + "Worksheet" and rows is not None:
            w = max((len(r) for r in rows), default=0)
            rows = [r + [None] * (w - len(r)) for r in rows]
            start = 0
            while start < len(rows) and not any(c and c.strip() for c in rows[start]):
                start += 1
            body = rows[start:]
            if body:
                out.append(([c or "" for c in body[0]], [list(r) for r in body[1:]]))
            rows = None
            el.clear()
    return out


def read_sheet_tables(data: bytes, ext: str) -> list[tuple[list[str], list[list[str | None]]]]:
    ext = ext.casefold()
    if ext == ".xlsx":
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        out: list[tuple[list[str], list[list[str | None]]]] = []
        for ws in wb.worksheets:
            rows_raw: list[list[str | None]] = []
            for row in ws.iter_rows(values_only=True):
                rows_raw.append([None if c is None else str(c) for c in row])
            while rows_raw and not any(c is not None and str(c).strip() for c in rows_raw[-1]):
                rows_raw.pop()
            start = 0
            while start < len(rows_raw) and not any(
                c is not None and str(c).strip() for c in rows_raw[start]
            ):
                start += 1
            body = rows_raw[start:]
            if not body:
                continue
            headers = [("" if c is None else str(c)) for c in body[0]]
            data_rows = [[("" if c is None else str(c)) if c is not None else None for c in r] for r in body[1:]]
            out.append((headers, data_rows))
        return out
    if ext == ".xls" and _is_spreadsheetml(data):
        return _read_spreadsheetml(data)
    if ext == ".xls":
        import xlrd

        book = xlrd.open_workbook(file_contents=data)
        out = []
        for si in range(book.nsheets):
            sh = book.sheet_by_index(si)
            rows_raw: list[list[str | None]] = []
            for ri in range(sh.nrows):
                rows_raw.append([None if sh.cell_value(ri, ci) == "" else str(sh.cell_value(ri, ci)) for ci in range(sh.ncols)])
            start = 0
            while start < len(rows_raw) and not any(c and str(c).strip() for c in rows_raw[start]):
                start += 1
            body = rows_raw[start:]
            if not body:
                continue
            headers = [c or "" for c in body[0]]
            data_rows = [list(r) for r in body[1:]]
            out.append((headers, data_rows))
        return out
    raise ValueError("unsupported sheet extension")


def _zipm_empty_counters() -> dict[str, int]:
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
        "zipm_text_short": 0,
        "zipm_text_exc": 0,
        "zipm_text_long": 0,
        "zipm_sheet_ok": 0,
        "zipm_sheet_exc": 0,
        "zipm_sheet_unsupported": 0,
        "zipm_json_unsupported": 0,
        "zipm_archive_unsupported": 0,
        "zipm_archive_exc": 0,
        "zipm_nested_bad": 0,
        "zipm_text_binary": 0,
        "zipm_members_doc": 0,
        "zipm_too_deep": 0,
        "zipm_bad_gz": 0,
        "zipm_unchecked_sheet": 0,
        "zipm_unchecked_json": 0,
    }


def read_zipm(
    path: os.PathLike[str] | str,
    text_ext: tuple[str, ...],
    skip_parts: tuple[str, ...],
    sheet_reader=None,
    on_table=None,
) -> dict:
    """Enumerate zip members (zipm reader). Returns outcome, tables, counters, census fields.

    D011-27 B5: when on_table(label, h, r) is given, each accepted member table is handed over as soon as it is read
    and NOT accumulated ("tables" stays empty), so peak memory is one member, not the whole archive. Nested zips and
    bsdtar-readable archives (rar/7z/tar/tgz) are walked recursively (depth <= 3). A text member counts as read only if
    pad rows (+1 when a header was consumed) EXACTLY equal the independent logical-record count; every failure class
    is counted and makes the outcome exc:member; unread = tabular candidates (text/text_binary/sheet/json, and
    members of archives that could not be opened) that were not read."""
    if sheet_reader is None:
        sheet_reader = read_sheet_tables
    counters = _zipm_empty_counters()
    nontab_by_ext: dict[str, int] = {}
    tables: list[tuple[str, list[str], list[list[str | None]]]] = []
    ok_tabular: set[str] = set()
    tabular_members: set[str] = set()
    failures = False
    has_text_sheet_json = False
    text_rowcount_bad = False

    def emit(label, h, r):
        if not r:
            return
        if on_table is not None:
            on_table(label, h, r)
        else:
            tables.append((label, h, r))

    def bump_nontab(ext: str) -> None:
        k = _zipm_nontab_ext_key(ext)
        nontab_by_ext[k] = nontab_by_ext.get(k, 0) + 1

    def walk_members(members, prefix: str, depth: int) -> None:
        """members: iterable of (filename, loader) in sorted order."""
        nonlocal failures, has_text_sheet_json, text_rowcount_bad
        for fname, loader in members:
            chain = _zipm_chain_name(prefix, fname)
            label = _member_label(chain)
            raw = loader()
            pair, gz_err = _zipm_decompress(fname, raw)
            del raw
            if gz_err == "bad_gz":
                counters["zipm_bad_gz"] += 1
                tabular_members.add(label)
                failures = True
                continue
            assert pair is not None
            eff_name, data = pair
            cls = _zipm_classify(chain, eff_name, data, text_ext, skip_parts)
            eff_ext = os.path.splitext(eff_name)[1].casefold()

            if cls in ("zip", "archive"):
                counters["zipm_members_nested_zip" if cls == "zip" else "zipm_members_archive"] += 1
                if depth > 3:
                    counters["zipm_too_deep"] += 1
                    tabular_members.add(label)
                    failures = True
                    continue
                if cls == "zip":
                    try:
                        inner = zipfile.ZipFile(io.BytesIO(data))
                    except zipfile.BadZipFile:
                        counters["zipm_nested_bad"] += 1
                        tabular_members.add(label)
                        failures = True
                        continue
                    with inner:
                        walk_zip(inner, chain, depth + 1)
                    continue
                try:
                    tmp, rels = _zipm_extract_archive(data, eff_ext)
                except (MemoryError, TimeoutError):
                    raise
                except Exception:
                    counters["zipm_archive_exc"] += 1
                    tabular_members.add(label)
                    failures = True
                    continue
                del data
                try:
                    root = os.path.join(tmp, "x")
                    walk_members(
                        [(r, (lambda rr=r: Path(root, rr).read_bytes())) for r in rels], chain, depth + 1
                    )
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                continue

            if cls == "archive_unsupported":
                counters["zipm_archive_unsupported"] += 1
                tabular_members.add(label)
                failures = True
                continue
            if cls == "arff":
                counters["zipm_members_arff"] += 1
                tabular_members.add(label)
                continue
            if cls == "doc":
                counters["zipm_members_doc"] += 1
                continue
            if cls == "nontab":
                counters["zipm_members_nontab"] += 1
                bump_nontab(eff_ext)
                continue
            if cls == "text_binary":
                counters["zipm_text_binary"] += 1
                tabular_members.add(label)
                failures = True
                continue
            if cls == "json":
                counters["zipm_members_json"] += 1
                counters["zipm_json_unsupported"] += 1
                counters["zipm_unchecked_json"] += 1
                tabular_members.add(label)
                has_text_sheet_json = True
                failures = True
                continue
            if cls == "sheet":
                counters["zipm_members_sheet"] += 1
                tabular_members.add(label)
                has_text_sheet_json = True
                try:
                    sheets = sheet_reader(data, eff_ext)
                except ImportError:
                    counters["zipm_sheet_unsupported"] += 1
                    counters["zipm_unchecked_sheet"] += 1
                    failures = True
                    continue
                except (MemoryError, TimeoutError):
                    raise
                except Exception:
                    counters["zipm_sheet_exc"] += 1
                    failures = True
                    continue
                counters["zipm_sheet_ok"] += 1
                ok_tabular.add(label)
                for h, r in sheets:
                    emit(label, h, r)
                continue

            if cls == "text":
                counters["zipm_members_text"] += 1
                tabular_members.add(label)
                has_text_sheet_json = True
                txt = decode_text(data)
                del data
                indep = independent_logical_records_text(txt, eff_name) if txt.strip() else 0
                if indep == 0:
                    # D011-27 B5 class C (+B6: also a member of only delimiters/whitespace): 0 records, nothing to
                    # key; read, not lost.
                    counters["zipm_text_empty"] += 1
                    ok_tabular.add(label)
                    continue
                try:
                    variants, header_consumed, _mode = read_tolerant_text(txt, eff_name)
                except (MemoryError, TimeoutError):
                    raise
                except Exception:
                    counters["zipm_text_exc"] += 1
                    failures = True
                    continue
                pad_rows = 0
                pad_table = None
                for variant, h, r in variants:
                    if variant == "pad":
                        pad_rows = len(r)
                        pad_table = (h, r)
                if pad_table is None or not pad_table[1]:
                    counters["zipm_text_exc"] += 1
                    failures = True
                    continue
                del txt
                got = pad_rows + (1 if header_consumed else 0)
                if got < indep:
                    counters["zipm_text_short"] += 1
                    text_rowcount_bad = True
                    failures = True
                    continue
                if got > indep:
                    counters["zipm_text_long"] += 1
                    text_rowcount_bad = True
                    failures = True
                    continue
                counters["zipm_text_ok"] += 1
                ok_tabular.add(label)
                h, r = pad_table
                emit(label, h, r)
                for variant, h, r in variants:
                    if variant == "pad":
                        continue
                    emit(label, h, r)
                del variants, pad_table
                continue

    def walk_zip(zf: zipfile.ZipFile, prefix: str, depth: int) -> None:
        infos = sorted(
            [i for i in zf.infolist() if not i.is_dir()],
            key=lambda i: (i.filename.casefold(), i.filename),
        )
        walk_members([(i.filename, (lambda ii=i: zf.read(ii))) for i in infos], prefix, depth)

    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return {
            "outcome": "exc:BadZipFile",
            "tables": [],
            "counters": counters,
            "nontab_by_ext": dict(sorted(nontab_by_ext.items())),
            "tabular_unread": 0,
            "tabular_labels": set(),
            "ok_tabular_labels": set(),
            "has_text_sheet_json": False,
            "text_rowcount_bad": False,
            "members_read_ok": 0,
        }
    with z:
        walk_zip(z, "", 0)

    tabular_unread = len(tabular_members - ok_tabular)
    if failures:
        outcome = "exc:member"
    elif not has_text_sheet_json:
        outcome = "skipped"
    else:
        outcome = "ok"

    return {
        "outcome": outcome,
        "tables": tables,
        "counters": counters,
        "nontab_by_ext": dict(sorted(nontab_by_ext.items())),
        "tabular_unread": tabular_unread,
        "tabular_labels": set(tabular_members),
        "ok_tabular_labels": ok_tabular,
        "has_text_sheet_json": has_text_sheet_json,
        "text_rowcount_bad": text_rowcount_bad,
        "members_read_ok": len(ok_tabular),
    }

