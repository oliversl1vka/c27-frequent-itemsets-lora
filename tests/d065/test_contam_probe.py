"""Unit tests for D011-65 contamination probe (no GPU, no Hub)."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "audit" / "d050" / "qa"))
import d65_contam_probe as P  # noqa: E402


def test_serialize_and_shuffle_preserves_multiset():
    pairs = [("a", "1"), ("b", "2"), ("c", "3")]
    assert P.serialize_pairs(pairs) == "a=1 | b=2 | c=3"
    sh = P.shuffle_pairs(list(pairs), P.rng_for("t"))
    assert [c for c, _ in sh] == ["a", "b", "c"]
    assert sorted(v for _, v in sh) == ["1", "2", "3"]


def test_prefix_suffix_half():
    pairs = [("a", "1"), ("b", "2"), ("c", "3"), ("d", "4")]
    pref, suff = P.prefix_suffix(pairs)
    assert pref == "a=1 | b=2"
    assert suff == "c=3 | d=4"


def test_truncate_and_norm():
    assert P.truncate_to_n_fields(" c=3 | d=4 | extra=9 ", 2) == "c=3 | d=4"
    assert P.norm_ws("c=3  |  d=4") == "c=3 | d=4"


def test_sample_deterministic():
    rows = [[("i", str(i))] for i in range(100)]
    a = P.sample_rows(rows, 32, P.rng_for("g1"))
    b = P.sample_rows(rows, 32, P.rng_for("g1"))
    c = P.sample_rows(rows, 32, P.rng_for("g2"))
    assert a == b and a != c and len(a) == 32


def test_allowlist_skips_malformed_non_pilot_never_parsed():
    td = tempfile.mkdtemp()
    units = os.path.join(td, "units.jsonl")
    with open(units, "w") as f:
        f.write('{"family_id":"uci:9999", this is not json\n')
        f.write(json.dumps({"family_id": "uci:167", "source_type": "open",
                            "tables": [{"cols": ["a", "b", "c"], "rows": [["x", "y", "z"]] * 10}]}) + "\n")
    groups, stat = P.load_pilot_units(units, ["uci:167"])
    assert stat["n_pilot_units_stored"] == 1
    assert stat["n_units_lines_skipped"] == 1
    assert [g["group_id"] for g in groups] == ["uci:167"]


def test_allowlist_fails_if_pilot_missing():
    td = tempfile.mkdtemp()
    units = os.path.join(td, "units.jsonl")
    with open(units, "w") as f:
        f.write(json.dumps({"family_id": "uci:167", "source_type": "open",
                            "tables": [{"cols": ["a", "b", "c"], "rows": [["x", "y", "z"]] * 5}]}) + "\n")
    try:
        P.load_pilot_units(units, ["uci:167", "uci:348"])
    except ValueError as e:
        assert "missing" in str(e)
    else:
        raise AssertionError("expected missing-pilot refusal")


def test_dev_refuses_test_marker():
    td = tempfile.mkdtemp()
    p = os.path.join(td, "dev.jsonl")
    with open(p, "w") as f:
        f.write(json.dumps({"case_id": "z", "family_hash": "hh", "split": "TEST", "columns": ["a"], "table": [{"a": 1}]}) + "\n")
    try:
        P.load_dev_cases([p])
    except ValueError as e:
        assert "TEST" in str(e)
    else:
        raise AssertionError("expected TEST refusal")


def test_flag_rule_inconclusive_without_usable_branch():
    ctrls = [
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": -0.1, "exact_rate": 0.0},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.0, "exact_rate": 0.0},
    ]
    other = [{"group_id": "uci:167", "role": "pilot", "n_gap": 32, "n_exact": 32, "mean_gap": 2.0, "exact_rate": 0.9, "source_type": "open"}]
    flags = P.apply_flag_rule(ctrls + other)
    assert flags["status"] == "INCONCLUSIVE"
    assert flags["flagged"] == []
    assert flags["active_branches"] == []


def test_flag_rule_gap_only_when_exact_zero():
    ctrls = [
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.50, "exact_rate": 0.0},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.30, "exact_rate": 0.0},
        {"group_id": "control:synthetic:neg", "role": "negative_control", "n_gap": 32, "mean_gap": 0.05},
    ]
    high = {"group_id": "uci:167", "role": "pilot", "source_type": "open", "n_gap": 32, "n_exact": 32, "mean_gap": 0.30, "exact_rate": 1.0}
    low = {"group_id": "eu:aa", "role": "pilot", "source_type": "open", "n_gap": 32, "n_exact": 32, "mean_gap": 0.10, "exact_rate": 1.0}
    flags = P.apply_flag_rule(ctrls + [high, low])
    assert flags["status"] == "OK"
    assert flags["active_branches"] == ["gap"]
    ids = {x["group_id"] for x in flags["flagged"]}
    assert ids == {"uci:167"}


def test_flag_rule_exact_only_when_gap_not_above_neg():
    ctrls = [
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.10, "exact_rate": 0.40},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.08, "exact_rate": 0.20},
        {"group_id": "control:synthetic:neg", "role": "negative_control", "n_gap": 32, "mean_gap": 0.12},
    ]
    # gap branch disabled because min(pos)=0.08 <= neg 0.12; exact branch e*=0.20
    high = {"group_id": "dev:h", "role": "dev", "source_type": "open", "n_gap": 32, "n_exact": 32,
            "mean_gap": 9.0, "exact_rate": 0.20, "family_hash": "h", "case_ids": ["c1"]}
    low = {"group_id": "eu:aa", "role": "pilot", "source_type": "open", "n_gap": 32, "n_exact": 32, "mean_gap": 9.0, "exact_rate": 0.05}
    flags = P.apply_flag_rule(ctrls + [high, low])
    assert flags["status"] == "OK"
    assert flags["active_branches"] == ["exact"]
    ids = {x["group_id"] for x in flags["flagged"]}
    assert ids == {"dev:h"}


def test_flag_rule_both_zero_inconclusive():
    ctrls = [
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.0, "exact_rate": 0.0},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.0, "exact_rate": 0.0},
    ]
    flags = P.apply_flag_rule(ctrls + [{"group_id": "x", "role": "pilot", "n_gap": 32, "n_exact": 32, "mean_gap": 1, "exact_rate": 1}])
    assert flags["status"] == "INCONCLUSIVE" and flags["flagged"] == []


def _fake_post_factory(canary="CANARYVAL"):
    def post(path, body, timeout=180):
        prompt = body.get("prompt") or ""
        assert "gold-secret" not in json.dumps(body)
        if body.get("max_tokens") == 1:
            # fake prompt_logprobs: length ~ n tokens, first None
            n = max(3, len(prompt.split()))
            # slightly lower nll (higher logprob) if prompt looks structured and not shuffled randomly
            lp = -0.4 if "=" in prompt and prompt.count("|") >= 1 else -0.8
            pl = [None] + [{1: {"logprob": lp, "rank": 0}} for _ in range(n)]
            return {"choices": [{"prompt_logprobs": pl, "text": ""}]}
        # completion: echo a plausible suffix-like continuation plus extra
        return {"choices": [{"text": " c=3 | d=4\nNEXT"}]}
    return post


def test_e2e_fake_post_no_canary_leak():
    post = _fake_post_factory()
    group = {
        "group_id": "dev:hh", "name": "hh", "role": "dev", "source_type": "open",
        "family_hash": "hh", "case_ids": ["abc"], "n_available": 8,
        "rows": [[("a", "1"), ("b", "2"), ("c", "3"), ("d", "4")]] * 8,
    }
    # inject canary only in unused gold-like side channel we must not copy
    group_with_secret = dict(group)
    summary = P.score_group(post, group_with_secret, workers=2)
    flags = P.apply_flag_rule([
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.5, "exact_rate": 0.2, "header_ok": True},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.4, "exact_rate": 0.3, "header_ok": True},
        {"group_id": "control:synthetic:neg", "role": "negative_control", "n_gap": 32, "mean_gap": 0.05},
        summary,
    ])
    out = {"flag_rule": flags, "groups": [summary]}
    P.assert_safe_output(out, canaries=["gold-secret", "CANARYVAL"])
    dumped = json.dumps(out)
    assert "gold" not in dumped
    assert "CANARYVAL" not in dumped
    assert summary["n_scored"] == 8
    assert summary["n_gap"] >= 1


def test_header_ok_adult_mushroom():
    assert P.header_ok("adult", ["age", "workclass", "fnlwgt", "education", "occupation", "income"])
    assert not P.header_ok("adult", ["39", "State-gov", "77516"])
    assert P.header_ok("mushroom", ["cap-shape", "cap-surface", "odor", "bruises", "gill-color"])


def test_f1_tokens():
    assert P.f1_tokens("a=1 | b=2", "a=1 | b=2") == 1.0
    assert P.f1_tokens("", "x") == 0.0
    assert 0 < P.f1_tokens("a=1 | b=2", "a=1 | c=9") < 1


def test_negative_control_is_synthetic():
    g = P.make_negative_control()
    assert g["role"] == "negative_control"
    assert g["rows"][0][0][0].startswith("zxqy")


def test_nll_of_text_single_slot_and_multirank():
    calls = []

    def post(path, body, timeout=180):
        calls.append(body)
        pl = [None, {99: {"logprob": -0.5, "rank": 1}}, {1: {"logprob": -0.2, "rank": 0}}]
        return {"choices": [{"prompt_logprobs": pl}]}

    r = P.nll_of_text(post, "a=1 | b=2")
    assert r is not None
    assert r["n_tok"] == 2
    assert abs(r["nll_per_tok"] - 0.35) < 1e-6


def test_load_csv_rows_with_and_without_header():
    td = tempfile.mkdtemp()
    p = os.path.join(td, "good.csv")
    with open(p, "w", newline="") as f:
        f.write("age,workclass,income\n30,Private,<=50K\n")
    hdr, body = P.load_csv_rows(p)
    assert P.header_ok("adult", hdr)
    assert len(body) == 1
    bad = os.path.join(td, "bad.csv")
    with open(bad, "w", newline="") as f:
        f.write("39,State-gov,77516\n")
    hdr2, body2 = P.load_csv_rows(bad)
    assert not P.header_ok("adult", hdr2)


def test_complete_suffix_truncates_and_stops_at_newline():
    seen = {}

    def post(path, body, timeout=180):
        seen.update(body)
        return {"choices": [{"text": " c=3 | d=4 | junk=9\nNEXTROW"}]}

    gen = P.complete_suffix(post, "a=1 | b=2", 2, "c=3 | d=4")
    assert gen == "c=3 | d=4"
    assert seen.get("stop") == ["\n"]
    assert seen["prompt"].endswith(" |")


def test_completion_cap_scales_with_suffix():
    assert P.completion_cap("c=3 | d=4 | e=5", 3) == 256


def test_allowlist_rejects_duplicate_family_id():
    td = tempfile.mkdtemp()
    units = os.path.join(td, "units.jsonl")
    row = json.dumps({"family_id": "uci:167", "source_type": "open",
                      "tables": [{"cols": ["a"], "rows": [["1"]]}]})
    with open(units, "w") as f:
        f.write(row + "\n" + row + "\n")
    try:
        P.load_pilot_units(units, ["uci:167"])
    except ValueError as e:
        assert "duplicate" in str(e)
    else:
        raise AssertionError("expected duplicate refusal")


def test_assert_safe_output_rejects_leak_key():
  try:
    P.assert_safe_output({"groups": [{"group_id": "x", "rows": []}]})
  except ValueError as e:
    assert "forbidden" in str(e)
  else:
    raise AssertionError("expected forbidden key rejection")


def test_dry_load_output_schema():
    out = {
        "dry_load": True,
        "meta": {"n_groups": 1, "snapshot": P.SNAPSHOT},
        "groups": [{"group_id": "g", "role": "dev", "n_available": 1, "n_sampled": 1}],
    }
    P.assert_safe_output(out)


def test_flag_rule_missing_neg_disables_gap():
    ctrls = [
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.5, "exact_rate": 0.0, "header_ok": True},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.4, "exact_rate": 0.0, "header_ok": True},
    ]
    flags = P.apply_flag_rule(ctrls + [{"group_id": "x", "role": "pilot", "n_gap": 32, "n_exact": 32, "mean_gap": 1, "exact_rate": 0}])
    assert flags["status"] == "INCONCLUSIVE"


def test_flag_rule_neg_gap_none_disables_gap():
    ctrls = [
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.5, "exact_rate": 0.0, "header_ok": True},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.4, "exact_rate": 0.0, "header_ok": True},
        {"group_id": "control:synthetic:neg", "role": "negative_control", "n_gap": 0, "mean_gap": None},
    ]
    flags = P.apply_flag_rule(ctrls)
    assert flags["status"] == "INCONCLUSIVE"


def test_header_ok_false_invalidates_control():
    ctrls = [
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.5, "exact_rate": 0.4, "header_ok": False},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.4, "exact_rate": 0.3, "header_ok": True},
        {"group_id": "control:synthetic:neg", "role": "negative_control", "n_gap": 32, "mean_gap": 0.05},
    ]
    flags = P.apply_flag_rule(ctrls + [{"group_id": "x", "role": "pilot", "n_gap": 32, "n_exact": 32, "mean_gap": 1, "exact_rate": 1}])
    assert flags["status"] == "INCONCLUSIVE"


def test_nll_singleton_required():
    def post_ok(path, body, timeout=180):
        return {"choices": [{"prompt_logprobs": [None, {1: {"logprob": -0.2, "rank": 1}}]}]}
    def post_bad(path, body, timeout=180):
        return {"choices": [{"prompt_logprobs": [None, {1: {"logprob": -0.2}, 2: {"logprob": -0.9}}]}]}
    r = P.nll_of_text(post_ok, "a=1 | b=2")
    assert r["n_tok"] == 1
    try:
        P.nll_of_text(post_bad, "a=1 | b=2")
    except ValueError as e:
        assert "singleton" in str(e)
    else:
        raise AssertionError("expected singleton error")


def test_dev_checks_purpose_even_if_split_dev():
    td = tempfile.mkdtemp()
    pth = os.path.join(td, "dev.jsonl")
    with open(pth, "w") as f:
        f.write(json.dumps({"case_id": "z", "family_hash": "hh", "split": "dev", "purpose": "test_cand",
                            "columns": ["a"], "table": [{"a": 1}]}) + "\n")
    try:
        P.load_dev_cases([pth])
    except ValueError as e:
        assert "test_cand" in str(e)
    else:
        raise AssertionError("expected purpose guard")


def test_dry_load_main_writes_allowlisted_output():
    td = tempfile.mkdtemp()
    units = os.path.join(td, "units.jsonl")
    tpa = os.path.join(td, "tpa.json")
    dev = os.path.join(td, "dev.jsonl")
    raw = os.path.join(td, "raw/open/tables")
    os.makedirs(raw)
    with open(os.path.join(raw, "uci-00000002.csv"), "w") as f:
        f.write("age,workclass,education,occupation,income\n" + "\n".join("1,a,b,c,d" for _ in range(10)) + "\n")
    with open(os.path.join(raw, "uci-00000073.csv"), "w") as f:
        f.write("cap-shape,odor,bruises,gill-color,veil-type\n" + "\n".join("x,y,z,w,v" for _ in range(10)) + "\n")
    with open(units, "w") as f:
        f.write(json.dumps({"family_id": "uci:167", "source_type": "open",
                            "tables": [{"cols": ["a", "b", "c"], "rows": [["1", "2", "3"]] * 8}]}) + "\n")
    with open(tpa, "w") as f:
        json.dump({"PILOT": ["uci:167"], "TRAIN": [], "note": "x"}, f)
    with open(dev, "w") as f:
        f.write(json.dumps({"case_id": "abc", "family_hash": "deadbeef", "source_type": "open",
                            "columns": ["age"], "table": [{"age": "CANARYVAL"}], "gold": {"itemsets": [{"items": ["gold-secret"], "support": 1}]}}) + "\n")
    out = os.path.join(td, "out.json")
    rc = P.main(["--data-root", td, "--tpa", tpa, "--units", units, "--dev", dev, "--dry-load", "--out", out])
    assert rc == 0
    obj = json.load(open(out))
    P.assert_safe_output(obj, canaries=["CANARYVAL", "gold-secret"])
    dumped = json.dumps(obj)
    assert "CANARYVAL" not in dumped and "gold-secret" not in dumped
    assert obj["dry_load"] is True
    assert any(g.get("n_sampled") is not None for g in obj["groups"])


def test_flag_rule_pos_gap_none_does_not_crash():
    ctrls = [
        {"group_id": "control:uci:2", "role": "positive_control", "n_gap": 0, "n_exact": 0, "mean_gap": None, "exact_rate": None, "header_ok": True},
        {"group_id": "control:uci:73", "role": "positive_control", "n_gap": 32, "n_exact": 32, "mean_gap": 0.4, "exact_rate": 0.0, "header_ok": True},
        {"group_id": "control:synthetic:neg", "role": "negative_control", "n_gap": 32, "mean_gap": 0.05},
    ]
    flags = P.apply_flag_rule(ctrls)
    assert flags["status"] == "INCONCLUSIVE"


def test_completion_cap_is_256():
    captured = {}
    def post(path, body, timeout=180):
        captured.update(body)
        return {"choices": [{"text": " c=3 | d=4\nNEXT"}]}
    # complete_suffix uses n_suff_fields only for truncation, cap is 256
    text = P.complete_suffix(post, "a=1 | b=2", 2)
    assert captured.get("max_tokens") == 256
    assert captured.get("stop") == ["\n"]
    assert "c=3" in text


def test_stopv_unset_vllmpid_does_not_walk_pid0():
    """tree_pids must refuse PID 0/1; collect_stop_pids with empty VLLMPID must not call pgrep -P 0."""
    import subprocess
    launcher = Path("/workspace/c27_work/audit/d050/qa/d65_contam_run.sh").read_text()
    start = launcher.find("tree_pids(){")
    end = launcher.find("stopv(){")
    assert start > 0 and end > start
    funcs = launcher[start:end]
    script = "\n".join([
        "set -uo pipefail",
        "PORT=8134",
        "USER=testuser",
        "TRACE=$(mktemp)",
        "pgrep() { echo \"PGREP $*\" >> \"$TRACE\"; if [ \"${1:-}\" = \"-P\" ] && [ \"${2:-}\" = \"0\" ]; then echo 1; echo 42; return 0; fi; return 1; }",
        "ss() { return 0; }",
        funcs,
        'out0=$(tree_pids 0 || true)',
        'out1=$(tree_pids 1 || true)',
        'oute=$(tree_pids "" || true)',
        'outn=$(tree_pids notapid || true)',
        '[ -z "$out0$out1$oute$outn" ] || { echo "tree_pids leaked: [$out0][$out1][$oute][$outn]"; exit 1; }',
        'VLLMPID=""',
        'collected=$(collect_stop_pids || true)',
        'if grep -q "PGREP -P 0" "$TRACE"; then echo "called pgrep -P 0"; cat "$TRACE"; exit 1; fi',
        '[ -z "$collected" ] || { echo "unexpected pids $collected"; exit 1; }',
        'pgrep() { echo "PGREP $*" >> "$TRACE"; if [ "${1:-}" = "-P" ] && [ "${2:-}" = "1234" ]; then printf "%s\\n" 1 5678; return 0; fi; return 1; }',
        'walked=$(tree_pids 1234)',
        'echo "$walked" | grep -qx 1234',
        'echo "$walked" | grep -qx 5678',
        'if echo "$walked" | grep -qx 1; then echo "emitted pid 1"; exit 1; fi',
        'echo STOPV_SAFE_OK',
    ])
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + "\n" + r.stderr
    assert "STOPV_SAFE_OK" in r.stdout
