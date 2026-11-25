"""Hub producer: TRAIN candidate-case hash superset (no rendered text). Aggregates only on stdout."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import io
import json
import os
import sys
from collections import Counter
from multiprocessing import Pool

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "src"))
sys.path.insert(0, os.path.join(_REPO, "src", "g2"))
sys.path.insert(0, os.path.join(_REPO, "src", "sampler"))

import g2g3_canon as canon  # noqa: E402
import g2g3_canon_b as canon_b  # noqa: E402  independent implementation (D011-39 #11)
import sampler as S  # noqa: E402

if canon.NEAR_DUP_J != 0.8:
    raise RuntimeError("canon.NEAR_DUP_J must be 0.8")

_TRAIN_RENDER_PATH = os.path.join(_REPO, "src", "h1render", "train_render.py")
_spec = importlib.util.spec_from_file_location("train_render", _TRAIN_RENDER_PATH)
train_render = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(train_render)

KEY = train_render.KEY
pick_surface = train_render.pick_surface
_load_g2_exclusion = train_render._load_g2_exclusion
product_record_ids = train_render.product_record_ids

BUNDLE_FORMAT = 2


def _det5_fns():
    import g2_det5 as det5

    return det5.gkey, det5.gtins, det5.union_txkeys


def _default_raw_products(need_ids: set[str]) -> dict[str, dict]:
    import ijson
    import zipfile

    from c27.parse import parse_dsld_label, parse_fdc_ingredients

    need = set(need_ids)
    out: dict[str, dict] = {}
    if not need:
        return out
    data_home = os.path.expanduser("~/c27_data")
    dsld_zip = os.path.join(data_home, "raw", "DSLD-full-database-JSON.zip")
    z = zipfile.ZipFile(dsld_zip)
    names = set(z.namelist())
    for r in (x for x in need if x.startswith("dsld:")):
        n = f"DSLD-full-database-JSON/{r.split(':', 1)[1]}.json"
        if n not in names:
            continue
        d = json.loads(z.read(n))
        cap, full, _ = parse_dsld_label(d)
        out[r] = {"cap": cap, "full": full, "gtin_raw": d.get("upcSku")}
    fdc_zip = os.path.join(data_home, "raw", "FoodData_Central_branded_food_json_2026-04-30.zip")
    z2 = zipfile.ZipFile(fdc_zip)
    with z2.open(z2.namelist()[0]) as fh:
        for it in ijson.items(fh, "BrandedFoods.item"):
            r = "fdc:" + str(it.get("fdcId"))
            if r in need:
                cap, full, _ = parse_fdc_ingredients(it.get("ingredients"))
                out[r] = {"cap": cap, "full": full, "gtin_raw": it.get("gtinUpc")}
    return out


raw_products = _default_raw_products


def _file_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _refuse(reason: str) -> None:
    print(f"REFUSE: {reason}", flush=True)
    sys.exit(2)


def _units_rebuilt_path() -> str:
    return os.path.expanduser(
        os.environ.get("C27_UNITS_REBUILT", "~/c27_data/final/bundle/UNITS_REBUILT_DET.json")
    )


def _default_g2_check(g2_rundir: str):
    prep_path = os.path.join(os.path.dirname(__file__), "..", "h1render", "h1render_prep.py")
    spec = importlib.util.spec_from_file_location("h1render_prep", prep_path)
    prep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prep)
    _det, _ver, filt, fsha = prep.g2_guard(g2_rundir, provisional_dryrun=True)
    marker_path = os.path.join(g2_rundir, "G2V5_DET_VERIFY_OK_PROVISIONAL")
    lines = open(marker_path).read().splitlines()
    if len(lines) < 2:
        _refuse("G2 provisional marker malformed")
    marker_record = json.loads(lines[1])
    return filt, fsha, marker_record


g2_check = _default_g2_check


def _code_sha256_map() -> dict[str, str]:
    out = {}
    for rel in canon.CODE_FILES:
        path = os.path.join(_REPO, rel)
        out[rel] = _file_sha256(path)
    return out


def _json_line(obj: dict) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _dropped_sidecar_path(out_path: str) -> str:
    if out_path.endswith(".jsonl.gz"):
        return out_path[: -len(".jsonl.gz")] + ".dropped.json"
    return out_path + ".dropped.json"


def _dropped_rs_sha256(dropped_rs: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(dropped_rs)).encode("utf-8")).hexdigest()


def _product_key_sets(
    rids: list[str],
    raw: dict[str, dict],
    *,
    gkey_fn,
    gtins_fn,
    union_txkeys_fn,
    capped_tx_lists: list[list] | None = None,
) -> dict[str, set[str]]:
    d: set[str] = set()
    f: set[str] = set()
    g: set[str] = set()
    dtx: set[str] = set()
    utx: set[str] = set()
    for rid in rids:
        if str(rid).startswith("dsld:"):
            d.add(canon.dsld_h16(rid))
        elif str(rid).startswith("fdc:"):
            f.add(canon.fdc_h16(rid))
        entry = raw.get(rid)
        if entry:
            cap, full = entry.get("cap") or [], entry.get("full") or []
            gtin_raw = entry.get("gtin_raw")
            if gtin_raw is not None:
                for gi in gtins_fn(gtin_raw):
                    g.add(gkey_fn(gi).hex()[:32])
            for k in union_txkeys_fn(cap, full):
                dtx.add(k.hex()[:32])
            for items in (cap, full):
                uk = canon.canon_full_tx_key(items)
                if uk:
                    utx.add(uk)
    if capped_tx_lists:
        for tx in capped_tx_lists:
            uk = canon.tx_universe_key(tx)
            if uk:
                utx.add(uk)
    return {"d": d, "f": f, "g": g, "dtx": dtx, "utx": utx}


def _train_id_lines(sets: dict[str, set[str]]) -> list[dict]:
    lines: list[dict] = []
    for kind in ("d", "f", "g", "dtx", "utx"):
        vals = sorted(sets.get(kind) or set())
        for i in range(0, len(vals), 10000):
            lines.append({"t": "train_ids", "k": kind, "h": vals[i : i + 10000]})
    return lines


class HoldUniverse:
    """Key-independent HOLD draw surface (attribute item sets, tx keys, token families)."""

    __slots__ = (
        "item_to_rows",
        "row_items",
        "tx_row_keys",
        "tok_to_fams",
        "value_to_rows",
        "row_meta",
        "tx_vtok_to_fams",
        "_rk_cache",
        "_tok_hit_cache",
        "_vtok_hit_cache",
    )

    def __init__(self) -> None:
        self.item_to_rows: dict[str, set[int]] = {}
        self.row_items: dict[int, frozenset[str]] = {}
        self.tx_row_keys: set[str] = set()
        self.tok_to_fams: dict[str, set[int]] = {}
        self.value_to_rows: dict[str, set[int]] = {}
        self.row_meta: dict[int, tuple[int, Counter]] = {}
        self.tx_vtok_to_fams: dict[str, set[int]] = {}
        self._rk_cache: dict[tuple[str, ...], bool] = {}
        self._tok_hit_cache: dict[frozenset[str], bool] = {}
        self._vtok_hit_cache: dict[frozenset[str], bool] = {}


def _near_dup_quota_hit(hits: int, n: int) -> bool:
    if n <= 0:
        return False
    return 5 * hits >= 4 * n


def _attr_row_item_set(pairs: list[tuple]) -> frozenset[str]:
    items = {
        f"{canon.norm(c)}={canon.norm(v)}"
        for c, v in pairs
        if canon.norm(v) is not None
    }
    return frozenset(items)


def _attr_row_value_counter(cols: list, row_vals: list) -> Counter:
    """Open-table V(H): per raw-name group, value multiplicity = max index rank with that norm(value)."""
    groups: dict = {}
    for i, c in enumerate(cols):
        groups.setdefault(c, []).append(i)
    vc = Counter()
    for indices in groups.values():
        sub: dict[str, int] = {}
        for rank, idx in enumerate(indices, start=1):
            nv = canon.norm(row_vals[idx])
            if nv is None:
                continue
            sub[nv] = max(sub.get(nv, 0), rank)
        vc.update(sub)
    return vc


def _unit_attr_surfaces(unit: dict) -> tuple[list[frozenset[str]], list[Counter]]:
    items_out: list[frozenset[str]] = []
    v_out: list[Counter] = []
    st = unit.get("source_type")
    if st == "open":
        for tab in unit.get("tables") or []:
            cols = tab.get("cols") or []
            for row_vals in tab.get("rows") or []:
                pairs = list(zip(cols, row_vals))
                items = _attr_row_item_set(pairs)
                if items:
                    items_out.append(items)
                    v_out.append(_attr_row_value_counter(cols, row_vals))
    elif st in ("dsld", "fdc"):
        for p in unit.get("products") or []:
            attr = p.get("attr") or {}
            pairs = list(attr.items())
            cols = [k for k, _ in pairs]
            row_vals = [v for _, v in pairs]
            items = _attr_row_item_set(pairs)
            if items:
                items_out.append(items)
                v_out.append(_attr_row_value_counter(cols, row_vals))
    return items_out, v_out


def iter_units_jsonl(path: str):
    """Yield units from jsonl with family_id coerced to str (same as producer run() load)."""
    with open(path) as uf:
        for line in uf:
            u = json.loads(line)
            u["family_id"] = str(u["family_id"])
            yield u


def row_in_universe(r_list: list[str], u: HoldUniverse) -> bool:
    """True if attribute row item-set is a subset of some HOLD universe row (no LEAK_MIN_ITEMS gate)."""
    r_set = set(r_list)
    cache_key = tuple(sorted(r_list))
    hit = u._rk_cache.get(cache_key)
    if hit is not None:
        return hit
    items = sorted(r_set, key=lambda it: len(u.item_to_rows.get(it, ())))
    candidates: set[int] | None = None
    for item in items:
        posting = u.item_to_rows.get(item)
        if not posting:
            u._rk_cache[cache_key] = False
            return False
        candidates = posting if candidates is None else candidates & posting
        if not candidates:
            u._rk_cache[cache_key] = False
            return False
    for rid in candidates or ():
        if r_set <= u.row_items[rid]:
            u._rk_cache[cache_key] = True
            return True
    u._rk_cache[cache_key] = False
    return False


def case_row_in_universe(r_list: list[str], u: HoldUniverse, *, surface: str, unit: dict) -> bool:
    if surface == "transaction":
        if canon.row_key(r_list) in u.tx_row_keys:
            return True
        r_sorted = sorted(r_list)
        for p in unit.get("products") or []:
            tx = p.get("tx") or []
            t_items = sorted({canon.norm(i) for i in tx if canon.norm(i) is not None})
            if t_items == r_sorted:
                return True
        return False
    return row_in_universe(r_list, u)


def _value_token_drawable_fams(t: str, u: HoldUniverse) -> set[int]:
    drawable: set[int] = set(u.tx_vtok_to_fams.get(t, ()))
    ct = Counter(t.split("\x1f"))
    if not ct:
        return drawable
    vals = list(ct.keys())
    vals.sort(key=lambda v: len(u.value_to_rows.get(v, ())))
    candidates: set[int] | None = None
    for v in vals:
        posting = u.value_to_rows.get(v)
        if not posting:
            return drawable
        candidates = posting if candidates is None else candidates & posting
        if not candidates:
            return drawable
    for rid in candidates or ():
        fi, vc = u.row_meta[rid]
        if all(ct[k] <= vc[k] for k in ct):
            drawable.add(fi)
    return drawable


def value_token_drawable(t: str, u: HoldUniverse) -> bool:
    return bool(_value_token_drawable_fams(t, u))


def universe_case_violation(case: dict, u: HoldUniverse, unit: dict) -> str | None:
    """Return violation kind (row/tok/vtok/canon_error) or None if contained in single-family U."""
    surface = case.get("surface")
    try:
        cr = canon.case_rows(case)
        tok = canon.tokens(case)
        vt = canon.value_tokens(case)
    except (ValueError, TypeError, KeyError):
        return "canon_error"
    fam_tok = {t for t, fis in u.tok_to_fams.items() if 0 in fis}
    if tok - fam_tok:
        return "tok"
    for r in cr:
        if not case_row_in_universe(r, u, surface=surface or "", unit=unit):
            return "row"
    for t in vt:
        if not value_token_drawable(t, u):
            return "vtok"
    return None


def build_hold_universe(hold_units: dict[str, dict]) -> HoldUniverse:
    u = HoldUniverse()
    row_id = 0
    fam_idx = 0
    for _fid, unit in hold_units.items():
        tok: set[str] = set()
        item_sets, v_counters = _unit_attr_surfaces(unit)
        for item_set, vc in zip(item_sets, v_counters):
            u.row_items[row_id] = item_set
            u.row_meta[row_id] = (fam_idx, vc)
            for it in item_set:
                u.item_to_rows.setdefault(it, set()).add(row_id)
                tok.add(it)
            for val in vc:
                u.value_to_rows.setdefault(val, set()).add(row_id)
            row_id += 1
        if unit.get("source_type") in ("dsld", "fdc"):
            for p in unit.get("products") or []:
                tx = p.get("tx") or []
                t_items = sorted({canon.norm(i) for i in tx if canon.norm(i) is not None})
                for ti in t_items:
                    tok.add(ti)
                uk = canon.tx_universe_key(tx)
                if uk:
                    u.tx_row_keys.add(uk)
                if t_items:
                    vt = "\x1f".join(t_items)
                    u.tx_vtok_to_fams.setdefault(vt, set()).add(fam_idx)
        for t in tok:
            u.tok_to_fams.setdefault(t, set()).add(fam_idx)
        fam_idx += 1
    return u


def _row_subset_in_universe(r_list: list[str], u: HoldUniverse) -> bool:
    if len(set(r_list)) < canon.LEAK_MIN_ITEMS:
        return False
    return row_in_universe(r_list, u)


def _tok_universe_hit(tok: set[str], u: HoldUniverse) -> bool:
    fs = frozenset(tok)
    hit = u._tok_hit_cache.get(fs)
    if hit is not None:
        return hit
    n_tok = len(tok)
    if not n_tok:
        u._tok_hit_cache[fs] = False
        return False
    fam_hits: Counter[int] = Counter()
    for t in tok:
        for fi in u.tok_to_fams.get(t, ()):
            fam_hits[fi] += 1
    ok = any(_near_dup_quota_hit(c, n_tok) for c in fam_hits.values())
    u._tok_hit_cache[fs] = ok
    return ok


def _vtok_universe_hit(vt: set[str], u: HoldUniverse) -> bool:
    fs = frozenset(vt)
    hit = u._vtok_hit_cache.get(fs)
    if hit is not None:
        return hit
    n_vt = len(vt)
    if not n_vt:
        u._vtok_hit_cache[fs] = False
        return False
    fam_draw: Counter[int] = Counter()
    for t in vt:
        for fi in _value_token_drawable_fams(t, u):
            fam_draw[fi] += 1
    ok = any(_near_dup_quota_hit(c, n_vt) for c in fam_draw.values())
    u._vtok_hit_cache[fs] = ok
    return ok


def universe_drop_reason(case_snapshot: dict, u: HoldUniverse) -> str | None:
    try:
        cr = canon.case_rows(case_snapshot)
    except (ValueError, TypeError, KeyError):
        return "universe_error"
    for r in cr:
        if len(r) >= canon.LEAK_MIN_ITEMS:
            rk = canon.row_key(r)
            if rk in u.tx_row_keys:
                return "rk_universe"
            if _row_subset_in_universe(r, u):
                return "rk_universe"
    try:
        tok = canon.tokens(case_snapshot)
    except (ValueError, TypeError, KeyError):
        return "universe_error"
    if tok and _tok_universe_hit(tok, u):
        return "tok_universe"
    try:
        vt = canon.value_tokens(case_snapshot)
    except (ValueError, TypeError, KeyError):
        return "universe_error"
    if vt and _vtok_universe_hit(vt, u):
        return "vtok_universe"
    return None


def apply_hold_filter(
    train_items: list[dict],
    hold_items: list[dict],
    hold_fam_utx: set[str],
    train_id_utx: set[str],
    hold_universe: HoldUniverse | None = None,
) -> tuple[list[dict], list[str], dict[str, int], dict[str, int]]:
    """Return kept train items ({rec, utx, ...}), dropped rs, train_dropped_vs_hold, hold_check."""
    train_dropped: Counter = Counter()
    dropped_rs: list[str] = []
    hold_recs = [x["rec"] for x in hold_items]

    if {ti["rec"]["fk"] for ti in train_items} & {hi["rec"]["fk"] for hi in hold_items}:
        raise RuntimeError("shared fk between HOLD and TRAIN")

    hold_ch = {r["ch"] for r in hold_recs}
    hold_vch = {r["vch"] for r in hold_recs}
    hold_rs = {r["rs"] for r in hold_recs}
    hold_sh = {r["sh"] for r in hold_recs if r.get("sh")}
    hold_rk: set[str] = set()
    hold_case_utx: set[str] = set()
    for hi in hold_items:
        hold_rk.update(hi["rec"]["rk"])
        hold_case_utx |= hi.get("utx") or set()

    hold_utx_universe = hold_fam_utx | hold_case_utx

    ndi = canon.NearDupIndex()
    for r in hold_recs:
        ndi.add(r)

    kept_items: list[dict] = []
    for item in train_items:
        rec = item["rec"]
        reason = None
        if rec["ch"] in hold_ch:
            reason = "ch"
        elif rec["vch"] in hold_vch:
            reason = "vch"
        elif rec["rs"] in hold_rs:
            reason = "rs"
        elif set(rec["rk"]) & hold_rk:
            reason = "rk"
        elif ndi.query(rec):
            reason = "near_dup"
        elif rec.get("sh") and rec["sh"] in hold_sh:
            reason = "sh"  # §3.3 relabelled-copy rule (D011-39, Sonnet d039 N7); may over-drop TRAIN, never under-drops
        elif (item.get("utx") or set()) & hold_utx_universe:
            reason = "row_vs_hold_universe"
        elif hold_universe is not None:
            snap = item.get("case")
            if snap is None:
                reason = "universe_error"
            else:
                reason = universe_drop_reason(snap, hold_universe)
        if reason:
            train_dropped[reason] += 1
            dropped_rs.append(rec["rs"])
        else:
            kept_items.append(item)

    hold_check = {
        "d": 0,
        "f": 0,
        "g": 0,
        "dtx": 0,
        "utx": 0,
        "utx_case": 0,
    }
    return kept_items, dropped_rs, dict(train_dropped), hold_check


def product_hold_stop_counts(
    hold_sets: dict[str, set[str]],
    train_sets: dict[str, set[str]],
    hold_case_utx: set[str],
    *,
    purge_set: set[str] | None = None,
) -> dict[str, int]:
    out = {k: len(hold_sets.get(k, set()) & train_sets.get(k, set())) for k in ("d", "f", "g", "dtx", "utx")}
    out["utx_case"] = len(hold_case_utx & train_sets.get("utx", set()))
    if purge_set is not None:
        out["purge_train_d"] = len(train_sets.get("d", set()) & purge_set)
        out["purge_hold_d"] = len(hold_sets.get("d", set()) & purge_set)
    return out


def write_bundle(
    path: str,
    header: dict,
    hold_fam_lines: list[dict],
    train_id_lines: list[dict],
    case_records: list[dict],
    counts: dict,
    *,
    dropped_rs: list[str] | None = None,
) -> tuple[int, str]:
    """Write gzip JSONL bundle v2; return (n_lines_before_footer, plain_sha256)."""
    hold_fam_lines = sorted(hold_fam_lines, key=lambda x: x["fk"])
    case_records = sorted(case_records, key=lambda x: (x["fk"], x["rs"]))
    train_id_lines = sorted(train_id_lines, key=lambda x: (x["k"], x["h"][0] if x["h"] else ""))

    chunks: list[bytes] = [_json_line({**header, "t": "header", "bundle_format": BUNDLE_FORMAT})]
    for hf in hold_fam_lines:
        chunks.append(_json_line({**hf, "t": "hold_fam"}))
    for line in train_id_lines:
        chunks.append(_json_line(line))
    for rec in case_records:
        chunks.append(_json_line({"t": "case", **rec}))

    n_before_footer = len(chunks)
    train_id_counts = Counter()
    for line in train_id_lines:
        train_id_counts[line["k"]] += len(line["h"])
    footer = {
        "t": "footer",
        "n_lines": n_before_footer,
        "n_case": len(case_records),
        "n_hold_fam": len(hold_fam_lines),
        "train_ids": dict(sorted(train_id_counts.items())),
        "hold_check": counts.get("hold_check", {}),
        "train_dropped_vs_hold": counts.get("train_dropped_vs_hold", {}),
        "dropped_rs_sha256": _dropped_rs_sha256(dropped_rs or []),
        "counts": counts,
    }
    chunks.append(_json_line(footer))

    tmp = path + ".tmp"
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=9) as gz:
        for c in chunks:
            gz.write(c)
    data = buf.getvalue()
    with open(tmp, "wb") as outf:
        outf.write(data)
    plain_sha = hashlib.sha256(data).hexdigest()
    os.replace(tmp, path)
    os.chmod(path, 0o600)
    return n_before_footer, plain_sha


def _process_unit(args: tuple) -> dict:
    unit, key, j_max = args
    fid = unit["family_id"]
    st = unit["source_type"]
    seen_sha: set[str] = set()
    cases: list[dict] = []
    utx_keys: set[str] = set()
    rejections: Counter = Counter()
    ab_disagree = 0

    if st != "open":
        for p in unit.get("products") or []:
            tx = p.get("tx")
            if tx:
                uk = canon.tx_universe_key(tx)
                if uk:
                    utx_keys.add(uk)

    for j in range(j_max):
        surface = pick_surface(key, fid, j, st)
        case, reason = S.draw(unit, key, j, surface)
        if case is None:
            rejections[reason] += 1
            continue
        csha = case["sha256"]
        if csha in seen_sha:
            rejections["duplicate_sha"] += 1
            continue
        seen_sha.add(csha)
        case["family_id"] = unit.get("parent_family_id", fid)
        rec = canon.case_record(case)
        if canon_b.disagreements(rec, canon_b.case_record_b(case)):
            ab_disagree += 1
        snap = {k: case[k] for k in case if k not in ("rendered", "gold")}
        cases.append({"rec": rec, "utx": canon.case_row_utx_keys(case), "case": snap})

    return {
        "canon_ab_disagree": ab_disagree,
        "cases": cases,
        "utx": utx_keys,
        "rejections": dict(rejections),
    }


def _kept_rids_for_unit(
    fid: str,
    unit: dict,
    rid_map: dict[str, list[str]],
    drop_p: set[str],
    purge_set: set[str] | None = None,
) -> list[str]:
    if unit.get("source_type") == "open":
        return []
    if unit.get("record_ids") is not None:
        rids = unit["record_ids"]
    else:
        rids = rid_map.get(fid, [])
    out = []
    for r in rids:
        if r in drop_p:
            continue
        if purge_set and train_render.is_purged_dsld(r, purge_set):
            continue
        out.append(r)
    return out


def _capped_tx_for_unit(
    unit: dict,
    rid_map: dict[str, list[str]],
    drop_p: set[str],
    purge_set: set[str] | None = None,
) -> list[list]:
    if unit.get("source_type") == "open":
        return []
    if unit.get("record_ids") is not None:
        rids = unit["record_ids"]
    else:
        rids = rid_map.get(unit["family_id"], [])
    out: list[list] = []
    for p, rid in zip(unit.get("products") or [], rids):
        if rid in drop_p:
            continue
        if purge_set and train_render.is_purged_dsld(rid, purge_set):
            continue
        tx = p.get("tx")
        if tx:
            out.append(list(tx))
    return out


def _write_stop(out_path: str, counts: dict) -> None:
    stop_path = os.path.join(os.path.dirname(out_path) or ".", "STOP.json")
    tmp = stop_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"counts": counts}, f, sort_keys=True)
        f.write("\n")
    os.replace(tmp, stop_path)
    os.chmod(stop_path, 0o600)


def _hold_fam_line(fk: str, sets: dict[str, set[str]]) -> dict:
    return {
        "fk": fk,
        "d": sorted(sets.get("d") or set()),
        "f": sorted(sets.get("f") or set()),
        "g": sorted(sets.get("g") or set()),
        "dtx": sorted(sets.get("dtx") or set()),
        "utx": sorted(sets.get("utx") or set()),
    }


def reproduce_train_for_families(
    units_by_fid: dict[str, dict],
    family_ids: set[str],
    *,
    key: bytes,
    j_max: int,
    workers: int,
) -> list[dict]:
    ordered = sorted(
        (units_by_fid[fid] for fid in family_ids if fid in units_by_fid),
        key=lambda u: train_render._family_order_key(u, key),
    )
    unit_args = [(u, key, j_max) for u in ordered]
    if workers <= 1:
        results = [_process_unit(a) for a in unit_args]
    else:
        with Pool(workers) as pool:
            results = pool.map(_process_unit, unit_args, chunksize=4)
    out: list[dict] = []
    for res in results:
        out.extend(res["cases"])
    return out


def run(
    units_path: str,
    split_families_path: str,
    train_pilot_path: str,
    g2_rundir: str,
    out_path: str,
    c27_sha: str,
    *,
    j_max: int = 40,
    workers: int = 1,
    key: bytes = KEY,
    c26_tables: list[list[str]] | None = None,
    units_train_path: str | None = None,
    units_train_check_path: str | None = None,
    dsld_purge_path: str | None = None,
    c26_canon_shas: set[str] | None = None,
) -> dict:
    if not out_path.endswith(".jsonl.gz"):
        _refuse("OUT must end with .jsonl.gz")
    if os.path.exists(out_path):
        _refuse("OUT already exists")

    if not isinstance(c27_sha, str) or len(c27_sha) != 40 or not all(c in "0123456789abcdef" for c in c27_sha):
        _refuse("c27-sha must be 40 lowercase hex")

    filt, filter_sha256, marker_record = g2_check(g2_rundir)
    units_sha = _file_sha256(units_path)
    marker_units = (marker_record.get("input_sha256") or {}).get("units.jsonl")
    if not marker_units or units_sha != marker_units:
        _refuse("units.jsonl sha256 mismatch vs G2 marker")
    try:
        with open(_units_rebuilt_path()) as f:
            rebuilt = json.load(f)
    except (OSError, json.JSONDecodeError):
        _refuse("UNITS_REBUILT_DET unreadable")
    if rebuilt.get("units_sha256") != units_sha:
        _refuse("units.jsonl sha256 mismatch vs UNITS_REBUILT_DET")

    fams = json.load(open(split_families_path))["families"]
    tpa = json.load(open(train_pilot_path))
    train_ids = {str(f["family_id"]) for f in fams if f.get("forced") == "TRAIN"} | set(map(str, tpa["TRAIN"]))
    exc = _load_g2_exclusion()
    exclusion_sha = os.environ.get("C27_G2_EXCLUDE_SHA256", "").strip() or None
    excluded_families_n = 0
    if exc:
        train_ids -= set(exc["families"])
        excluded_families_n = exc["families_n"]
    pilot_ids = set(map(str, tpa.get("PILOT") or []))
    for f in fams:
        fid = str(f["family_id"])
        if fid in train_ids and f.get("forced") not in (None, "TRAIN"):
            _refuse("TRAIN family forced to non-TRAIN split")

    drop_f = set(map(str, filt.get("drop_open_families") or []))
    drop_p = set(map(str, filt.get("drop_products") or []))

    purge_set: set[str] | None = None
    dsld_purge_sha256: str | None = None
    if dsld_purge_path:
        purge_set, dsld_purge_sha256 = train_render.load_dsld_purge(dsld_purge_path)

    units_train_det = None
    units_train_sha = None
    units_train_check_sha = None
    addendum_drop: set[str] = set()
    giant_id = None
    if units_train_path:
        if not units_train_check_path:
            _refuse("units_train check path required with units_train")
        units_train_det, _chk, units_train_sha, addendum_drop = train_render._validate_units_train_chain(
            units_train_path, units_train_check_path, g2_rundir, marker_record
        )
        units_train_check_sha = _file_sha256(units_train_check_path)
        giant_id = units_train_det.get("giant_family_id")

    counts: dict = {
        "rejections": {},
        "families_hashed": 0,
        "excluded_families_n": excluded_families_n,
        "families_pilot_excluded": 0,
        "families_dropped_open": 0,
        "products_dropped": 0,
        "products_purged_dsld_regular": 0,
        "products_purged_dsld_units_train": 0,
        "c26_canon_train_dropped": 0,
        "stop_product_id_mismatch": 0,
        "n_case": 0,
        "train_dropped_vs_hold": {},
        "hold_check": {},
        "families_dropped_open_addendum": 0,
    }

    def bump(d: dict, k: str, n: int = 1) -> None:
        d[k] = d.get(k, 0) + n

    units_by_fid: dict[str, dict] = {}
    hold_units: dict[str, dict] = {}
    product_fids: set[str] = set()
    hold_product_fids: set[str] = set()

    with open(units_path) as uf:
        for line in uf:
            u = json.loads(line)
            u["family_id"] = str(u["family_id"])
            fid = u["family_id"]
            st = u["source_type"]
            if fid in pilot_ids:
                bump(counts, "families_pilot_excluded")
                continue
            if fid in train_ids:
                if st == "open" and fid in drop_f:
                    bump(counts, "families_dropped_open")
                    continue
                units_by_fid[fid] = u
                if st != "open":
                    product_fids.add(fid)
            else:
                hold_units[fid] = u
                if st in ("dsld", "fdc"):
                    hold_product_fids.add(fid)

    rid_map = product_record_ids(product_fids) if product_fids else {}
    hold_rid_map = product_record_ids(hold_product_fids) if hold_product_fids else {}

    mismatch = False
    for fid, u in list(units_by_fid.items()):
        if u["source_type"] == "open":
            continue
        rids = rid_map.get(fid, [])
        if len(rids) != len(u.get("products") or []):
            bump(counts, "stop_product_id_mismatch")
            mismatch = True
            del units_by_fid[fid]
            continue
        kept = []
        for p, rid in zip(u["products"], rids):
            if rid in drop_p:
                bump(counts, "products_dropped")
                continue
            if purge_set and train_render.is_purged_dsld(rid, purge_set):
                bump(counts, "products_purged_dsld_regular")
                continue
            kept.append(p)
        u["products"] = kept

    if mismatch:
        _write_stop(out_path, counts)
        sys.exit(3)

    units_train_list: list[dict] = []
    if units_train_path:
        with open(units_train_path) as tf:
            for line in tf:
                u = json.loads(line)
                u["family_id"] = str(u["family_id"])
                uid_h = hashlib.sha256(u["family_id"].encode()).hexdigest()[:16]
                if uid_h in addendum_drop:
                    bump(counts, "families_dropped_open_addendum")
                    continue
                parent = str(u.get("parent_family_id", u["family_id"]))
                if parent not in train_ids:
                    _refuse("units_train parent not TRAIN")
                if u.get("source_type") != "open":
                    rids = list(u.get("record_ids") or [])
                    prods = u.get("products") or []
                    if len(rids) != len(prods):
                        bump(counts, "stop_product_id_mismatch")
                        _write_stop(out_path, counts)
                        sys.exit(3)
                    kept_p, kept_r = [], []
                    for p, rid in zip(prods, rids):
                        if rid in drop_p:
                            bump(counts, "products_dropped")
                            continue
                        if purge_set and train_render.is_purged_dsld(rid, purge_set):
                            bump(counts, "products_purged_dsld_units_train")
                            continue
                        kept_p.append(p)
                        kept_r.append(rid)
                    u["products"] = kept_p
                    u["record_ids"] = kept_r
                units_train_list.append(u)

    gkey_fn, gtins_fn, union_txkeys_fn = _det5_fns()
    all_rids: set[str] = set()
    for fid, u in units_by_fid.items():
        all_rids.update(_kept_rids_for_unit(fid, u, rid_map, drop_p, purge_set))
    for u in units_train_list:  # D011-41: brand/forced TRAIN units feed the same raw-key TRAIN sets (vault checks d-g)
        all_rids.update(_kept_rids_for_unit(u["family_id"], u, rid_map, drop_p, purge_set))
    for fid, u in hold_units.items():
        if u.get("source_type") in ("dsld", "fdc"):
            all_rids.update(hold_rid_map.get(fid, []))
    raw = raw_products(all_rids)
    counts["raw_products_missing"] = len(all_rids - set(raw))
    if counts["raw_products_missing"]:
        # D011-39 (Sonnet d039 N3): a missing raw label would silently drop its full-row/GTIN/dtx keys -> fail closed.
        counts["stop_reason"] = "raw_products_missing"
        _write_stop(out_path, counts)
        sys.exit(3)

    train_sets: dict[str, set[str]] = {"d": set(), "f": set(), "g": set(), "dtx": set(), "utx": set()}
    for fid, u in list(units_by_fid.items()) + [(x["family_id"], x) for x in units_train_list]:
        rids = _kept_rids_for_unit(fid, u, rid_map, drop_p, purge_set)
        capped = _capped_tx_for_unit(u, rid_map, drop_p, purge_set)
        part = _product_key_sets(
            rids,
            raw,
            gkey_fn=gkey_fn,
            gtins_fn=gtins_fn,
            union_txkeys_fn=union_txkeys_fn,
            capped_tx_lists=capped,
        )
        for k in train_sets:
            train_sets[k] |= part[k]

    hold_fam_lines: list[dict] = []
    hold_sets: dict[str, set[str]] = {"d": set(), "f": set(), "g": set(), "dtx": set(), "utx": set()}
    for fid, u in sorted(hold_units.items(), key=lambda x: x[0]):
        fk = canon.family_key(fid)
        if u.get("source_type") in ("dsld", "fdc"):
            rids = hold_rid_map.get(fid, [])
            capped = [p.get("tx") for p in (u.get("products") or []) if p.get("tx")]
            part = _product_key_sets(
                rids,
                raw,
                gkey_fn=gkey_fn,
                gtins_fn=gtins_fn,
                union_txkeys_fn=union_txkeys_fn,
                capped_tx_lists=capped,
            )
        else:
            part = {"d": set(), "f": set(), "g": set(), "dtx": set(), "utx": set()}
        hold_fam_lines.append(_hold_fam_line(fk, part))
        for k in hold_sets:
            hold_sets[k] |= part[k]

    # Same in-memory unit dicts from the units_path read above (sampler.draw sees identical tables).
    hold_universe = build_hold_universe(hold_units)

    ordered_units = sorted(
        list(units_by_fid.values()) + units_train_list,
        key=lambda u: train_render._family_order_key(u, key),
    )
    ordered_hold = sorted(hold_units.values(), key=lambda u: train_render._family_order_key(u, key))
    all_train_items: list[dict] = []
    all_utx: set[str] = set()

    unit_args = [(u, key, j_max) for u in ordered_units]
    hold_args = [(u, key, j_max) for u in ordered_hold]

    if workers <= 1:
        results = [_process_unit(a) for a in unit_args]
        hold_results = [_process_unit(a) for a in hold_args]
    else:
        with Pool(workers) as pool:
            results = pool.map(_process_unit, unit_args, chunksize=4)
            hold_results = pool.map(_process_unit, hold_args, chunksize=4)

    hold_items: list[dict] = []
    hold_case_utx: set[str] = set()
    for res in hold_results:
        hold_items.extend(res["cases"])
        for item in res["cases"]:
            hold_case_utx |= item.get("utx") or set()

    for res in results:
        all_train_items.extend(res["cases"])
        all_utx |= res["utx"]
        for rk, rv in (res.get("rejections") or {}).items():
            bump(counts["rejections"], rk, rv)
        if res["cases"]:
            bump(counts, "families_hashed")

    ab = sum(r.get("canon_ab_disagree", 0) for r in list(results) + list(hold_results))
    counts["canon_ab_disagree"] = ab
    if ab:  # union rule: the two implementations must agree on every key of every TRAIN and HOLD case
        _write_stop(out_path, counts)
        sys.exit(3)

    # D011-39 #10: C26 value-hash containment (hashes from the isolated C26 blocklist job only).
    # TRAIN candidates that hit are dropped; HOLD superset hits are a pre-flight risk count for the vault TEST check.
    if c26_tables is not None:
        c26ix = canon.C26ValueIndex(c26_tables)
        kept_c26 = []
        n_drop_c26 = 0
        for it in all_train_items:
            if c26ix.hit(canon.c26_value_sig(it["case"])):
                n_drop_c26 += 1
            else:
                kept_c26.append(it)
        all_train_items = kept_c26
        counts["c26_value_train_dropped"] = n_drop_c26
        counts["c26_value_hold_hits"] = sum(1 for it in hold_items if c26ix.hit(canon.c26_value_sig(it["case"])))
        counts["c26_tables_n"] = len(c26_tables)
    else:
        counts["c26_value_check"] = "not_run"

    pre_dropped_rs: list[str] = []
    if c26_canon_shas:
        kept_cc: list[dict] = []
        n_cc = 0
        for it in all_train_items:
            if it["rec"]["c26"] in c26_canon_shas:
                n_cc += 1
                pre_dropped_rs.append(it["rec"]["rs"])
            else:
                kept_cc.append(it)
        all_train_items = kept_cc
        counts["c26_canon_train_dropped"] = n_cc

    hold_fam_utx = hold_sets.get("utx", set()) | hold_case_utx
    try:
        kept_items, dropped_rs, train_dropped, _hc = apply_hold_filter(
            all_train_items,
            hold_items,
            hold_fam_utx,
            train_sets.get("utx", set()),
            hold_universe,
        )
    except RuntimeError:
        counts["stop_shared_fk"] = 1
        _write_stop(out_path, counts)
        sys.exit(3)

    if pre_dropped_rs:
        train_dropped["c26_canon"] = train_dropped.get("c26_canon", 0) + len(pre_dropped_rs)
        dropped_rs = pre_dropped_rs + dropped_rs

    stop_counts = product_hold_stop_counts(
        hold_sets, train_sets, hold_case_utx, purge_set=purge_set
    )
    if any(stop_counts.values()):
        counts["hold_check"] = stop_counts
        _write_stop(out_path, counts)
        sys.exit(3)

    counts["train_dropped_vs_hold"] = dict(train_dropped)
    counts["hold_check"] = {k: 0 for k in stop_counts}

    all_cases = [x["rec"] for x in kept_items]
    counts["n_case"] = len(all_cases)

    skip_counts, skip_stop = train_render._account_train_family_skips(
        fams=fams,
        train_ids=train_ids,
        pilot_ids=pilot_ids,
        units_by_fid=units_by_fid,
        units_train_units=units_train_list,
        drop_open=drop_f,
        rid_map=rid_map,
        units_train_det=units_train_det,
        giant_id=giant_id,
        stop_on_undeclared=bool(units_train_path),
    )
    for k, v in skip_counts.items():
        counts[k] = counts.get(k, 0) + v
    if skip_stop:
        _write_stop(out_path, counts)
        sys.exit(3)

    dropped_path = _dropped_sidecar_path(out_path)
    tmp_d = dropped_path + ".tmp"
    with open(tmp_d, "w") as df:
        json.dump({"kind": "C27_TRAIN_DROPPED_RS", "rs": sorted(dropped_rs)}, df, sort_keys=True)
        df.write("\n")
    os.replace(tmp_d, dropped_path)
    os.chmod(dropped_path, 0o600)

    train_id_lines = _train_id_lines(train_sets)
    marker_path = os.path.join(g2_rundir, "G2V5_DET_VERIFY_OK_PROVISIONAL")
    header = {
        "kind": "C27_TRAIN_HASHES",
        "canon_version": canon.CANON_VERSION,
        "c27_sha": c27_sha,
        "code_sha256": _code_sha256_map(),
        "units_sha256": units_sha,
        "filter_sha256": filter_sha256,
        "marker_sha256": _file_sha256(marker_path),
        "exclusion_sha256": exclusion_sha,
        "key": key.decode(),
        "j_max": j_max,
        "near_dup_j": canon.NEAR_DUP_J,
        "mh_perms": canon.MH_PERMS,
        "bands": canon.BANDS,
        "rows_per_band": canon.ROWS_PER_BAND,
    }
    if units_train_sha:
        header["units_train_sha256"] = units_train_sha
        header["units_train_det_sha256"] = _file_sha256(
            os.path.join(os.path.dirname(units_train_path), "UNITS_TRAIN_DET.json")
        )
        header["units_train_check_sha256"] = units_train_check_sha
    if dsld_purge_sha256:
        header["dsld_purge_sha256"] = dsld_purge_sha256

    _n_lines, plain_sha = write_bundle(
        out_path,
        header,
        hold_fam_lines,
        train_id_lines,
        all_cases,
        counts,
        dropped_rs=dropped_rs,
    )

    manifest_path = out_path + ".manifest.json"
    manifest = {
        "kind": "C27_TRAIN_HASHES_MANIFEST",
        "plain_sha256": plain_sha,
        "c27_sha": c27_sha,
        "code_sha256": header["code_sha256"],
        "counts": counts,
    }
    tmp_m = manifest_path + ".tmp"
    with open(tmp_m, "w") as f:
        json.dump(manifest, f, sort_keys=True)
        f.write("\n")
    os.replace(tmp_m, manifest_path)
    os.chmod(manifest_path, 0o600)

    return counts


def load_c26_canon_shas(c26bl_dir: str) -> set[str]:
    canon_shas: set[str] = set()
    for name in sorted(os.listdir(c26bl_dir)):
        if name.startswith("blocklist_c26_") and name.endswith(".json"):
            d = json.load(open(os.path.join(c26bl_dir, name)))
            for tab in d.get("tables") or []:
                cs = tab.get("canon_sha")
                if isinstance(cs, str) and len(cs) == 64:
                    canon_shas.add(cs)
    return canon_shas


def load_c26_tables(c26bl_dir: str) -> list[list[str]]:
    """value_hashes|header_hashes per C26 table (dedup by canon_sha) from the isolated blocklist job output."""
    seen: set[str] = set()
    out: list[list[str]] = []
    for name in sorted(os.listdir(c26bl_dir)):
        if name.startswith("blocklist_c26_") and name.endswith(".json"):
            d = json.load(open(os.path.join(c26bl_dir, name)))
            for tab in d.get("tables") or []:
                cs = tab.get("canon_sha")
                if not isinstance(cs, str) or cs in seen:
                    continue
                seen.add(cs)
                out.append(sorted(set(tab.get("value_hashes") or []) | set(tab.get("header_hashes") or [])))
    if not out:
        _refuse("no C26 blocklist tables")
    return out


def write_escrow(c26bl_dir: str, union_parquet: str, formulas: str, escrow_out: str) -> None:
    import pyarrow.parquet as pq

    os.makedirs(escrow_out, mode=0o700, exist_ok=True)
    canon_shas = load_c26_canon_shas(c26bl_dir)
    c26_path = os.path.join(escrow_out, "c26_canon.json")
    with open(c26_path, "w") as f:
        json.dump(
            {"kind": "C27_C26_CANON", "canon_sha": sorted(canon_shas), "tables": load_c26_tables(c26bl_dir)},
            f,
            sort_keys=True,
        )
        f.write("\n")
    os.chmod(c26_path, 0o600)

    touched: set[str] = set()
    for name in sorted(os.listdir(c26bl_dir)):
        if name.startswith("dsld_ids_c26_") and name.endswith(".json"):
            d = json.load(open(os.path.join(c26bl_dir, name)))
            for v in d.get("id_hashes_by_pattern", {}).values():
                touched |= set(v)

    df = pq.read_table(union_parquet).to_pandas()
    ds = df[df.source == "dsld"].copy()
    ds["h"] = [train_render.dsld_rid_h16(r) for r in ds.record_id.astype(str)]
    hit = ds[ds.h.isin(touched)]
    fo = pq.read_table(formulas).to_pandas()
    tf = set(fo[fo.record_id.isin(set(hit.record_id)) & (fo.n_items >= 3)].formula_id)
    same = fo[fo.formula_id.isin(tf)].record_id.unique()
    formula_clause = {
        train_render.dsld_rid_h16(r)
        for r in same.astype(str)
        if str(r).startswith("dsld:")
    }
    all_h = sorted(touched | formula_clause)
    purge_path = os.path.join(escrow_out, "dsld_purge_h16.json")
    with open(purge_path, "w") as f:
        json.dump({"kind": "C27_DSLD_PURGE_H16", "dsld_id_h16": all_h}, f, sort_keys=True)
        f.write("\n")
    os.chmod(purge_path, 0o600)
    print(
        json.dumps(
            {
                "c26_canon_n": len(canon_shas),
                "touched_n": len(touched),
                "formula_clause_n": len(formula_clause),
                "purge_n": len(all_h),
            },
            sort_keys=True,
        ),
        flush=True,
    )


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="TRAIN hash bundle producer")
    p.add_argument("units")
    p.add_argument("split_families")
    p.add_argument("train_pilot_assigned")
    p.add_argument("g2_rundir")
    p.add_argument("out")
    p.add_argument("--c27-sha", required=True)
    p.add_argument("--j", type=int, default=40, dest="j_max")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--c26bl-dir")
    p.add_argument("--union-parquet")
    p.add_argument("--formulas")
    p.add_argument("--escrow-out")
    p.add_argument("--dsld-purge", dest="dsld_purge", default=None)
    p.add_argument("--units-train", dest="units_train", default=None)
    p.add_argument("--units-train-check", dest="units_train_check", default=None)
    args = p.parse_args(argv)

    dsld_purge_path = args.dsld_purge
    if args.escrow_out and not dsld_purge_path:
        dsld_purge_path = os.path.join(args.escrow_out, "dsld_purge_h16.json")

    if args.c26bl_dir or args.union_parquet or args.formulas or args.escrow_out:
        if not all([args.c26bl_dir, args.union_parquet, args.formulas, args.escrow_out]):
            _refuse("escrow flags must all be set together")
        write_escrow(args.c26bl_dir, args.union_parquet, args.formulas, args.escrow_out)

    if args.out:
        if not args.c26bl_dir:
            _refuse("--c26bl-dir is required for the bundle run (C26 value check, D011-39)")
        if not dsld_purge_path:
            _refuse("--dsld-purge is required for the bundle run")
        counts = run(
            args.units,
            args.split_families,
            args.train_pilot_assigned,
            args.g2_rundir,
            args.out,
            args.c27_sha,
            j_max=args.j_max,
            workers=args.workers,
            c26_tables=load_c26_tables(args.c26bl_dir),
            units_train_path=args.units_train,
            units_train_check_path=args.units_train_check,
            dsld_purge_path=dsld_purge_path,
            c26_canon_shas=load_c26_canon_shas(args.c26bl_dir),
        )
        print(json.dumps(counts, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
