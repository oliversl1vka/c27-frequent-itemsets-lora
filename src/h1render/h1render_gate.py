"""H1-render gate: enforce neighbour review rules on h1render_packet.json + REVIEWS.json.

Every real-data training launcher must call require_gate(outdir) before proceeding; it re-checks
H1RENDER_GATE_PASS against the current packet and reviews file hashes.
"""
import hashlib
import importlib.util
import json
import os
import sys

_GROUPS = (
    "open|attribute",
    "dsld|transaction",
    "dsld|attribute",
    "fdc|transaction",
    "fdc|attribute",
)
_PASS_MARKER = "H1RENDER_GATE_PASS"
_GATE = "H1-render"

# D011-50 §12: Oliver's explicit ruling (answer to t119s1139, 16:29 CET 2026-11-04): "Rule 71e373 and bb3aa8
# acceptable at post-drop Jaccard 0.6/0.5, logged openly". A reviewer entry keeps its own verdict ("unsure"); the
# gate accepts it only with an oliver_ruling_override object whose ref, family and drop sha match this table exactly.
OLIVER_RULING_OVERRIDES = {
    "D011-50§12:t119s1139": {
        "families": frozenset({"71e373fcd5568ff5", "bb3aa818024967e6"}),
        "verdicts": frozenset({"unsure"}),
        "basis_train_drop_sha256": "e9489eb472ad4ad59a44730d30f23d67212bf68942bc25d5e1ff73a7fe3ef145",
    },
}


def override_ok(entry):
    """True iff a non-distinct review entry carries a valid, table-listed Oliver ruling override."""
    ov = entry.get("oliver_ruling_override")
    if not isinstance(ov, dict):
        return False
    rule = OLIVER_RULING_OVERRIDES.get(ov.get("ruling_ref"))
    if rule is None:
        return False
    drop = rule["basis_train_drop_sha256"]
    return (
        entry.get("family_hash") in rule["families"]
        and entry.get("verdict") in rule["verdicts"]
        and ov.get("basis_train_drop_sha256") == drop
        and entry.get("basis_train_drop_sha256") == drop
        and ov.get("accept") is True
    )


def _default_plan_g2_check():
    gate_py = os.path.join(os.path.dirname(__file__), "plan_g2_gate.py")
    spec = importlib.util.spec_from_file_location("plan_g2_gate_h1", gate_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.require_plan_g2()


plan_g2_check = _default_plan_g2_check


def _file_sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _gate_code_sha256():
    return _file_sha256(__file__)


def _units_rebuilt_path():
    return os.path.expanduser(
        os.environ.get("C27_UNITS_REBUILT", "~/c27_data/final/bundle/UNITS_REBUILT_DET.json")
    )


def units_rebuilt_ok():
    path = _units_rebuilt_path()
    try:
        with open(path) as f:
            rec = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(rec, dict) or rec.get("kind") != "UNITS_REBUILT_DET":
        return False
    if rec.get("rebuilt_after") != "D011-26":
        return False
    units_path = rec.get("units_path")
    prep_code_path = rec.get("prep_code_path")
    if not isinstance(units_path, str) or not isinstance(prep_code_path, str):
        return False
    try:
        if rec.get("units_sha256") != _file_sha256(units_path):
            return False
        if rec.get("prep_code_sha256") != _file_sha256(prep_code_path):
            return False
    except OSError:
        return False
    return True


def _import_ledger():
    import importlib.util

    candidates = [
        os.path.expanduser("~/c27_ops/ledger"),
        os.path.join(os.path.dirname(__file__), "..", "ledger"),
    ]
    for base in candidates:
        mod_path = os.path.join(os.path.abspath(base), "devtest_ledger.py")
        if os.path.isfile(mod_path):
            spec = importlib.util.spec_from_file_location("devtest_ledger", mod_path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("devtest_ledger not found")


def _ledger_has_h1render_prep(cases_sha256):
    ledger = _import_ledger()
    ok, _, _ = ledger.verify()
    if not ok:
        return False
    path = ledger.default_path()
    if not os.path.isfile(path):
        return False
    with open(path, "rb") as f:
        for raw in f:
            if not raw.strip():
                continue
            try:
                obj = json.loads(raw.decode("utf-8").rstrip("\n\r"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                return False
            if obj.get("purpose") == "h1render_prep" and obj.get("cases_sha256") == cases_sha256:
                return True
    return False


def _families_needing_review(neighbour_review):
    by_fam = {}
    for e in neighbour_review:
        fh = e.get("family_hash")
        j = float(e.get("nearest_trainside_row_jaccard", 0))
        by_fam[fh] = max(by_fam.get(fh, 0.0), j)
    return {fh for fh, mx in by_fam.items() if mx >= 0.50}


_R4_ROWSIZE = "R4_ROWSIZE.json"
_R4_KIND = "C27_H1R_R4_ROWSIZE"


def _r4_strict(neighbour):
    """Original R4 (D011-8): any exact row or any Jaccard >= 0.90 fails."""
    for e in neighbour:
        if e.get("nearest_is_exact_row") or float(e.get("nearest_trainside_row_jaccard", 0)) >= 0.90:
            return True
    return False


def _r4(outdir, neighbour, packet_sha, cases_sha):
    """Return (fail: bool, rowsize_sha256 or None).

    D011-50 (Oliver ruling 2026-11-04, plan §3.3): if OUTDIR/R4_ROWSIZE.json exists, R4 counts exact / >=0.90 matches only
    on rows with >=3 items. The supplement must be bound to this packet and cases file, cover exactly the neighbour cases,
    use min_items 3, and reproduce the packet (all_rows_max_jaccard >= packet Jaccard - 1e-4; exact flags not weaker).
    Any malformed / unbound supplement FAILS R4 (fail closed). Without a supplement the original strict R4 applies."""
    path = os.path.join(outdir, _R4_ROWSIZE)
    if not os.path.exists(path):
        return _r4_strict(neighbour), None
    try:
        with open(path) as f:
            sup = json.load(f)
        sha = _file_sha256(path)
    except (OSError, json.JSONDecodeError):
        return True, None
    if not isinstance(sup, dict) or sup.get("kind") != _R4_KIND or sup.get("min_items") != 3:
        return True, sha
    if sup.get("packet_sha256") != packet_sha or sup.get("cases_file_sha256") != cases_sha:
        return True, sha
    recs = sup.get("cases")
    if not isinstance(recs, list):
        return True, sha
    by = {}
    for r in recs:
        if not isinstance(r, dict) or r.get("case_sha256") in by:
            return True, sha
        by[r.get("case_sha256")] = r
    if set(by) != {e.get("case_sha256") for e in neighbour} or len(by) != len(neighbour):
        return True, sha
    for e in neighbour:
        r = by[e.get("case_sha256")]
        try:
            all_j = float(r["all_rows_max_jaccard"]); ge3_j = float(r["ge3_max_jaccard"])
        except (KeyError, TypeError, ValueError):
            return True, sha
        if all_j + 1e-4 < float(e.get("nearest_trainside_row_jaccard", 0)):
            return True, sha
        if e.get("nearest_is_exact_row") and not r.get("all_rows_exact"):
            return True, sha
        if ge3_j > all_j + 1e-9 or (r.get("ge3_exact") and not r.get("all_rows_exact")):
            return True, sha
        if r.get("ge3_exact") or ge3_j >= 0.9999 or ge3_j >= 0.90:
            return True, sha
    return False, sha


def evaluate(outdir, reviews_path):
    """Return (passed: bool, failed_rules: list[str], context: dict)."""
    failed = []
    ctx = {}
    packet_path = os.path.join(outdir, "h1render_packet.json")
    cases_path = os.path.join(outdir, "h1render_dev_cases.json")

    if not os.path.isfile(packet_path):
        return False, ["R1"], ctx
    try:
        with open(packet_path) as pf:
            packet = json.load(pf)
    except (json.JSONDecodeError, OSError):
        return False, ["R1"], ctx

    ctx["packet_sha256"] = _file_sha256(packet_path)

    cases_sha = packet.get("cases_file_sha256")
    ctx["cases_file_sha256"] = cases_sha
    if packet.get("gate") != _GATE:
        failed.append("R1")
    if not cases_sha or not os.path.isfile(cases_path):
        failed.append("R1")
    elif _file_sha256(cases_path) != cases_sha:
        failed.append("R1")

    neighbour = packet.get("neighbour_review") or []
    render = packet.get("render_check") or []

    if len(neighbour) != 20 or len(render) != 10:
        failed.append("R2")
    ng = {}
    rg = {}
    for e in neighbour:
        ng[e.get("group")] = ng.get(e.get("group"), 0) + 1
    for e in render:
        rg[e.get("group")] = rg.get(e.get("group"), 0) + 1
    for g in _GROUPS:
        if ng.get(g, 0) != 4 or rg.get(g, 0) != 2:
            failed.append("R2")
            break

    for e in render:
        if e.get("rows_traced_to_raw_record") != e.get("rows_total"):
            failed.append("R3")
            break
        if not e.get("roundtrip_gold_equal"):
            failed.append("R3")
            break
        if not e.get("nfc_stable"):
            failed.append("R3")
            break

    r4_fail, r4_sha = _r4(outdir, neighbour, ctx.get("packet_sha256"), cases_sha)
    ctx["r4_rowsize_sha256"] = r4_sha
    if r4_fail:
        failed.append("R4")

    need_fams = _families_needing_review(neighbour)
    ctx["n_families_reviewed"] = len(need_fams)
    max_jaccard = 0.0
    for e in neighbour:
        max_jaccard = max(max_jaccard, float(e.get("nearest_trainside_row_jaccard", 0)))
    ctx["max_jaccard"] = max_jaccard

    if not os.path.isfile(reviews_path):
        failed.append("R6")
        reviews = None
    else:
        try:
            with open(reviews_path) as rf:
                reviews = json.load(rf)
        except (json.JSONDecodeError, OSError):
            failed.append("R6")
            reviews = None

    ctx["reviews_sha256"] = _file_sha256(reviews_path) if os.path.isfile(reviews_path) else None

    if reviews is not None:
        if reviews.get("packet_sha256") != ctx["packet_sha256"]:
            failed.append("R6")
        rev_list = reviews.get("reviews")
        if not isinstance(rev_list, list):
            failed.append("R6")
            rev_list = []
        known_fams = {e.get("family_hash") for e in neighbour}
        by_fam_rev = {}
        overrides = []
        for r in rev_list:
            if not isinstance(r, dict):
                failed.append("R6")
                continue
            v = r.get("verdict")
            if v not in ("distinct", "near_duplicate", "unsure"):
                failed.append("R6")
            if v in ("near_duplicate", "unsure"):
                if override_ok(r):
                    overrides.append(r.get("family_hash"))
                else:
                    failed.append("R6")
            elif "oliver_ruling_override" in r:
                failed.append("R6")  # an override on a distinct entry is malformed
            fh = r.get("family_hash")
            if fh not in known_fams:
                failed.append("R6")
            by_fam_rev.setdefault(fh, []).append(r)

        for fh in need_fams:
            fam_revs = by_fam_rev.get(fh, [])
            if not fam_revs:
                failed.append("R5")
                continue
            reviewers = {r.get("reviewer") for r in fam_revs if r.get("reviewer")}
            if len(reviewers) < 2:
                failed.append("R5")
        ctx["oliver_ruling_overrides"] = sorted(overrides)
    elif need_fams:
        failed.append("R5")

    if not _ledger_has_h1render_prep(cases_sha):
        failed.append("R7")

    ctx["n_neighbour"] = len(neighbour)
    ctx["n_render"] = len(render)
    passed = len(failed) == 0
    ctx["rules"] = ["R1", "R2", "R3", "R4", "R5", "R6", "R7"]
    return passed, sorted(set(failed)), ctx


def _atomic_write_pass(outdir, payload):
    path = os.path.join(outdir, "H1RENDER_GATE_PASS")
    tmp = path + ".tmp"
    line2 = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    with open(tmp, "w") as f:
        f.write(_PASS_MARKER + "\n")
        f.write(line2 + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def run_gate(outdir, reviews_path):
    if os.path.realpath(reviews_path) != os.path.realpath(os.path.join(outdir, "REVIEWS.json")):
        print("R6")  # require_gate re-checks OUTDIR/REVIEWS.json, so the gate only accepts that path
        return 1
    passed, failed, ctx = evaluate(outdir, reviews_path)
    if not passed:
        for r in failed:
            print(r)
        return 1
    ok, reason = plan_g2_check()
    if not ok:
        print(f"REFUSE: plan-G2 not PASS: {reason}")
        return 1
    payload = {
        "packet_sha256": ctx["packet_sha256"],
        "reviews_sha256": ctx["reviews_sha256"],
        "cases_file_sha256": ctx["cases_file_sha256"],
        "n_neighbour": ctx["n_neighbour"],
        "n_render": ctx["n_render"],
        "n_families_reviewed": ctx["n_families_reviewed"],
        "max_jaccard": ctx["max_jaccard"],
        "rules": ctx["rules"],
        "gate_code_sha256": _gate_code_sha256(),
        "r4_rowsize_sha256": ctx.get("r4_rowsize_sha256"),
        "oliver_ruling_overrides": ctx.get("oliver_ruling_overrides", []),
    }
    _atomic_write_pass(outdir, payload)
    return 0


def require_gate(outdir):
    """Return True iff H1RENDER_GATE_PASS matches current packet and REVIEWS.json hashes."""
    pass_path = os.path.join(outdir, "H1RENDER_GATE_PASS")
    reviews_path = os.path.join(outdir, "REVIEWS.json")
    packet_path = os.path.join(outdir, "h1render_packet.json")
    if not os.path.isfile(pass_path):
        return False
    try:
        lines = open(pass_path).read().splitlines()
        if len(lines) < 2 or lines[0].strip() != _PASS_MARKER:
            return False
        rec = json.loads(lines[1])
    except (json.JSONDecodeError, OSError):
        return False
    if not os.path.isfile(packet_path) or not os.path.isfile(reviews_path):
        return False
    if rec.get("packet_sha256") != _file_sha256(packet_path):
        return False
    if rec.get("reviews_sha256") != _file_sha256(reviews_path):
        return False
    if rec.get("gate_code_sha256") != _gate_code_sha256():
        return False
    passed, _, ctx = evaluate(outdir, reviews_path)
    if rec.get("r4_rowsize_sha256") != ctx.get("r4_rowsize_sha256"):
        return False
    return passed and units_rebuilt_ok()


def main(argv=None):
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 2:
        print("usage: h1render_gate.py OUTDIR REVIEWS.json", file=sys.stderr)
        sys.exit(2)
    sys.exit(run_gate(args[0], args[1]))


if __name__ == "__main__":
    main()
