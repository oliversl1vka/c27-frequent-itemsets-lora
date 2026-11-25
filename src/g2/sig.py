"""C26 blocklist signatures (shared by the isolated builder and the C27-side matcher).
Outputs ONLY truncated sha256 hashes of normalised cell values / header tokens and aggregate counts. No row-level data."""
import csv, io, re, hashlib, json
STOP = {"yes", "no", "true", "false", "none", "nan", "null", "n/a", "na", "unknown", "other", "male", "female", "low", "high", "medium", "mid", "?", "-", "y", "n"}
def norm(v):
    v = re.sub(r"\s+", " ", str(v).strip().strip("'\"").lower())
    return v
def informative(v):
    if len(v) < 3 or v in STOP: return False
    if re.fullmatch(r"[-+]?\d{1,2}(\.0+)?", v): return False
    return True
def h(v): return hashlib.sha256(v.encode("utf-8", "replace")).hexdigest()[:16]
def sig(header, rows):
    vals = {norm(c) for r in rows for c in r}; vals = {v for v in vals if informative(v)}
    hdr = {norm(c) for c in header if informative(norm(c))}
    canon = hashlib.sha256("\n".join(sorted("\x1f".join(norm(c) for c in r) for r in rows)).encode()).hexdigest()
    return dict(n_rows=len(rows), n_cols=len(header), value_hashes=sorted({h(v) for v in vals}), header_hashes=sorted({h(v) for v in hdr}), canon_sha=canon)
DELIMS = [",", "|", "\t", ";"]
def tables_from_text(t):
    """Find delimited table blocks (>=4 lines: header + >=3 rows, >=2 fields, constant field count)."""
    out = []; lines = t.splitlines()
    for d in DELIMS:
        i = 0
        while i < len(lines):
            def nf(l):
                l = l.strip()
                if d == "|": l = l.strip("|")
                return len(next(csv.reader([l], delimiter=d))) if d in l else 0
            k = nf(lines[i]) if lines[i].strip() else 0
            if k >= 2:
                j = i + 1
                while j < len(lines) and (nf(lines[j]) == k or re.fullmatch(r"\s*\|?[\s:\-|]+\|?\s*", lines[j] or "x")):
                    j += 1
                if j - i >= 4:
                    blk = [l.strip().strip("|") if d == "|" else l.strip() for l in lines[i:j] if not re.fullmatch(r"\s*\|?[\s:\-|]+\|?\s*", l)]
                    rows = [next(csv.reader([l], delimiter=d)) for l in blk]
                    out.append((rows[0], rows[1:])); i = j; continue
            i += 1
    return out
def walk_strings(o):
    if isinstance(o, str):
        if "\n" in o: yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from walk_strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o: yield from walk_strings(v)
