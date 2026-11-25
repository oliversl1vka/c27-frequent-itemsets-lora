import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from c27 import gen
from c27.trace_v1 import trace, verify, mine, gold_dict

def _cases(n=300):
    out = []
    for s in range(n):
        c = gen.make_case(s)
        if c and gen.conforms(c): out.append(c)
    return out

def test_trace_matches_gold_on_generated_cases():
    cs = _cases()
    assert len(cs) > 100
    for c in cs:
        rows = gen.parse_render(c["rendered"], c["surface"])
        for v in ("compact", "full"):
            ok, why = verify(rows, c["gold"], variant=v)
            assert ok, why

def test_final_answer_unchanged_and_no_answer_text_leak():
    c = next(x for x in _cases() if x["gold_size"] > 0)
    rows = gen.parse_render(c["rendered"], c["surface"])
    t, out = trace(rows)
    assert "\"itemsets\"" not in t      # trace never contains the JSON answer
    assert out == gold_dict(c["gold"])

def test_dedup_and_minsup_boundary():
    rows = [["a", "a", "b"], ["a", "b"], ["a", "c"], ["b", "c"]]
    t, out = trace(rows, minsup=3, kmax=3)
    assert out == {("a",): 3, ("b",): 3}
    assert "a && b: R01 R02 = 2 drop" in t and "L2: none" in t

def test_apriori_prune_counted():
    rows = [["a","b","c"]]*3 + [["a","b"]] + [["d"]]
    steps, out = mine(rows, 3, 3)
    assert out[("a","b","c")] == 3

def test_zero_gold_case():
    rows = [["a"], ["b"], ["c"]]
    t, out = trace(rows)
    assert out == {} and t.endswith("Total frequent itemsets: 0.")

def test_corrupted_rowids_detected(monkeypatch):
    import c27.trace_v1 as T
    rows = [["a","b"]]*3
    real = T.trace
    monkeypatch.setattr(T, "trace", lambda *a, **k: (real(*a, **k)[0].replace("R01 R02 R03", "R01 R03 R02"), real(*a, **k)[1]))
    ok, why = T.verify(rows, json.dumps({"itemsets":[{"items":["a"],"support":3},{"items":["a","b"],"support":3},{"items":["b"],"support":3}]}))
    assert not ok and why.startswith("rowids_wrong")

def test_joiner_collision_refused():
    import pytest
    from c27.trace_v1 import trace as tr
    with pytest.raises(ValueError):
        tr([["a && b", "c"]] * 3)

def test_plus_in_item_unambiguous():
    rows = [["x+y", "z"]] * 3
    t, out = trace(rows)
    assert "x+y && z: R01 R02 R03 = 3 keep" in t
    ok, why = verify(rows, json.dumps({"itemsets":[{"items":["x+y"],"support":3},{"items":["z"],"support":3},{"items":["x+y","z"],"support":3}]}))
    assert ok, why

def _tamper(monkeypatch, fn):
    import c27.trace_v1 as T
    real = T.trace
    monkeypatch.setattr(T, "trace", lambda *a, **k: (fn(real(*a, **k)[0]), real(*a, **k)[1]))
    return T

G3 = json.dumps({"itemsets":[{"items":["a"],"support":3},{"items":["b"],"support":3},{"items":["a","b"],"support":3}]})
ROWS3 = [["a","b"],["a","b"],["a","b","c"],["c"]]

def test_detects_wrong_L_line(monkeypatch):
    T = _tamper(monkeypatch, lambda t: t.replace("L1: a=3; b=3", "L1: a=3"))
    assert T.verify(ROWS3, G3)[1].startswith("L_line_wrong")

def test_detects_wrong_hidden_count(monkeypatch):
    T = _tamper(monkeypatch, lambda t: t.replace("(1 other items", "(2 other items"))
    assert T.verify(ROWS3, G3)[1] == "hidden_inf_wrong"

def test_detects_wrong_candidate_count(monkeypatch):
    T = _tamper(monkeypatch, lambda t: t.replace("1 candidates", "2 candidates"))
    assert T.verify(ROWS3, G3)[1].startswith("cand_or_pruned_wrong")

def test_detects_wrong_total(monkeypatch):
    T = _tamper(monkeypatch, lambda t: t.replace("Total frequent itemsets: 3.", "Total frequent itemsets: 4."))
    assert T.verify(ROWS3, G3)[1] == "total_wrong"

def test_detects_dropped_keep_line(monkeypatch):
    T = _tamper(monkeypatch, lambda t: "\n".join(l for l in t.split("\n") if not l.startswith("a && b:")))
    assert not T.verify(ROWS3, G3)[0]

def test_duplicate_gold_rejected():
    import pytest
    with pytest.raises(AssertionError):
        gold_dict(json.dumps({"itemsets":[{"items":["a"],"support":3},{"items":["a"],"support":3}]}))

def test_adherence_on_generated_trace():
    from c27.trace_v1 import adherence, trace
    for rows in ([["a","b"],["a","b"],["a","b","c"],["c"],["a","c"],["b","c"]], ROWS3):
        t, out = trace(rows)
        a = adherence(t, len(out)); assert a == {"grammar_ok": True, "total_consistent": True}
    assert adherence("free text\nTotal frequent itemsets: 2.", 2)["grammar_ok"] is False
    assert adherence(t, len(out) + 1)["total_consistent"] is False
    assert adherence("")["grammar_ok"] is False
