"""Tests for h1render_gate (synthetic packets only)."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GATE_PATH = ROOT / "src" / "h1render" / "h1render_gate.py"
LEDGER_PATH = ROOT / "src" / "ledger" / "devtest_ledger.py"
PREP_PATH = ROOT / "src" / "h1render" / "h1render_prep.py"

_GROUPS = (
    "open|attribute",
    "dsld|transaction",
    "dsld|attribute",
    "fdc|transaction",
    "fdc|attribute",
)


def _load_gate():
    spec = importlib.util.spec_from_file_location("h1render_gate", GATE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_ledger():
    spec = importlib.util.spec_from_file_location("devtest_ledger", LEDGER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _neighbour_entry(group, family_hash, jaccard, exact=False):
    return {
        "case_sha256": hashlib.sha256(f"{group}:{family_hash}:{jaccard}".encode()).hexdigest(),
        "group": group,
        "n_rows": 3,
        "family_hash": family_hash,
        "nearest_trainside_row_jaccard": jaccard,
        "nearest_record_hash": hashlib.sha256(b"rec").hexdigest()[:16],
        "nearest_is_exact_row": exact,
    }


def _render_entry(group, family_hash="aa" * 8):
    return {
        "case_sha256": hashlib.sha256(f"render:{group}".encode()).hexdigest(),
        "group": group,
        "n_rows": 2,
        "family_hash": family_hash,
        "rows_traced_to_raw_record": 2,
        "rows_total": 2,
        "roundtrip_gold_equal": True,
        "nfc_stable": True,
    }


def _build_neighbour_review(family_jaccard=None):
    """family_jaccard: optional dict family_hash -> jaccard for all 4 neighbour slots in first group."""
    family_jaccard = family_jaccard or {}
    neigh = []
    fam_i = 0
    for g in _GROUPS:
        for _ in range(4):
            fh = f"{fam_i:016x}"
            j = family_jaccard.get(fh, 0.1)
            neigh.append(_neighbour_entry(g, fh, j))
            fam_i += 1
    return neigh


def _write_units_rebuilt(tmp_path, monkeypatch):
    bundle = tmp_path / "c27_data" / "final" / "bundle"
    bundle.mkdir(parents=True)
    units = bundle / "units.jsonl"
    units.write_text("{}\n")
    prep = tmp_path / "prep_code.py"
    prep.write_text("# prep\n")
    rec_path = bundle / "UNITS_REBUILT_DET.json"
    rec = {
        "kind": "UNITS_REBUILT_DET",
        "rebuilt_after": "D011-26",
        "units_path": str(units),
        "prep_code_path": str(prep),
        "units_sha256": hashlib.sha256(units.read_bytes()).hexdigest(),
        "prep_code_sha256": hashlib.sha256(prep.read_bytes()).hexdigest(),
    }
    rec_path.write_text(json.dumps(rec, sort_keys=True))
    monkeypatch.setenv("C27_UNITS_REBUILT", str(rec_path))
    return units, prep, rec_path


def _write_fixture(tmp_path, monkeypatch, *, neighbour=None, render=None, gate="H1-render", cases_extra=b"", units_rebuilt=True):
    monkeypatch.setenv("HOME", str(tmp_path))
    ledger_path = tmp_path / "ledger" / "devtest_usage.jsonl"
    monkeypatch.setenv("C27_DEVTEST_LEDGER", str(ledger_path))
    out = tmp_path / "out"
    out.mkdir()
    cases_bytes = b"[]" + cases_extra
    cases_path = out / "h1render_dev_cases.json"
    cases_path.write_bytes(cases_bytes)
    cases_sha = hashlib.sha256(cases_bytes).hexdigest()
    neighbour = neighbour if neighbour is not None else _build_neighbour_review()
    render = render if render is not None else [_render_entry(g) for g in _GROUPS for _ in range(2)]
    packet = {
        "gate": gate,
        "neighbour_review": neighbour,
        "render_check": render,
        "cases_file_sha256": cases_sha,
    }
    packet_path = out / "h1render_packet.json"
    with open(packet_path, "w") as f:
        json.dump(packet, f, sort_keys=True)
    packet_sha = hashlib.sha256(packet_path.read_bytes()).hexdigest()
    reviews_path = out / "REVIEWS.json"
    reviews_path.write_text(json.dumps({"packet_sha256": packet_sha, "reviews": []}, sort_keys=True))
    if units_rebuilt:
        _write_units_rebuilt(tmp_path, monkeypatch)
    return out, reviews_path, cases_sha, packet_sha


def _ledger_record(cases_sha, n_cases=30):
    mod = _load_ledger()
    mod.record("DEV", "h1render_prep", "D011-8", n_cases, cases_sha, "c" * 64)


@pytest.fixture
def gate():
    return _load_gate()


@pytest.fixture(autouse=True)
def _stub_plan_g2_pass(gate, monkeypatch):
    monkeypatch.setattr(gate, "plan_g2_check", lambda: (True, "PLAN_G2 PASS"))


def test_run_gate_plan_g2_refusal(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch)
    _ledger_record(cases_sha)
    monkeypatch.setattr(gate, "plan_g2_check", lambda: (False, "fixture fail"))
    assert gate.run_gate(str(out), str(reviews_path)) == 1
    assert not (out / "H1RENDER_GATE_PASS").is_file()


def test_pass_case(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch)
    _ledger_record(cases_sha)
    assert gate.run_gate(str(out), str(reviews_path)) == 0
    assert (out / "H1RENDER_GATE_PASS").is_file()
    assert gate.require_gate(str(out))


def test_r1_bad_gate(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch, gate="WRONG")
    _ledger_record(cases_sha)
    passed, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert not passed and "R1" in failed


def test_r1_cases_sha_mismatch(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch)
    pkt = json.loads((out / "h1render_packet.json").read_text())
    pkt["cases_file_sha256"] = "f" * 64
    (out / "h1render_packet.json").write_text(json.dumps(pkt, sort_keys=True))
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R1" in failed


def test_r2_wrong_counts(gate, tmp_path, monkeypatch):
    neigh = _build_neighbour_review()[:19]
    render = [_render_entry(g) for g in _GROUPS for _ in range(2)]
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch, neighbour=neigh, render=render)
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R2" in failed


def test_r3_render_fail(gate, tmp_path, monkeypatch):
    render = [_render_entry(g) for g in _GROUPS for _ in range(2)]
    render[0]["roundtrip_gold_equal"] = False
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch, render=render)
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R3" in failed


def test_r4_exact_row(gate, tmp_path, monkeypatch):
    neigh = _build_neighbour_review()
    neigh[0]["nearest_is_exact_row"] = True
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R4" in failed


def test_r4_high_jaccard(gate, tmp_path, monkeypatch):
    neigh = _build_neighbour_review()
    neigh[0]["nearest_trainside_row_jaccard"] = 0.91
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R4" in failed


def test_r5_family_max_jaccard_needs_review(gate, tmp_path, monkeypatch):
    fh = "0000000000000000"
    fj = {fh: 0.55}
    neigh = _build_neighbour_review(fj)
    neigh[1] = _neighbour_entry(_GROUPS[0], fh, 0.30)
    out, reviews_path, cases_sha, packet_sha = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R5" in failed


def test_r5_one_reviewer_fails(gate, tmp_path, monkeypatch):
    fh = "0000000000000000"
    fj = {fh: 0.55}
    neigh = _build_neighbour_review(fj)
    out, reviews_path, cases_sha, packet_sha = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    reviews = {
        "packet_sha256": packet_sha,
        "reviews": [
            {"family_hash": fh, "case_sha256": "a" * 64, "reviewer": "alice", "verdict": "distinct", "note_hash": "n1"},
            {"family_hash": fh, "case_sha256": "b" * 64, "reviewer": "alice", "verdict": "distinct", "note_hash": "n2"},
        ],
    }
    reviews_path.write_text(json.dumps(reviews, sort_keys=True))
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R5" in failed


def test_r6_unsure_verdict_fails(gate, tmp_path, monkeypatch):
    fh = "0000000000000000"
    neigh = _build_neighbour_review({fh: 0.55})
    out, reviews_path, cases_sha, packet_sha = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    reviews = {
        "packet_sha256": packet_sha,
        "reviews": [
            {"family_hash": fh, "case_sha256": "a" * 64, "reviewer": "alice", "verdict": "distinct", "note_hash": "n1"},
            {"family_hash": fh, "case_sha256": "b" * 64, "reviewer": "bob", "verdict": "unsure", "note_hash": "n2"},
        ],
    }
    reviews_path.write_text(json.dumps(reviews, sort_keys=True))
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R6" in failed


def test_r6_unknown_family(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, packet_sha = _write_fixture(tmp_path, monkeypatch)
    reviews = {
        "packet_sha256": packet_sha,
        "reviews": [
            {"family_hash": "deadbeefdeadbeef", "case_sha256": "a" * 64, "reviewer": "alice", "verdict": "distinct", "note_hash": "n1"},
        ],
    }
    reviews_path.write_text(json.dumps(reviews, sort_keys=True))
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R6" in failed


def test_r7_missing_ledger(gate, tmp_path, monkeypatch):
    out, reviews_path, _cases_sha, _ = _write_fixture(tmp_path, monkeypatch)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R7" in failed


def test_r5_pass_with_two_reviewers(gate, tmp_path, monkeypatch):
    fh = "0000000000000000"
    neigh = _build_neighbour_review({fh: 0.55})
    out, reviews_path, cases_sha, packet_sha = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    reviews = {
        "packet_sha256": packet_sha,
        "reviews": [
            {"family_hash": fh, "case_sha256": "a" * 64, "reviewer": "alice", "verdict": "distinct", "note_hash": "n1"},
            {"family_hash": fh, "case_sha256": "b" * 64, "reviewer": "bob", "verdict": "distinct", "note_hash": "n2"},
        ],
    }
    reviews_path.write_text(json.dumps(reviews, sort_keys=True))
    _ledger_record(cases_sha)
    passed, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert passed and not failed


def test_tampered_packet_require_gate_false(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch)
    _ledger_record(cases_sha)
    assert gate.run_gate(str(out), str(reviews_path)) == 0
    pkt = json.loads((out / "h1render_packet.json").read_text())
    pkt["counts"] = {"tamper": 1}
    (out / "h1render_packet.json").write_text(json.dumps(pkt, sort_keys=True))
    assert not gate.require_gate(str(out))


def test_h1render_prep_dryrun_does_not_record_ledger():
    text = PREP_PATH.read_text()
    assert "devtest_ledger.record" in text
    dry = text.find("if provisional_dryrun:\n        _provisional_dryrun_write")
    assert dry > 0
    assert "devtest_ledger.record" not in text[dry:]
    idx = text.find("devtest_ledger.record")
    assert "if not provisional_dryrun:" in text[max(0, idx - 500) : idx]


def test_r6_packet_sha_mismatch(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch)
    reviews = json.loads(reviews_path.read_text())
    reviews["packet_sha256"] = "0" * 64
    reviews_path.write_text(json.dumps(reviews, sort_keys=True))
    _ledger_record(cases_sha)
    _, failed, _ = gate.evaluate(str(out), str(reviews_path))
    assert "R6" in failed


def test_require_gate_fails_missing_units_rebuilt(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch, units_rebuilt=False)
    _ledger_record(cases_sha)
    assert gate.run_gate(str(out), str(reviews_path)) == 0
    assert not gate.require_gate(str(out))


def test_require_gate_fails_stale_units_sha(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch)
    _ledger_record(cases_sha)
    assert gate.run_gate(str(out), str(reviews_path)) == 0
    units = tmp_path / "c27_data" / "final" / "bundle" / "units.jsonl"
    units.write_text("{}\n{}\n")
    assert not gate.require_gate(str(out))


def test_require_gate_fails_stale_prep_sha(gate, tmp_path, monkeypatch):
    out, reviews_path, cases_sha, _ = _write_fixture(tmp_path, monkeypatch)
    _ledger_record(cases_sha)
    assert gate.run_gate(str(out), str(reviews_path)) == 0
    prep = tmp_path / "prep_code.py"
    prep.write_text("# changed\n")
    assert not gate.require_gate(str(out))


# ---- D011-50 amended R4 (plan §3.3 vocabulary rows; Oliver ruling 2026-11-04) ----
def _rowsize(out, neighbour, packet_sha, cases_sha, overrides=None, **top):
    recs = []
    for e in neighbour:
        r = {"case_sha256": e["case_sha256"], "all_rows_max_jaccard": e["nearest_trainside_row_jaccard"],
             "all_rows_exact": e["nearest_is_exact_row"], "ge3_max_jaccard": min(e["nearest_trainside_row_jaccard"], 0.5),
             "ge3_exact": False}
        r.update((overrides or {}).get(e["case_sha256"], {}))
        recs.append(r)
    sup = {"kind": "C27_H1R_R4_ROWSIZE", "min_items": 3, "packet_sha256": packet_sha, "cases_file_sha256": cases_sha, "cases": recs}
    sup.update(top)
    (out / "R4_ROWSIZE.json").write_text(json.dumps(sup))
    return sup


def _exact_neigh():
    neigh = _build_neighbour_review()
    neigh[13] = _neighbour_entry("fdc|transaction", neigh[13]["family_hash"], 1.0, exact=True)
    return neigh


def _r4_failed(gate, out, rp):
    return "R4" in gate.evaluate(str(out), str(rp))[1]


def test_r4_amended_vocab_exact_passes(gate, tmp_path, monkeypatch):
    neigh = _exact_neigh()
    out, rp, cs, ps = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    assert _r4_failed(gate, out, rp)  # strict without supplement
    _rowsize(out, neigh, ps, cs)
    assert not _r4_failed(gate, out, rp)


def test_r4_amended_ge3_exact_fails(gate, tmp_path, monkeypatch):
    neigh = _exact_neigh()
    out, rp, cs, ps = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    _rowsize(out, neigh, ps, cs, {neigh[13]["case_sha256"]: {"ge3_max_jaccard": 1.0, "ge3_exact": True}})
    assert _r4_failed(gate, out, rp)


def test_r4_amended_ge3_high_jaccard_fails(gate, tmp_path, monkeypatch):
    neigh = _exact_neigh()
    out, rp, cs, ps = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    _rowsize(out, neigh, ps, cs, {neigh[13]["case_sha256"]: {"ge3_max_jaccard": 0.92}})
    assert _r4_failed(gate, out, rp)


@pytest.mark.parametrize("bad", ["packet", "cases", "kind", "min_items", "missing_case", "weaker_all", "exact_dropped", "ge3_gt_all", "garbage"])
def test_r4_amended_unbound_or_malformed_fails(gate, tmp_path, monkeypatch, bad):
    neigh = _exact_neigh()
    out, rp, cs, ps = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    k = neigh[13]["case_sha256"]
    if bad == "packet": _rowsize(out, neigh, "0" * 64, cs)
    elif bad == "cases": _rowsize(out, neigh, ps, "0" * 64)
    elif bad == "kind": _rowsize(out, neigh, ps, cs, kind="X")
    elif bad == "min_items": _rowsize(out, neigh, ps, cs, min_items=2)
    elif bad == "missing_case": _rowsize(out, neigh[:-1], ps, cs)
    elif bad == "weaker_all": _rowsize(out, neigh, ps, cs, {neigh[0]["case_sha256"]: {"all_rows_max_jaccard": 0.0, "ge3_max_jaccard": 0.0}})
    elif bad == "exact_dropped": _rowsize(out, neigh, ps, cs, {k: {"all_rows_exact": False}})
    elif bad == "ge3_gt_all": _rowsize(out, neigh, ps, cs, {neigh[0]["case_sha256"]: {"ge3_max_jaccard": 0.8}})
    else: (out / "R4_ROWSIZE.json").write_text("{not json")
    assert _r4_failed(gate, out, rp)


def test_r4_supplement_tamper_breaks_require_gate(gate, tmp_path, monkeypatch):
    neigh = _exact_neigh()
    out, rp, cs, ps = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    _ledger_record(cs)
    _rowsize(out, neigh, ps, cs)
    fh = neigh[13]["family_hash"]
    revs = [{"family_hash": fh, "reviewer": who, "verdict": "distinct"} for who in ("oliver", "sonnet")]
    rp.write_text(json.dumps({"packet_sha256": ps, "reviews": revs}, sort_keys=True))
    assert gate.run_gate(str(out), str(rp)) == 0
    assert gate.require_gate(str(out))
    rec = json.loads((out / "H1RENDER_GATE_PASS").read_text().splitlines()[1])
    assert rec["r4_rowsize_sha256"] == hashlib.sha256((out / "R4_ROWSIZE.json").read_bytes()).hexdigest()
    _rowsize(out, neigh, ps, cs, {neigh[0]["case_sha256"]: {"ge3_max_jaccard": 0.05}})
    assert not gate.require_gate(str(out))


def test_rowsize_case_record_counts_only_ge3():
    spec = importlib.util.spec_from_file_location("r4rs", ROOT / "src" / "h1render" / "h1render_r4_rowsize.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    tsets = [{"a", "b"}, {"c", "d", "e", "f"}]
    inv = {}
    for i, s in enumerate(tsets):
        for x in s: inv.setdefault(x, []).append(i)
    case = {"sha256": "h", "group": "fdc|transaction", "surface": "transaction", "source_type": "fdc",
            "rows": [["a", "b"], ["c", "d", "e"], ["x", "y", "z"]]}
    r = m.case_record(case, tsets, inv, [], {}, [], {}, str)
    assert r["all_rows_exact"] and r["all_rows_max_jaccard"] == 1.0
    assert not r["ge3_exact"] and r["ge3_max_jaccard"] == 0.75 and r["n_rows_ge3"] == 2 and r["n_rows_le2"] == 1
    acase = {"sha256": "h2", "group": "fdc|attribute", "surface": "attribute", "source_type": "fdc",
             "table": [{"k1": "v1", "k2": "v2", "k3": None}, {"k1": "v1", "k2": "v2", "k3": "v3"}]}
    tattr = [{"k1": "v1", "k2": "v2", "k3": None}]
    r2 = m.case_record(acase, [], {}, tattr, {("k1", "v1"): [0], ("k2", "v2"): [0]}, [], {}, str)
    assert r2["all_rows_exact"] and not r2["ge3_exact"] and r2["ge3_max_jaccard"] == round(2 / 3, 4)


_D50_DROP = "e9489eb472ad4ad59a44730d30f23d67212bf68942bc25d5e1ff73a7fe3ef145"
_D50_FH = "71e373fcd5568ff5"


def _ov_entry(**kw):
    e = {
        "family_hash": _D50_FH, "reviewer": "sonnet", "verdict": "unsure",
        "basis_train_drop_sha256": _D50_DROP,
        "oliver_ruling_override": {"ruling_ref": "D011-50§12:t119s1139", "accept": True, "basis_train_drop_sha256": _D50_DROP},
    }
    e.update(kw)
    return e


def _ov_eval(gate, tmp_path, monkeypatch, entry):
    neigh = _build_neighbour_review({"0" * 16: 0.6, "0" * 15 + "1": 0.6})
    ren = {"0" * 16: _D50_FH, "0" * 15 + "1": "8d008400450bd160"}
    for e in neigh:
        e["family_hash"] = ren.get(e["family_hash"], e["family_hash"])
    out, reviews_path, cases_sha, packet_sha = _write_fixture(tmp_path, monkeypatch, neighbour=neigh)
    reviews = {"packet_sha256": packet_sha, "reviews": [
        {"family_hash": _D50_FH, "reviewer": "oliver", "verdict": "distinct"},
        {"family_hash": "8d008400450bd160", "reviewer": "oliver", "verdict": "distinct"},
        {"family_hash": "8d008400450bd160", "reviewer": "sonnet", "verdict": "distinct"}, entry]}
    reviews_path.write_text(json.dumps(reviews, sort_keys=True))
    _ledger_record(cases_sha)
    return gate.evaluate(str(out), str(reviews_path))


def test_r6_oliver_override_accepted_and_reported(gate, tmp_path, monkeypatch):
    passed, failed, ctx = _ov_eval(gate, tmp_path, monkeypatch, _ov_entry())
    assert not failed, failed
    assert passed
    assert ctx["oliver_ruling_overrides"] == [_D50_FH]


@pytest.mark.parametrize("bad", [
    {"oliver_ruling_override": None},
    {"oliver_ruling_override": {"ruling_ref": "other", "accept": True, "basis_train_drop_sha256": _D50_DROP}},
    {"oliver_ruling_override": {"ruling_ref": "D011-50§12:t119s1139", "accept": True, "basis_train_drop_sha256": "0" * 64}},
    {"oliver_ruling_override": {"ruling_ref": "D011-50§12:t119s1139", "basis_train_drop_sha256": _D50_DROP}},
    {"basis_train_drop_sha256": "0" * 64},
    {"family_hash": "8d008400450bd160"},
    {"verdict": "near_duplicate"},
])
def test_r6_oliver_override_strict(gate, tmp_path, monkeypatch, bad):
    passed, failed, _ = _ov_eval(gate, tmp_path, monkeypatch, _ov_entry(**bad))
    assert not passed and "R6" in failed


def test_r6_override_on_distinct_is_malformed(gate, tmp_path, monkeypatch):
    passed, failed, _ = _ov_eval(gate, tmp_path, monkeypatch, _ov_entry(verdict="distinct"))
    assert not passed and "R6" in failed
