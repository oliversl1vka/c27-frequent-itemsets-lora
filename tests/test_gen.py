import sys, random, json; sys.path.insert(0, "/workspace/c27_work/src")
from c27.miners import mine_bruteforce, mine_apriori, mine_eclat, mine_agreed
from c27.gen import make_case, conforms, parse_render, render, to_chat, gold_bin
def test_miners_known():
    rows = [["a","b","c"],["a","b"],["a","b","c"],["a","c"],["b","c"]]
    g = mine_bruteforce(rows)
    assert g[frozenset("a")] == 4 and g[frozenset("ab")] == 3 and g[frozenset("ac")] == 3 and g[frozenset("bc")] == 3
    assert frozenset("abc") not in g  # support 2
    assert mine_apriori(rows) == g == mine_eclat(rows)
def test_miners_random_agree():
    rng = random.Random(0)
    for _ in range(3000):
        V = list("abcdefghij")[: rng.randint(3, 10)]
        rows = [rng.sample(V, rng.randint(1, len(V))) for _ in range(rng.randint(5, 20))]
        for ms in (1, 2, 3, 4):
            a = mine_bruteforce(rows, ms); assert a == mine_apriori(rows, ms) == mine_eclat(rows, ms)
def test_cases_conform_and_deterministic():
    bins = {}
    for s in range(2000):
        c = make_case(s)
        assert c["checks"]["miners_agree"] and c["checks"]["roundtrip_equal"]
        assert 5 <= c["n_rows"] <= 15 and 3 <= c["width"] <= 8
        assert c["checks"]["max_itemset_size"] <= 3
        bins[c["gold_bin"]] = bins.get(c["gold_bin"], 0) + 1
        g = json.loads(c["gold"])["itemsets"]
        assert all(x["support"] >= 3 and 1 <= len(x["items"]) <= 3 for x in g)
    assert make_case(7)["sha256"] == make_case(7)["sha256"]
    assert {"1-10", "11-30", "31-60"} <= set(bins)
def test_escape_roundtrip():
    case = {"surface": "transaction", "rows": [["a|b", "c;d", "e\\f"], ["x\ny", "z"]]}
    assert parse_render(render(case), "transaction") == case["rows"]
def test_chat():
    m = to_chat(make_case(3))
    assert m[1]["content"].startswith("<think>") and m[1]["content"].endswith("}")
