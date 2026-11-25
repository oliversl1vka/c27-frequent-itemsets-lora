"""Shared G2/G3 case canonicalisation (PLAN_FINAL_v4 §3.3). Counts/hashes only in callers; no row-level logging."""
from __future__ import annotations

import base64
import hashlib
import json
import random
import re
import struct
import unicodedata
from collections import Counter
from typing import Any

CANON_VERSION = "c27-g2g3-canon-3"
LEAK_MIN_ITEMS = 3
MH_PERMS = 126
BANDS = 42
ROWS_PER_BAND = 3
assert BANDS * ROWS_PER_BAND == MH_PERMS
NEAR_DUP_J = 0.8
MERSENNE = (1 << 61) - 1

CODE_FILES = [
    "src/g2/g2g3_canon.py",
    "src/g2/g2g3_train_hashes.py",
    "src/g2/g2g3_rehash.py",
    "src/g2/g2g3_canon_b.py",
    "src/c26/sig.py",
    "src/sampler/sampler.py",
    "src/c27/__init__.py",  # D011-39 post-review F2: vault import closure (c27.gen loads the package)
    "src/c27/gen.py",
    "src/c27/miners.py",
    "src/h1render/train_render.py",
]


def norm(v: Any) -> str | None:
    if v is None:
        return None
    s = unicodedata.normalize("NFC", str(v))
    s = " ".join(s.split()).casefold()
    return None if s == "" else s


def _h(tag: str, payload: str) -> str:
    return hashlib.sha256((CANON_VERSION + "|" + tag + "|" + payload).encode("utf-8")).hexdigest()


def case_rows(case: dict) -> list[list[str]]:
    surface = case.get("surface")
    if surface == "attribute":
        cols = case.get("columns")
        table = case.get("table")
        if not isinstance(cols, list) or not isinstance(table, list):
            raise ValueError("attribute case missing columns/table")
        out: list[list[str]] = []
        for row in table:
            if not isinstance(row, dict):
                raise ValueError("attribute table row must be dict")
            items = sorted(
                {
                    f"{norm(c)}={norm(row.get(c))}"
                    for c in cols
                    if norm(row.get(c)) is not None
                }
            )
            for c in cols:
                if row.get(c) is not None and norm(c) is None:
                    raise ValueError("None column name after norm")
            out.append(items)
        return out
    if surface == "transaction":
        rows = case.get("rows")
        if not isinstance(rows, list):
            raise ValueError("transaction case missing rows")
        out = []
        for row in rows:
            if not isinstance(row, list):
                raise ValueError("transaction row must be list")
            out.append(sorted({norm(i) for i in row if norm(i) is not None}))
        return out
    raise ValueError("unknown surface")


def value_rows(case: dict) -> list[list[str]]:
    surface = case.get("surface")
    if surface == "attribute":
        cols = case.get("columns")
        table = case.get("table")
        if not isinstance(cols, list) or not isinstance(table, list):
            raise ValueError("attribute case missing columns/table")
        out: list[list[str]] = []
        for row in table:
            if not isinstance(row, dict):
                raise ValueError("attribute table row must be dict")
            vals = sorted(norm(row.get(c)) for c in cols if norm(row.get(c)) is not None)
            out.append(vals)
        return out
    if surface == "transaction":
        return case_rows(case)
    raise ValueError("unknown surface")


def row_key(items: list[str]) -> str:
    return _h("row", "\x1f".join(items))[:32]


def value_row_key(vals: list[str]) -> str:
    return _h("vrow", "\x1f".join(vals))[:32]


def case_hash(case: dict) -> str:
    keys = [row_key(r) for r in case_rows(case)]
    return _h("case", "\n".join(sorted(keys)))


def struct_hash(case: dict) -> str:
    rows = case_rows(case)
    freq = Counter(i for r in rows for i in r)
    sigs = sorted(tuple(sorted(freq[i] for i in r)) for r in rows)
    n_cols = len(case["columns"]) if case.get("surface") == "attribute" else 0
    payload = json.dumps(
        [case["surface"], len(rows), n_cols, [list(s) for s in sigs]],
        separators=(",", ":"),
    )
    return _h("struct", payload)


def tokens(case: dict) -> set[str]:
    toks = {i for r in case_rows(case) for i in r}
    if not toks:
        raise ValueError("empty token set")
    return toks


def value_tokens(case: dict) -> set[str]:
    """Column-free token set for near-dup on renamed / re-ordered columns.

    One token per row: the row's sorted normalised cell values joined by \x1f
    (column labels removed). Row-tuple tokens, not single values, so that two
    unrelated tables sharing a small categorical vocabulary do not look alike
    (a bag of single values would false-positive across families). For
    transaction surfaces the row is the sorted item list.
    """
    toks = {"\x1f".join(r) for r in value_rows(case) if r}
    if not toks:
        raise ValueError("empty value token set")
    return toks


def _tok_int(t: str) -> int:
    return int.from_bytes(
        hashlib.sha256((CANON_VERSION + "|tok|" + t).encode("utf-8")).digest()[:8],
        "big",
    )


def token_int_set(tok_set: set[str]) -> set[int]:
    return {_tok_int(t) for t in tok_set}


def pack_set(ints: set[int]) -> str:
    ordered = sorted(ints)
    if not ordered:
        raise ValueError("empty token int set")
    return base64.standard_b64encode(struct.pack(f"<{len(ordered)}Q", *ordered)).decode("ascii")


def unpack_set(s: str) -> set[int]:
    raw = base64.standard_b64decode(s.encode("ascii"))
    if len(raw) % 8 != 0:
        raise ValueError("packed set length")
    n = len(raw) // 8
    return set(struct.unpack(f"<{n}Q", raw))


def exact_jaccard(a_set: set[int], b_set: set[int]) -> float:
    if not a_set and not b_set:
        return 1.0
    if not a_set or not b_set:
        return 0.0
    inter = len(a_set & b_set)
    union = len(a_set | b_set)
    return inter / union


def _mh_coeffs() -> tuple[list[int], list[int]]:
    a = [int(_h("mh-a", str(i))[:16], 16) % (MERSENNE - 1) + 1 for i in range(MH_PERMS)]
    b = [int(_h("mh-b", str(i))[:16], 16) % MERSENNE for i in range(MH_PERMS)]
    return a, b


_MH_A, _MH_B = _mh_coeffs()


def _mh_base(tok: str) -> int:
    return int(hashlib.sha256(("c27mh|" + tok).encode()).hexdigest()[:16], 16) % MERSENNE


def minhash(tok_set: set[str]) -> list[int]:
    bases = [_mh_base(t) for t in tok_set]
    out: list[int] = []
    for i in range(MH_PERMS):
        ai, bi = _MH_A[i], _MH_B[i]
        out.append(min((ai * x + bi) % MERSENNE for x in bases))
    return out


def pack_mh(mh: list[int]) -> str:
    if len(mh) != MH_PERMS:
        raise ValueError("minhash length")
    return base64.standard_b64encode(struct.pack(f"<{MH_PERMS}Q", *mh)).decode("ascii")


def unpack_mh(s: str) -> list[int]:
    raw = base64.standard_b64decode(s.encode("ascii"))
    if len(raw) != MH_PERMS * 8:
        raise ValueError("packed minhash length")
    return list(struct.unpack(f"<{MH_PERMS}Q", raw))


def lsh_keys(mh: list[int], tag: str = "mh") -> list[str]:
    if len(mh) != MH_PERMS:
        raise ValueError("minhash length")
    keys = []
    for b in range(BANDS):
        i = 3 * b
        keys.append(f"{tag}:{b}:{mh[i]}:{mh[i + 1]}:{mh[i + 2]}")
    return keys


def jaccard_est(a: list[int], b: list[int]) -> float:
    if len(a) != MH_PERMS or len(b) != MH_PERMS:
        raise ValueError("minhash length")
    return sum(x == y for x, y in zip(a, b)) / MH_PERMS


class NearDupIndex:
    """LSH buckets on mh/mv; candidates always verified with exact_jaccard on tk/tv."""

    def __init__(self) -> None:
        self._mh_buckets: dict[str, list[int]] = {}
        self._mv_buckets: dict[str, list[int]] = {}
        self._tk: list[set[int]] = []
        self._tv: list[set[int]] = []

    def add(self, rec: dict) -> None:
        idx = len(self._tk)
        self._tk.append(unpack_set(rec["tk"]))
        self._tv.append(unpack_set(rec["tv"]))
        for k in lsh_keys(unpack_mh(rec["mh"]), "mh"):
            self._mh_buckets.setdefault(k, []).append(idx)
        for k in lsh_keys(unpack_mh(rec["mv"]), "mv"):
            self._mv_buckets.setdefault(k, []).append(idx)

    def query(self, rec: dict) -> bool:
        tk = unpack_set(rec["tk"])
        tv = unpack_set(rec["tv"])
        seen: set[int] = set()
        for k in lsh_keys(unpack_mh(rec["mh"]), "mh"):
            for idx in self._mh_buckets.get(k, []):
                if idx in seen:
                    continue
                seen.add(idx)
                if exact_jaccard(tk, self._tk[idx]) >= NEAR_DUP_J:
                    return True
        seen = set()  # separate: an mh-candidate checked on tk must still be checked on tv
        for k in lsh_keys(unpack_mh(rec["mv"]), "mv"):
            for idx in self._mv_buckets.get(k, []):
                if idx in seen:
                    continue
                seen.add(idx)
                if exact_jaccard(tv, self._tv[idx]) >= NEAR_DUP_J:
                    return True
        return False


def measure_lsh_recall(n_pairs: int = 2000, seed: int = 0xC270003) -> dict:
    """Deterministic synthetic recall check for mh LSH at J in [0.80, 0.86]."""
    rng = random.Random(seed)
    detected = 0
    j_min = 1.0
    j_max = 0.0
    for _ in range(n_pairs):
        universe = list(range(500))
        rng.shuffle(universe)
        n_a = rng.randint(40, 80)
        a = set(universe[:n_a])
        target_j = 0.80 + rng.random() * 0.06
        inter = max(1, int(round(2 * n_a * target_j / (1 + target_j))))
        inter = min(inter, n_a - 1, len(universe) - n_a)
        while True:
            shared = set(rng.sample(list(a), inter))
            b_only = set(rng.sample([u for u in universe if u not in a], n_a - inter))
            b = shared | b_only
            j = exact_jaccard(a, b)
            if j >= NEAR_DUP_J:
                break
            inter += 1
            if inter >= n_a:
                inter = n_a - 1
                break
        j_min = min(j_min, j)
        j_max = max(j_max, j)
        str_a = {f"t{x}" for x in a}
        str_b = {f"t{x}" for x in b}
        rec_a = {
            "mh": pack_mh(minhash(str_a)),
            "mv": pack_mh(minhash(str_a)),
            "tk": pack_set(token_int_set(str_a)),
            "tv": pack_set(token_int_set(str_a)),
        }
        rec_b = {
            "mh": pack_mh(minhash(str_b)),
            "mv": pack_mh(minhash(str_b)),
            "tk": pack_set(token_int_set(str_b)),
            "tv": pack_set(token_int_set(str_b)),
        }
        index = NearDupIndex()
        index.add(rec_a)
        if index.query(rec_b):
            detected += 1
    return {
        "n_pairs": n_pairs,
        "detected": detected,
        "recall": detected / n_pairs if n_pairs else 0.0,
        "j_min": j_min,
        "j_max": j_max,
    }


def _norm26(v: Any) -> str:
    return re.sub(r"\s+", " ", str(v).strip().strip("'\"").lower())


def c26_canon(case: dict) -> str:
    surface = case.get("surface")
    if surface == "attribute":
        cols = case["columns"]
        table = case["table"]
        rows = [["" if row.get(c) is None else str(row.get(c)) for c in cols] for row in table]
    elif surface == "transaction":
        rows = [list(map(str, r)) for r in case["rows"]]
    else:
        raise ValueError("unknown surface")
    canon = hashlib.sha256(
        "\n".join(sorted("\x1f".join(_norm26(c) for c in r) for r in rows)).encode()
    ).hexdigest()
    return canon


def dsld_h16(record_id: str) -> str:
    return hashlib.sha256(f"dsld:{int(record_id.split(':', 1)[1])}".encode()).hexdigest()[:16]


def fdc_h16(record_id: str) -> str:
    return hashlib.sha256(f"fdc:{int(record_id.split(':', 1)[1])}".encode()).hexdigest()[:16]


def family_key(fid: str) -> str:
    return _h("fam", str(fid))[:32]


def _valid_rs(rs: str) -> bool:
    return isinstance(rs, str) and len(rs) == 64 and all(c in "0123456789abcdef" for c in rs)


def case_record(case: dict) -> dict:
    rs = case.get("sha256")
    if not _valid_rs(rs):
        raise ValueError("sha256 must be 64 lowercase hex")
    cr = case_rows(case)
    vr = value_rows(case)
    rk = sorted({row_key(r) for r in cr if len(r) >= LEAK_MIN_ITEMS})
    vk = sorted({value_row_key(r) for r in vr if len(r) >= LEAK_MIN_ITEMS})
    nv = sum(1 for r in cr if len(r) < LEAK_MIN_ITEMS)
    tok = tokens(case)
    vt = value_tokens(case)
    return {
        "fk": family_key(case["family_id"]),
        "src": case["source_type"],
        "sf": case["surface"],
        "ch": case_hash(case),
        "sh": struct_hash(case),
        "rs": rs,
        "mh": pack_mh(minhash(tok)),
        "tk": pack_set(token_int_set(tok)),
        "mv": pack_mh(minhash(vt)),
        "tv": pack_set(token_int_set(vt)),
        "c26": c26_canon(case),
        "rk": rk,
        "vk": vk,
        "vch": _h("vcase", "\n".join(sorted(value_row_key(r) for r in vr))),
        "nv": nv,
    }


def tx_universe_key(items: list) -> str | None:
    row = sorted({norm(i) for i in items if norm(i) is not None})
    if len(row) < LEAK_MIN_ITEMS:
        return None
    return row_key(row)


def canon_full_tx_key(items: list) -> str | None:
    """Alias of ``tx_universe_key``: capped and full raw rows use the same canon key."""
    return tx_universe_key(items)


def case_row_utx_keys(case: dict) -> set[str]:
    out: set[str] = set()
    if case.get("surface") == "transaction":
        for row in case.get("rows") or []:
            uk = tx_universe_key(row)
            if uk:
                out.add(uk)
    return out


# --- C26 value-hash containment (D011-39 #10) ---------------------------------------------------------------
# Uses the C26 isolated blocklist builder's own signature functions (src/c26/sig.py: norm, informative, h) so the
# hashes are comparable with blocklist_c26_*.json tables[].value_hashes|header_hashes. Only hashes ever leave C26.
# Rules are the D007-MC family-level rules (src/c26/match_blocklist.py) applied per case:
#   (b) C26 table with >= 8 hashes and |case ∩ table| / |table| >= 0.5
#   (c) case with >= 8 hashes, |case ∩ table| >= 8 and |case ∩ table| / |case| >= 0.5
C26_MIN = 8
C26_FRAC = 0.5


def _c26_sig_mod():
    import importlib.util as _ilu
    import os as _os
    p = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "c26", "sig.py")
    spec = _ilu.spec_from_file_location("c26_sig_for_canon", p)
    m = _ilu.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


_C26SIG = None


def c26_value_sig(case: dict) -> set[str]:
    global _C26SIG
    if _C26SIG is None:
        _C26SIG = _c26_sig_mod()
    m = _C26SIG
    if case.get("surface") == "attribute":
        header = [str(c) for c in case["columns"]]
        cells = ["" if r.get(c) is None else str(r.get(c)) for r in case["table"] for c in case["columns"]]
    elif case.get("surface") == "transaction":
        header = []
        cells = [str(i) for r in case["rows"] for i in r]
    else:
        raise ValueError("unknown surface")
    vals = {m.norm(c) for c in cells}
    hdr = {m.norm(c) for c in header}
    return {m.h(v) for v in vals | hdr if m.informative(v)}


class C26ValueIndex:
    def __init__(self, tables: list[list[str]]) -> None:
        self.sizes = [len(set(t)) for t in tables]
        self.inv: dict[str, list[int]] = {}
        for i, t in enumerate(tables):
            for x in set(t):
                self.inv.setdefault(x, []).append(i)

    def hit(self, sig: set[str]) -> bool:
        hits = Counter(i for x in sig for i in self.inv.get(x, ()))
        for i, k in hits.items():
            n26 = self.sizes[i]
            if n26 >= C26_MIN and k / n26 >= C26_FRAC:
                return True
            if len(sig) >= C26_MIN and k >= C26_MIN and k / len(sig) >= C26_FRAC:
                return True
        return False
