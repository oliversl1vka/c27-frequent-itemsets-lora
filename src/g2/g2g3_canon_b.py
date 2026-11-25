"""Independent second implementation ("canon B") of the G2/G3 leakage keys (D011-39, Sonnet d038b #11).

Written by a different builder (Grok Bot executor) from the canon-3 specification, NOT by editing or importing
g2g3_canon.py. It must agree byte-for-byte with canon A on: ch, vch, rk, vk, rs, tk, tv. Disagreement anywhere is
treated as an outage by its callers (rehash / vault), so a bug in either implementation cannot silently hide a leak.
Stdlib only. Hashes only; never returns cell text.

Spec (canon-3):
  V = "c27-g2g3-canon-3";  H(tag, p) = sha256_hex(V + "|" + tag + "|" + p)
  n(x) = None if x is None; else NFC(str(x)), whitespace runs collapsed to one space and stripped, casefolded; "" -> None
  attribute row items  = sorted set of n(col) + "=" + n(val) over columns with n(val) not None
  attribute value row  = sorted list (with repeats) of n(val) over columns with n(val) not None
  transaction row      = sorted set of n(item) over items with n(item) not None (items row == value row)
  rk = sorted set of H("row", "\x1f".join(items))[:32] over item rows with >= 3 items
  vk = sorted set of H("vrow", "\x1f".join(vals))[:32] over value rows with >= 3 values
  ch = H("case", "\n".join(sorted(H("row", ...)[:32] for every item row)))
  vch = H("vcase", "\n".join(sorted(H("vrow", ...)[:32] for every value row)))
  tk = pack(set of token ints over the union of all items of all item rows)
  tv = pack(set of token ints over {"\x1f".join(value row) for non-empty value rows})
  token int(t) = first 8 bytes of sha256(V + "|tok|" + t), big-endian; pack = base64(little-endian uint64 array, ascending)
  rs = the case's sha256 (64 lowercase hex), passed through
"""
import base64
import hashlib
import unicodedata

VERSION = "c27-g2g3-canon-3"
_MIN = 3


def _n(x):
    if x is None:
        return None
    t = unicodedata.normalize("NFC", str(x))
    t = " ".join(t.split()).casefold()
    return t or None


def _hx(tag, payload):
    m = hashlib.sha256()
    m.update(f"{VERSION}|{tag}|{payload}".encode("utf-8"))
    return m.hexdigest()


def _tok(t):
    d = hashlib.sha256(f"{VERSION}|tok|{t}".encode("utf-8")).digest()
    return int.from_bytes(d[0:8], byteorder="big", signed=False)


def _pack(ints):
    if not ints:
        raise ValueError("canon_b: empty token set")
    buf = bytearray()
    for v in sorted(ints):
        buf += v.to_bytes(8, "little")
    return base64.b64encode(bytes(buf)).decode("ascii")


def _rows(case):
    """Return (item_rows, value_rows) as lists of lists of strings."""
    sf = case.get("surface")
    if sf == "attribute":
        cols, table = case.get("columns"), case.get("table")
        if not isinstance(cols, list) or not isinstance(table, list):
            raise ValueError("canon_b: attribute case malformed")
        items_rows, val_rows = [], []
        for r in table:
            if not isinstance(r, dict):
                raise ValueError("canon_b: attribute row malformed")
            pairs = set()
            vals = []
            for c in cols:
                v = _n(r.get(c))
                if v is None:
                    continue
                cn = _n(c)
                if cn is None:
                    raise ValueError("canon_b: empty column name")
                pairs.add(cn + "=" + v)
                vals.append(v)
            items_rows.append(sorted(pairs))
            val_rows.append(sorted(vals))
        return items_rows, val_rows
    if sf == "transaction":
        rows = case.get("rows")
        if not isinstance(rows, list):
            raise ValueError("canon_b: transaction case malformed")
        out = []
        for r in rows:
            if not isinstance(r, list):
                raise ValueError("canon_b: transaction row malformed")
            out.append(sorted({y for y in (_n(i) for i in r) if y is not None}))
        return out, out
    raise ValueError("canon_b: unknown surface")


def case_record_b(case):
    rs = case.get("sha256")
    if not (isinstance(rs, str) and len(rs) == 64 and all(ch in "0123456789abcdef" for ch in rs)):
        raise ValueError("canon_b: bad sha256")
    irows, vrows = _rows(case)
    row_h = [_hx("row", "\x1f".join(r))[:32] for r in irows]
    vrow_h = [_hx("vrow", "\x1f".join(r))[:32] for r in vrows]
    rk = sorted({h for h, r in zip(row_h, irows) if len(r) >= _MIN})
    vk = sorted({h for h, r in zip(vrow_h, vrows) if len(r) >= _MIN})
    item_union = set()
    for r in irows:
        item_union.update(r)
    vtoks = {"\x1f".join(r) for r in vrows if r}
    return {
        "rs": rs,
        "ch": _hx("case", "\n".join(sorted(row_h))),
        "vch": _hx("vcase", "\n".join(sorted(vrow_h))),
        "rk": rk,
        "vk": vk,
        "tk": _pack({_tok(t) for t in item_union}),
        "tv": _pack({_tok(t) for t in vtoks}),
    }


FIELDS = ("rs", "ch", "vch", "rk", "vk", "tk", "tv")


def disagreements(rec_a, rec_b):
    """Names of fields where canon A and canon B differ (empty list = agree)."""
    return [f for f in FIELDS if rec_a.get(f) != rec_b.get(f)]
