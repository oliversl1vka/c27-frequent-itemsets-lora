"""C27 TRAIN render: G2-filtered TRAIN families -> chat JSONL bound to H1-render gate (PLAN §2, §8)."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import importlib.util
import json
import os
import sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "src"))
sys.path.insert(0, os.path.join(_REPO, "src", "sampler"))

import sampler as S  # noqa: E402
from c27.gen import (  # noqa: E402
    KMAX,
    MINSUP,
    PROMPT_TMPL,
    gold_json,
    parse_render,
    render,
    scratch,
)
from c27.miners import mine_agreed  # noqa: E402

KEY = b"c27-train-render-v1"
RUNGS = [8192, 16384, 32768, 65536, 131072, 221184]
SCRATCH_CAP = 24576
SAMPLER_PATH = os.path.join(_REPO, "src", "sampler", "sampler.py")


def _default_plan_g2_check(g2_rundir=None):
    gate_py = os.path.join(os.path.dirname(__file__), "plan_g2_gate.py")
    spec = importlib.util.spec_from_file_location("plan_g2_gate_tr", gate_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.require_plan_g2(g2_rundir=g2_rundir)  # Sonnet d038b #9: same run dir train_render consumes


plan_g2_check = _default_plan_g2_check


def _file_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _refuse(reason: str) -> None:
    print(f"REFUSE: {reason}", flush=True)
    sys.exit(2)


def load_dsld_purge(path: str) -> tuple[set[str], str]:
    try:
        raw = open(path, "rb").read()
    except OSError:
        _refuse("cannot read purge escrow")
    file_sha = hashlib.sha256(raw).hexdigest()
    try:
        d = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        _refuse("cannot read purge escrow")
    if d.get("kind") != "C27_DSLD_PURGE_H16":
        _refuse("bad purge escrow kind")
    hs = d.get("dsld_id_h16")
    if not isinstance(hs, list) or not hs:
        _refuse("empty purge escrow")
    for h in hs:
        if not isinstance(h, str) or len(h) != 16 or not all(c in "0123456789abcdef" for c in h):
            _refuse("malformed purge h16")
    return set(hs), file_sha


def dsld_rid_h16(rid: str) -> str:
    return hashlib.sha256(f"dsld:{int(rid.split(':', 1)[1])}".encode()).hexdigest()[:16]


def is_purged_dsld(rid: str, purge: set[str]) -> bool:
    return str(rid).startswith("dsld:") and dsld_rid_h16(rid) in purge


def _load_g2_exclusion():
    path = os.environ.get("C27_G2_EXCLUDE", "").strip()
    sha_env = os.environ.get("C27_G2_EXCLUDE_SHA256", "").strip()
    if not path and not sha_env:
        return None
    if bool(path) != bool(sha_env):
        _refuse("C27_G2_EXCLUDE and C27_G2_EXCLUDE_SHA256 must both be set or both unset")
    if not os.path.isfile(path):
        _refuse("C27_G2_EXCLUDE file missing")
    raw = open(path, "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != sha_env:
        _refuse("C27_G2_EXCLUDE sha256 mismatch")
    try:
        obj = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        _refuse("C27_G2_EXCLUDE JSON malformed")
    fams = obj.get("families")
    if not isinstance(fams, list) or not fams or not all(isinstance(x, str) for x in fams):
        _refuse("C27_G2_EXCLUDE families must be a non-empty list of strings")
    return {"families": [str(x) for x in fams], "families_n": len(fams)}


def _import_h1render_gate():
    env_base = os.environ.get("C27_H1RENDER_DIR")
    candidates = []
    if env_base:
        candidates.append(os.path.abspath(env_base))
    candidates.append(os.path.expanduser("~/c27_ops/h1render"))
    candidates.append(os.path.dirname(os.path.abspath(__file__)))
    for base in candidates:
        mod_path = os.path.join(base, "h1render_gate.py")
        if os.path.isfile(mod_path):
            spec = importlib.util.spec_from_file_location("h1render_gate", mod_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("h1render_gate not found")


def _units_rebuilt_path() -> str:
    return os.path.expanduser(
        os.environ.get("C27_UNITS_REBUILT", "~/c27_data/final/bundle/UNITS_REBUILT_DET.json")
    )


def _default_g2_check(g2_rundir: str):
    prep_path = os.path.join(os.path.dirname(__file__), "h1render_prep.py")
    spec = importlib.util.spec_from_file_location("h1render_prep", prep_path)
    prep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(prep)
    _det, _ver, filt, fsha = prep.g2_guard(g2_rundir, provisional_dryrun=False)
    marker_path = os.path.join(g2_rundir, "G2V5_DET_VERIFY_OK_PROVISIONAL")
    lines = open(marker_path).read().splitlines()
    if len(lines) < 2:
        _refuse("G2 provisional marker malformed")
    marker_record = json.loads(lines[1])
    return filt, fsha, marker_record


g2_check = _default_g2_check


def _default_product_record_ids(fids: set[str]) -> dict[str, list[str]]:
    import collections

    import pandas as pd

    H = os.path.expanduser("~/c27_data")
    members: dict[str, list[str]] = collections.defaultdict(list)
    for p in (
        f"{H}/fam/union/families_union_open.parquet",
        f"{H}/fam/union/families_union_dsld_fdc.parquet",
        f"{H}/fam/w2/families_w2.parquet",
    ):
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            if fid in fids:
                members[fid].append(rid)
    out = {}
    for fid in fids:
        rids = sorted(set(members.get(fid, [])))
        out[fid] = [r for r in rids if r.startswith(("dsld:", "fdc:"))]
    return out


product_record_ids = _default_product_record_ids


def _validate_units_train_chain(
    units_train_path: str,
    check_path: str,
    g2_rundir: str,
    marker_record: dict,
) -> tuple[dict, dict, str, set[str]]:
    if not os.path.isfile(units_train_path):
        _refuse("units_train missing")
    det_path = os.path.join(os.path.dirname(units_train_path), "UNITS_TRAIN_DET.json")
    if not os.path.isfile(det_path):
        _refuse("UNITS_TRAIN_DET missing")
    if not os.path.isfile(check_path):
        _refuse("units_train check missing")
    units_train_sha = _file_sha256(units_train_path)
    det = json.load(open(det_path))
    if det.get("units_train_sha256") != units_train_sha:
        _refuse("UNITS_TRAIN_DET units_train sha mismatch")
    chk = json.load(open(check_path))
    if not chk.get("pass"):
        _refuse("G2_TRAIN_UNITS_CHECK not pass")
    if chk.get("units_train_sha256") != units_train_sha:
        _refuse("units_train check sha mismatch")
    if chk.get("units_train_det_sha256") != _file_sha256(det_path):
        _refuse("units_train check det sha mismatch")
    marker_path = os.path.join(g2_rundir, "G2V5_DET_VERIFY_OK_PROVISIONAL")
    marker_sha = _file_sha256(marker_path)
    if chk.get("marker_sha256") != marker_sha:
        _refuse("units_train check marker sha mismatch")
    addendum = set(chk.get("addendum_drop_open_units") or [])
    return det, chk, units_train_sha, addendum


def _default_train_member_counts(fids: set[str]) -> dict[str, int]:
    """Distinct member records per family across the three family parquets (all sources)."""
    import collections

    import pandas as pd

    H = os.path.expanduser("~/c27_data")
    mem: dict[str, set] = collections.defaultdict(set)
    for p in (
        f"{H}/fam/union/families_union_open.parquet",
        f"{H}/fam/union/families_union_dsld_fdc.parquet",
        f"{H}/fam/w2/families_w2.parquet",
    ):
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            if fid in fids:
                mem[fid].add(rid)
    return {f: len(mem.get(f, ())) for f in fids}


train_member_counts = _default_train_member_counts


def _account_train_family_skips(
    *,
    fams: list[dict],
    train_ids: set[str],
    pilot_ids: set[str],
    units_by_fid: dict[str, dict],
    units_train_units: list[dict],
    drop_open: set[str],
    rid_map: dict[str, list[str]] | None = None,
    units_train_det: dict | None = None,
    member_counts: dict[str, int] | None = None,
    giant_id: str | None,
    stop_on_undeclared: bool,
) -> tuple[dict, bool]:
    from collections import Counter

    counts: Counter = Counter()
    has_brand = bool(units_train_units) and giant_id is not None
    covered_parents = {str(u.get("parent_family_id", u["family_id"])) for u in units_train_units}
    dh = (units_train_det or {}).get("declared_family_h16") or {}
    h16_reason = {h: r for r, hs in dh.items() for h in hs}
    todo = [f for f in fams if str(f["family_id"]) in train_ids and str(f["family_id"]) not in pilot_ids
            and str(f["family_id"]) not in units_by_fid and str(f["family_id"]) not in covered_parents]
    if member_counts is None:
        member_counts = train_member_counts({str(f["family_id"]) for f in todo}) if (todo and stop_on_undeclared) else {}
    for f in fams:
        fid = str(f["family_id"])
        if fid in pilot_ids or fid not in train_ids or fid in units_by_fid:
            continue
        if fid in covered_parents:
            if fid == giant_id and has_brand:
                counts["giant_parent"] += 1
            continue
        h16 = hashlib.sha256(fid.encode()).hexdigest()[:16]
        n_mem = int(member_counts.get(fid, 0))
        reason = h16_reason.get(h16)
        if reason is None:
            if f.get("forced_reason") == "infeasible":
                reason = "fe1_infeasible"
            elif n_mem < 5:
                reason = "lt5_records"
            elif fid in drop_open:
                reason = "in_drop_open_families"
        if reason is None or reason == "open_builder_missing":
            if stop_on_undeclared:
                counts["train_family_undeclared_skip"] += 1
            continue
        counts[reason] += 1

    if not stop_on_undeclared:
        unit_fids = set(units_by_fid) | covered_parents
        counts["train_family_no_unit"] = sum(
            1
            for f in fams
            if str(f["family_id"]) in train_ids
            and str(f["family_id"]) not in pilot_ids
            and str(f["family_id"]) not in unit_fids
        )
        return dict(counts), False
    return dict(counts), counts.get("train_family_undeclared_skip", 0) > 0


def _family_order_key(unit: dict, key: bytes) -> bytes:
    return hmac.new(key, unit["family_id"].encode(), hashlib.sha256).digest()


def pick_surface(key: bytes, fid: str, j: int, st: str) -> str:
    if st == "open":
        return "attribute"
    share = S.SURFACE_SHARE[st]["transaction"]
    h = int(hmac.new(key, f"{fid}|{j}|surf".encode(), hashlib.sha256).hexdigest()[:8], 16) / 2**32
    return "transaction" if h < share else "attribute"


def _gold_support_ok(gold_str: str) -> bool:
    try:
        data = json.loads(gold_str)
    except json.JSONDecodeError:
        return False
    for item in data.get("itemsets") or []:
        if int(item.get("support", 0)) < MINSUP:
            return False
        if len(item.get("items") or []) > KMAX:
            return False
    return True


def verify_case(case: dict) -> tuple[bool, str]:
    if case.get("minsup") != MINSUP or case.get("kmax") != KMAX:
        return False, "minsup_kmax"
    n_rows = case.get("n_rows", 0)
    if not (S.ROWS[0] <= n_rows <= S.ROWS[1]):
        return False, "n_rows"
    if n_rows < S.ROWS[0]:
        return False, "too_few_rows"
    if case.get("gold_size", 0) > 60:
        return False, "gold_over_60"
    if not _gold_support_ok(case.get("gold", "")):
        return False, "gold_support"
    rt_gold, agree, _ = mine_agreed(parse_render(case["rendered"], case["surface"]), MINSUP, KMAX)
    if not agree or gold_json(rt_gold) != case["gold"]:
        return False, "roundtrip"
    return True, "ok"


def build_messages(case: dict) -> list[dict]:
    item_desc = "column=value" if case["surface"] == "attribute" else "one listed ingredient"
    user = PROMPT_TMPL.format(
        kmax=KMAX,
        minsup=MINSUP,
        surface=case["surface"],
        item_desc=item_desc,
        table=case["rendered"],
    )
    assistant = f"<think>\n{scratch(case)}\n</think>\n\n{case['gold']}"
    return [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]


def scratch_token_count(case: dict, tokenizer) -> int:
    return len(tokenizer.encode(scratch(case), add_special_tokens=False))


def _atomic_write(path: str, data: bytes, mode: int = 0o600) -> None:
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.chmod(path, mode)


def _write_json_atomic(path: str, obj: dict, mode: int = 0o600) -> None:
    body = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    _atomic_write(path, body + b"\n", mode)


def _outdir_refuse(outdir: str) -> None:
    if os.path.isdir(outdir) and os.listdir(outdir):
        _refuse("OUTDIR not empty")


def _load_tokenizer(path: str):
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(path)


def _load_train_hashes_header(path: str) -> dict:
    import gzip

    with gzip.open(path, "rt", encoding="utf-8") as gz:
        for line in gz:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if obj.get("t") == "header":
                return obj
    _refuse("train_hashes bundle missing header")


def _load_bundle_case_rs(path: str) -> set[str]:
    import gzip

    rs_set: set[str] = set()
    with gzip.open(path, "rt", encoding="utf-8") as gz:
        for line in gz:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if obj.get("t") == "case":
                rs = obj.get("rs")
                if isinstance(rs, str) and len(rs) == 64:
                    rs_set.add(rs)
    return rs_set


def run(
    units_path: str,
    split_families_path: str,
    train_pilot_path: str,
    g2_rundir: str,
    gate_dir: str,
    outdir: str,
    tokenizer_path: str,
    *,
    per_family: int = 12,
    j_max: int = 40,
    key: bytes = KEY,
    train_hashes: str | None = None,
    units_train_path: str | None = None,
    units_train_check_path: str | None = None,
    dsld_purge_path: str | None = None,
) -> dict:
    gate_mod = _import_h1render_gate()
    if not gate_mod.require_gate(gate_dir):
        _refuse("H1-render gate not PASS")

    ok, reason = plan_g2_check(g2_rundir=g2_rundir)
    if not ok:
        _refuse(f"plan-G2 not PASS: {reason}")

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

    _outdir_refuse(outdir)
    os.makedirs(outdir, mode=0o700, exist_ok=True)

    fams = json.load(open(split_families_path))["families"]
    tpa = json.load(open(train_pilot_path))
    train_ids = {str(f["family_id"]) for f in fams if f.get("forced") == "TRAIN"} | set(map(str, tpa["TRAIN"]))
    exc = _load_g2_exclusion()
    excluded_families_n = 0
    if exc:
        train_ids -= set(exc["families"])
        excluded_families_n = exc["families_n"]
    pilot_ids = set(map(str, tpa.get("PILOT") or []))
    for f in fams:
        fid = str(f["family_id"])
        if fid in train_ids and f.get("forced") not in (None, "TRAIN"):
            print("REFUSE: TRAIN family forced to non-TRAIN split", flush=True)
            sys.exit(2)

    drop_f = set(map(str, filt.get("drop_open_families") or []))
    drop_p = set(map(str, filt.get("drop_products") or []))

    units_train_det: dict | None = None
    units_train_sha: str | None = None
    units_train_check_sha: str | None = None
    addendum_drop: set[str] = set()
    giant_id: str | None = None
    if units_train_path:
        if not units_train_check_path:
            _refuse("units_train check path required with units_train")
        units_train_det, _chk, units_train_sha, addendum_drop = _validate_units_train_chain(
            units_train_path, units_train_check_path, g2_rundir, marker_record
        )
        units_train_check_sha = _file_sha256(units_train_check_path)
        giant_id = units_train_det.get("giant_family_id")
        if isinstance(giant_id, str):
            pass
        else:
            bm_g = units_train_det.get("brand_map_sha256")
            giant_id = None

    bundle_rs: set[str] | None = None
    train_hashes_sha256: str | None = None
    bundle_header: dict | None = None
    dsld_purge_sha256: str | None = None
    purge_set: set[str] | None = None
    if train_hashes is not None:
        if not os.path.isfile(train_hashes):
            _refuse("train_hashes bundle missing")
        train_hashes_sha256 = _file_sha256(train_hashes)
        bundle_header = _load_train_hashes_header(train_hashes)
        bundle_rs = _load_bundle_case_rs(train_hashes)
        header_purge_sha = bundle_header.get("dsld_purge_sha256")
        if header_purge_sha is not None:
            if not dsld_purge_path:
                _refuse("--dsld-purge required when train_hashes header carries dsld_purge_sha256")
            purge_set, dsld_purge_sha256 = load_dsld_purge(dsld_purge_path)
            if dsld_purge_sha256 != header_purge_sha:
                _refuse("dsld-purge file sha256 mismatch vs train_hashes header")
        elif dsld_purge_path:
            purge_set, dsld_purge_sha256 = load_dsld_purge(dsld_purge_path)
    elif dsld_purge_path:
        purge_set, dsld_purge_sha256 = load_dsld_purge(dsld_purge_path)

    counts: dict = {
        "rejections": {},
        "by_source_surface_bin": {},
        "families_rendered": 0,
        "families_excluded": 0,
        "excluded_families_n": excluded_families_n,
        "families_pilot_excluded": 0,
        "families_dropped_open": 0,
        "products_dropped": 0,
        "products_purged_dsld": 0,
        "stop_product_id_mismatch": 0,
        "scratch_over_cap": 0,
        "max_scratch_tokens": 0,
        "g3_fail": {},
        "families_dropped_open_addendum": 0,
        "max_cap_group_share": 0.0,
        "n_cap_groups": 0,
    }

    def bump(d: dict, k: str, n: int = 1) -> None:
        d[k] = d.get(k, 0) + n

    units_by_fid: dict[str, dict] = {}
    product_fids: set[str] = set()
    with open(units_path) as uf:
        for line in uf:
            u = json.loads(line)
            u["family_id"] = str(u["family_id"])
            fid = u["family_id"]
            if fid in pilot_ids:
                bump(counts, "families_pilot_excluded")
                continue
            if fid not in train_ids:
                continue
            if u["source_type"] == "open" and fid in drop_f:
                bump(counts, "families_dropped_open")
                continue
            units_by_fid[fid] = u
            if u["source_type"] != "open":
                product_fids.add(fid)

    rid_map = product_record_ids(product_fids) if product_fids else {}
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
            if purge_set and is_purged_dsld(rid, purge_set):
                bump(counts, "products_purged_dsld")
                continue
            kept.append(p)
        u["products"] = kept

    if mismatch:
        _write_json_atomic(os.path.join(outdir, "STOP.json"), {"counts": counts})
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
                        _write_json_atomic(os.path.join(outdir, "STOP.json"), {"counts": counts})
                        sys.exit(3)
                    kept_p, kept_r = [], []
                    for p, rid in zip(prods, rids):
                        if rid in drop_p:
                            bump(counts, "products_dropped")
                            continue
                        if purge_set and is_purged_dsld(rid, purge_set):
                            bump(counts, "products_purged_dsld")
                            continue
                        kept_p.append(p)
                        kept_r.append(rid)
                    u["products"] = kept_p
                    u["record_ids"] = kept_r
                units_train_list.append(u)

    tokenizer = _load_tokenizer(tokenizer_path)
    ordered = sorted(
        list(units_by_fid.values()) + units_train_list,
        key=lambda u: _family_order_key(u, key),
    )
    rows_out = []
    g3_failed = False
    cap_group_kept: dict[str, int] = {}

    for unit in ordered:
        fid = unit["family_id"]
        st = unit["source_type"]
        cap_group = str(unit.get("cap_group", fid))
        cap_budget = per_family - cap_group_kept.get(cap_group, 0)
        if cap_budget <= 0:
            continue
        seen_sha: set[str] = set()
        kept_cases = []
        for j in range(j_max):
            if len(kept_cases) >= cap_budget:
                break
            surface = pick_surface(key, fid, j, st)
            case, reason = S.draw(unit, key, j, surface)
            rk = f"{st}|{surface}|{reason if case is None else 'ok'}"
            if case is None:
                bump(counts["rejections"], reason)
                continue
            csha = case["sha256"]
            if bundle_rs is not None and csha not in bundle_rs:
                bump(counts["rejections"], "not_in_g2g3_bundle")
                continue
            if csha in seen_sha:
                bump(counts["rejections"], "duplicate_sha")
                continue
            n_scr = scratch_token_count(case, tokenizer)
            counts["max_scratch_tokens"] = max(counts["max_scratch_tokens"], n_scr)
            if n_scr > SCRATCH_CAP:
                bump(counts, "scratch_over_cap")
                bump(counts["rejections"], "scratch_over_cap")
                continue
            ok, rule = verify_case(case)
            if not ok:
                bump(counts["g3_fail"], rule)
                g3_failed = True
                continue
            seen_sha.add(csha)
            kept_cases.append(case)
            cell = f"{st}|{surface}|{case['gold_bin']}"
            bump(counts["by_source_surface_bin"], cell)

        if kept_cases:
            bump(counts, "families_rendered")
            cap_group_kept[cap_group] = cap_group_kept.get(cap_group, 0) + len(kept_cases)
            for case in kept_cases:
                rows_out.append((case["sha256"], fid, case))
        else:
            bump(counts, "families_excluded")

    if g3_failed:
        _write_json_atomic(os.path.join(outdir, "STOP.json"), {"counts": counts})
        sys.exit(3)

    total_examples = len(rows_out)
    if total_examples > 0 and cap_group_kept:
        counts["n_cap_groups"] = len(cap_group_kept)
        counts["max_cap_group_share"] = max(v / total_examples for v in cap_group_kept.values())
        if units_train_path and counts["max_cap_group_share"] > 0.01:
            _write_json_atomic(os.path.join(outdir, "STOP.json"), {"counts": counts})
            sys.exit(3)

    skip_counts, skip_stop = _account_train_family_skips(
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
        _write_json_atomic(os.path.join(outdir, "STOP.json"), {"counts": counts})
        sys.exit(3)

    g2_result = os.path.join(g2_rundir, "g2_det_result.json")
    if os.path.isfile(g2_result):
        exp = json.load(open(g2_result)).get("counts", {}).get("trainside_families")
        all_train = {str(f["family_id"]) for f in fams if f.get("forced") == "TRAIN"} | set(map(str, tpa["TRAIN"]))
        all_pilot = set(map(str, tpa.get("PILOT") or []))
        got_n = len(all_train | all_pilot)
        if exp is not None and got_n != exp:
            counts["trainside_family_count_mismatch"] = 1
            if units_train_path:
                _write_json_atomic(os.path.join(outdir, "STOP.json"), {"counts": counts})
                sys.exit(3)
    else:
        counts["trainside_family_count_note"] = "g2_det_result.json missing"

    rows_out.sort(key=lambda x: x[0])
    lines = []
    for _csha, fid, case in rows_out:
        rec = {
            "messages": build_messages(case),
            "source": case["source_type"],
            "surface": case["surface"],
            "gold_bin": case["gold_bin"],
            "gold_size": case["gold_size"],
            "n_rows": case["n_rows"],
            "case_sha256": case["sha256"],
            "family_hash": hashlib.sha256(fid.encode()).hexdigest()[:16],
        }
        lines.append(json.dumps(rec, ensure_ascii=False, separators=(",", ":")))

    jsonl_path = os.path.join(outdir, "train_render.jsonl")
    body = ("\n".join(lines) + ("\n" if lines else "")).encode()
    _atomic_write(jsonl_path, body, 0o600)
    data_sha = hashlib.sha256(body).hexdigest()

    gate_pass_path = os.path.join(gate_dir, "H1RENDER_GATE_PASS")
    manifest = {
        "kind": "C27_TRAIN_RENDER",
        "data_sha256": data_sha,
        "gate_pass_sha256": _file_sha256(gate_pass_path),
        "units_sha256": units_sha,
        "g2_marker_sha256": _file_sha256(os.path.join(g2_rundir, "G2V5_DET_VERIFY_OK_PROVISIONAL")),
        "filter_sha256": filter_sha256,
        "train_render_code_sha256": _file_sha256(__file__),
        "sampler_code_sha256": _file_sha256(SAMPLER_PATH),
        "key": key.decode(),
        "per_family_cap": per_family,
        "J": j_max,
        "rungs": RUNGS,
        "scratch_cap_tokens": SCRATCH_CAP,
        "counts": counts,
    }
    if train_hashes_sha256 is not None:
        manifest["train_hashes_sha256"] = train_hashes_sha256
    if dsld_purge_sha256 is not None:
        manifest["dsld_purge_sha256"] = dsld_purge_sha256
    if units_train_sha:
        manifest["units_train_sha256"] = units_train_sha
        manifest["units_train_det_sha256"] = _file_sha256(
            os.path.join(os.path.dirname(units_train_path), "UNITS_TRAIN_DET.json")
        )
        manifest["units_train_check_sha256"] = units_train_check_sha
    _write_json_atomic(jsonl_path + ".manifest.json", manifest)
    return counts


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description="C27 TRAIN render -> chat JSONL")
    p.add_argument("units")
    p.add_argument("split_families")
    p.add_argument("train_pilot_assigned")
    p.add_argument("g2_rundir")
    p.add_argument("gate_dir")
    p.add_argument("outdir")
    p.add_argument("--tokenizer", required=True)
    p.add_argument("--train-hashes", required=True, dest="train_hashes")
    p.add_argument("--units-train", dest="units_train", default=None)
    p.add_argument("--units-train-check", dest="units_train_check", default=None)
    p.add_argument("--dsld-purge", dest="dsld_purge", default=None)
    p.add_argument("--per-family", type=int, default=12)
    p.add_argument("--j", type=int, default=40, dest="j_max")
    args = p.parse_args(argv)
    counts = run(
        args.units,
        args.split_families,
        args.train_pilot_assigned,
        args.g2_rundir,
        args.gate_dir,
        args.outdir,
        args.tokenizer,
        per_family=args.per_family,
        j_max=args.j_max,
        train_hashes=args.train_hashes,
        units_train_path=args.units_train,
        units_train_check_path=args.units_train_check,
        dsld_purge_path=args.dsld_purge,
    )
    print(json.dumps(counts, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
