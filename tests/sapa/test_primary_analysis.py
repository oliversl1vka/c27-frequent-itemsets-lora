import json, os, sys, random
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src", "sapa"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
import primary_analysis as A
import cell_weights as W
import floor_ceiling as F
import null_simulation as N


def _ans(itemsets):
    return json.dumps({"itemsets": itemsets})


def test_exact_all_match_and_failures():
    gold = _ans([{"items": ["b", "a"], "support": 3}, {"items": ["c"], "support": 4}])
    ok = _ans([{"items": ["a", "b"], "support": 3}, {"items": ["c"], "support": 4}])
    assert A.exact_all(ok, gold) is True
    assert A.exact_all(None, gold) is False
    assert A.exact_all("", gold) is False
    assert A.exact_all("not json", gold) is False
    # extra text around JSON still parses (same as base_eval)
    wrapped = "thinking...\n" + ok + "\n"
    assert A.exact_all(wrapped, gold) is True
    wrong = _ans([{"items": ["a", "b"], "support": 3}])
    assert A.exact_all(wrong, gold) is False
    # support type: int vs the stored int
    gold2 = {"itemsets": [{"items": ["x"], "support": 3}]}
    assert A.exact_all(_ans([{"items": ["x"], "support": 3}]), gold2) is True


def test_parse_answer_matches_base_eval():
    from pstack.base_eval import parse_answer as be_parse
    samples = [
        "",
        "nope",
        '{"itemsets":[{"items":["z","a"],"support":3}]}',
        "pre {\"itemsets\":[{\"items\":[\"q\"],\"support\":5}]} post",
        '{"itemsets":[{"items":["a"],"support":"bad"}]}',
        '{"itemsets":[]}',
        '{"itemsets":[{"items":["a"],"support":3}]} trailing }',
        '{"itemsets":[{"items":["a"],"support":3.0}]}',
    ]
    for s in samples:
        assert A.parse_answer(s) == be_parse(s)


def test_case_mean_missing_is_zero():
    assert A.draw_successes_to_case_mean([]) == 0.0
    assert A.draw_successes_to_case_mean([1, 0, 1]) == 2 / 3


def test_weighted_mean():
    assert abs(A.weighted_mean([0, 1], [1, 1]) - 0.5) < 1e-12
    assert abs(A.weighted_mean([0, 1], [0, 1]) - 1.0) < 1e-12
    try:
        A.weighted_mean([], None)
        assert False
    except ValueError:
        pass


def test_sign_flip_all_positive_small_p():
    diffs = [0.5] * 40
    p, obs = A.sign_flip_pvalue(diffs, B=2000, seed=0)
    assert obs == 0.5
    assert p < 0.01


def test_sign_flip_all_zero_p_is_one():
    p, obs = A.sign_flip_pvalue([0.0] * 20, B=500, seed=0)
    assert obs == 0.0
    assert p == 1.0


def test_sign_flip_reproducible():
    d = [0.2, -0.1, 0.3, 0.0, 0.4, -0.2] * 10
    p1, o1 = A.sign_flip_pvalue(d, B=1000, seed=0)
    p2, o2 = A.sign_flip_pvalue(d, B=1000, seed=0)
    p3, o3 = A.sign_flip_pvalue(d, B=1000, seed=1)
    assert (p1, o1) == (p2, o2)
    assert o1 == o3
    # Different seeds need not change p when it is already at the (b+1)/(B+1) floor.
    assert random.Random(0).getrandbits(32) != random.Random(1).getrandbits(32)


def test_holm_two_tests():
    h = A.holm({"H1": 0.01, "H2": 0.04})
    assert h["reject"]["H1"] is True  # 0.01 <= 0.025
    assert h["reject"]["H2"] is True  # 0.04 <= 0.05
    h2 = A.holm({"H1": 0.03, "H2": 0.04})
    # smaller p is 0.03 > 0.025 → stop; neither rejected
    assert h2["reject"]["H1"] is False
    assert h2["reject"]["H2"] is False
    h3 = A.holm({"H1": 0.01, "H2": 0.049})
    assert h3["reject"]["H1"] is True
    assert h3["reject"]["H2"] is True
    h4 = A.holm({"H1": 0.01, "H2": 0.06})
    assert h4["reject"]["H1"] is True
    assert h4["reject"]["H2"] is False


def test_contrast_and_confirmatory_direction():
    n = 30
    high = [1.0] * n
    low = [0.0] * n
    mid = [0.5] * n
    ids = [str(i) for i in range(n)]
    out = A.confirmatory_h1_h2(high, low, high, mid, B=2000, n_boot=300,
                               h1_high_ids=ids, h1_low_ids=ids, h2_t_ids=ids, h2_base_ids=ids)
    assert out["H1"]["estimate"] == 1.0
    assert out["H1"]["p"] < 0.01
    assert out["H2"]["estimate"] == 0.5
    assert out["holm"]["reject"]["H1"] is True
    assert out["H2"]["ci95"]["lo"] > 0
    # H2 wording path
    text = A.wording("H2", out["H2"], out["holm"]["reject"]["H2"])
    assert "H2" in text


def test_tost_inside_sesoi():
    # tiny noise around 0 should be equivalent at SESOI
    diffs_a = [0.001] * 40
    diffs_b = [0.0] * 40
    c = A.contrast(diffs_a, diffs_b, B=500, n_boot=400)
    assert c["equivalent_at_sesoi"] is True
    assert abs(c["estimate"] - 0.001) < 1e-12


def test_cell_weights_sum_and_match_sampler():
    T = W.planned_targets()
    assert sum(T.values()) == 1000
    # Check remainder rule: per source totals
    for s, q in (("dsld", 300), ("fdc", 300), ("open", 400)):
        assert sum(n for (a, _, _), n in T.items() if a == s) == q
    wt = W.planned_weights()
    assert abs(sum(wt.values()) - 1.0) < 1e-12
    assert W.gold_bin(0) == "zero"
    assert W.gold_bin(1) == "1-10"
    assert W.gold_bin(10) == "1-10"
    assert W.gold_bin(11) == "11-30"
    assert W.gold_bin(31) == "31-60"
    assert W.gold_bin(61) == "over"


def test_case_weights_renorm_and_collapse():
    # 25 cases in one well-filled cell, 5 in a small 31-60 cell of same source/surface → collapse
    cells = [("dsld", "transaction", "1-10")] * 25 + [("dsld", "transaction", "31-60")] * 5
    wts, rep = W.case_weights(cells, min_n=20, collapse=True)
    assert abs(sum(wts) - 1.0) < 1e-12
    assert any(s["from"] == ["dsld", "transaction", "31-60"] for s in rep["collapse_steps"])
    # equal weights helper
    eq = W.equal_weights(10)
    assert abs(sum(eq) - 1.0) < 1e-12


def test_pool_zero_single_cell():
    cells = [("dsld", "transaction", "zero")] * 10 + [("fdc", "attribute", "zero")] * 10 + [("open", "attribute", "1-10")] * 25
    wts, rep = W.case_weights(cells, min_n=20, collapse=True, pool_zero=True)
    assert abs(sum(wts) - 1.0) < 1e-12
    assert rep["mode"] == "planned"


def test_floor_ceiling_triggers():
    floor = {r: 0.01 for r in F.RUNGS}
    assert F.classify_branch(floor)["branch"] == "floor"
    mid = {8192: 0.62, 16384: 0.68, 32768: 0.72, 65536: 0.67, 131072: 0.69}
    assert F.classify_branch(mid)["branch"] == "midrange"
    ceil = {8192: 0.80, 16384: 0.86, 32768: 0.90, 65536: 0.91, 131072: 0.92}
    assert F.classify_branch(ceil)["branch"] == "ceiling"
    # incomplete
    assert F.classify_branch({8192: 0.5})["branch"] == "incomplete"


def test_token_efficiency_selects_smallest_reaching_budget():
    n = 40
    base = [1.0] * n
    # T at 8192 worse; T at 16384 matches base
    t = {
        8192: [0.0] * n,
        16384: [1.0] * n,
        32768: [1.0] * n,
    }
    out = F.token_efficiency(t, base, bstar=32768, n_boot=400, boot_seed=0)
    assert out["selected_efficiency_budget"] == 16384
    assert out["reaches_any_lower_budget"] is True


def test_null_sim_smoke_under_null():
    out = N.simulate_type_I(n=24, n_draws=3, n_sim=30, B=300, seed=0, p=0.6)
    assert out["n"] == 24
    assert out["n_draws"] == 3
    # Under the null, family-wise rejection should not be near 1
    assert out["family_wise_rejection_rate"] <= 0.4
    assert 0 <= out["mean_p_H1"] <= 1


def test_collapse_order_deterministic():
    """Insertion order must not change which cells merge (predeclared bin order)."""
    # 11-30 has 18, 31-60 has 5: sequential 31-60 first → 11-30 becomes 23 (keeps 11-30).
    a = [("dsld", "transaction", "11-30")] * 18 + [("dsld", "transaction", "31-60")] * 5
    b = list(reversed(a))
    w1, r1 = W.case_weights(a, min_n=20, collapse=True)
    w2, r2 = W.case_weights(b, min_n=20, collapse=True)
    assert r1["collapse_steps"] == r2["collapse_steps"]
    steps = r1["collapse_steps"]
    assert any(s["from"] == ["dsld", "transaction", "31-60"] and s["to"] == ["dsld", "transaction", "11-30"] and s["n_moved"] == 5 for s in steps)
    # After that merge, 11-30 has 23 >= 20, so it stays (does not cascade to 1-10).
    assert not any(s["from"] == ["dsld", "transaction", "11-30"] for s in steps)


def test_sign_flip_single_obs_tie_rate():
    """n=1, diff=1: half the flips tie T_obs (counted) so p is about 1/2."""
    p, obs = A.sign_flip_pvalue([1.0], B=2000, seed=0)
    assert obs == 1.0
    assert 0.45 < p < 0.55


def test_sign_flip_golden_seed0():
    diffs = [0.5, -0.25, 0.0, 0.25, 0.5, -0.5, 0.25, 0.0]
    p, obs = A.sign_flip_pvalue(diffs, B=1000, seed=0)
    assert obs == 0.09375
    assert p == 0.33266733266733267  # (b+1)/(1000+1) pinned for CPython 3 getrandbits; seed 0
    import sys
    assert sys.version_info[0] == 3


def test_planned_targets_match_sampler():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
    from sampler.sampler import targets
    q = {"dsld": 300, "fdc": 300, "open": 400}
    assert W.planned_targets(q) == targets(q)


def test_unplanned_cell_raises():
    cells = [("not-a-source", "attribute", "1-10")] * 25
    try:
        W.case_weights(cells)
        assert False
    except W.UnplannedCellError:
        pass


def test_empty_planned_cell_merges_mass():
    # Only 1-10 observed (25 cases). Empty 31-60/11-30/zero should merge into 1-10, not be dropped first.
    cells = [("dsld", "transaction", "1-10")] * 25
    wts, rep = W.case_weights(cells, min_n=20, collapse=True)
    assert abs(sum(wts) - 1.0) < 1e-12
    assert any(s["to"] == ["dsld", "transaction", "1-10"] for s in rep["collapse_steps"])


def test_refuse_test_path():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "audit", "d050", "sapa"))
    import dev_dryrun as D
    try:
        D.refuse_test_path("/tmp/test_eval/cases.jsonl", "cases")
        assert False
    except SystemExit as e:
        assert "REFUSE" in str(e)
    try:
        D.refuse_test_path("/tmp/other/cases.jsonl", "cases")
        assert False
    except SystemExit as e:
        assert "known DEV/P1" in str(e)


def test_contrast_rejects_misaligned_ids():
    try:
        A.contrast([1.0], [0.0], ids_a=["aaa"], ids_b=["bbb"])
        assert False
    except ValueError as e:
        assert "differ" in str(e)


def test_bootstrap_sorted_groups_order_independent():
    # Heterogeneous values inside each cell so iteration order would matter if unsorted.
    vals = [0.0, 0.2, 1.0, 0.8]
    w = [0.25] * 4
    cells_a = ["z", "z", "a", "a"]
    order = [2, 0, 3, 1]
    vals_b = [vals[i] for i in order]
    w_b = [w[i] for i in order]
    cells_b = [cells_a[i] for i in order]
    c1 = A.cluster_bootstrap_ci(vals, w, cells=cells_a, n_boot=400, seed=0)
    c2 = A.cluster_bootstrap_ci(vals_b, w_b, cells=cells_b, n_boot=400, seed=0)
    assert c1["point"] == c2["point"]
    assert c1["lo"] == c2["lo"] and c1["hi"] == c2["hi"]


def test_token_efficiency_incomplete_when_rung_missing():
    n = 20
    out = F.token_efficiency({8192: [1.0]*n}, [1.0]*n, bstar=32768, n_boot=50)
    assert out["status"] == "incomplete"
    assert 16384 in out["missing_budgets"]


def test_floor_ceiling_exact_thresholds():
    just_floor = {r: 0.049999 for r in F.RUNGS}
    assert F.classify_branch(just_floor)["branch"] == "floor"
    just_above = {r: 0.05 for r in F.RUNGS}
    just_above[32768] = 0.05
    assert F.classify_branch(just_above)["branch"] != "floor"
    ceil = {r: 0.5 for r in F.RUNGS}; ceil[32768] = 0.8500001
    assert F.classify_branch(ceil)["branch"] == "ceiling"
    not_ceil = {r: 0.5 for r in F.RUNGS}; not_ceil[32768] = 0.85
    assert F.classify_branch(not_ceil)["branch"] == "midrange"


def test_rate_ci_n0_and_wilson():
    assert N._rate_ci(0, 0) == [None, None]
    lo, hi = N._rate_ci(0, 200)
    assert lo == 0.0 and 0 < hi < 0.03


def test_refuse_standalone_test_token():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "audit", "d050", "sapa"))
    import dev_dryrun as D
    try:
        D.refuse_test_path("/tmp/foo/test_p1_eval.jsonl", "cases")
        assert False
    except SystemExit as e:
        assert "TEST" in str(e)


def test_confirmatory_requires_aligned_h2_ids():
    n = 8
    ids = [str(i) for i in range(n)]
    bad = list(reversed(ids))
    ones = [1.0] * n
    zeros = [0.0] * n
    try:
        A.confirmatory_h1_h2(ones, zeros, ones, zeros, B=50, n_boot=20, with_ci=False,
                             h1_high_ids=ids, h1_low_ids=ids, h2_t_ids=ids, h2_base_ids=bad)
        assert False
    except ValueError as e:
        assert "H2" in str(e)
    try:
        A.confirmatory_h1_h2(ones, zeros, ones, zeros, B=50, n_boot=20, with_ci=False)
        assert False
    except ValueError as e:
        assert "required" in str(e)
