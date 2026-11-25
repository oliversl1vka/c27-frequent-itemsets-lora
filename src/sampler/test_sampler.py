"""Sampler unit tests on synthetic units only (no corpus data)."""
import random, json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sampler as S
def synth(seed):
    r = random.Random(seed); U = []
    for i in range(60):
        cols = [f"c{k}" for k in range(r.randint(3, 10))]; voc = {c: [f"v{x}" for x in range(r.randint(2, 6))] for c in cols}
        U.append({"family_id": f"open:{i}", "source_type": "open", "tables": [{"cols": cols, "rows": [[r.choice(voc[c]) for c in cols] for _ in range(r.randint(3, 200))]}]})
    ing = [f"ing{x}" for x in range(30)]
    for s in ("dsld", "fdc"):
        for i in range(60):
            P = [{"cat": r.choice(["a", "b"]), "tx": r.sample(ing[:r.randint(6, 30)], r.randint(1, 6)), "attr": {"form": r.choice(["x", "y", "z"]), "grp": r.choice(["p", "q"]), "u": r.choice(["g", "ml", "oz"]), "k": "const"}} for _ in range(r.randint(2, 40))]
            U.append({"family_id": f"{s}:{i}", "source_type": s, "products": P})
    return U
U = synth(1); key = b"dummy-test-key"
c1 = S.fill(S.hmac_order(U, key), {"open": 30, "dsld": 25, "fdc": 25}, key)
c2 = S.fill(S.hmac_order(U, key), {"open": 30, "dsld": 25, "fdc": 25}, key)
assert json.dumps(c1, sort_keys=True, default=str) == json.dumps(c2, sort_keys=True, default=str), "not deterministic"
cases, reserve, summ = c1
assert len({c["family_id"] for c in cases}) == len(cases)
assert set(reserve).isdisjoint(c["family_id"] for c in cases) and len(reserve) + len(cases) == len(U)
for c in cases:
    assert 5 <= c["n_rows"] <= 15 and c["minsup"] == 3 and c["kmax"] == 3 and c["gold_size"] <= 60
    if c["surface"] == "attribute": assert 3 <= len(c["columns"]) <= 8
assert all(v <= q for v, q in [(summ["by_source"].get(s, 0), q) for s, q in summ["quotas"].items()])
assert S.fill(S.hmac_order(U, b"other"), {"open": 30, "dsld": 25, "fdc": 25}, b"other")[0] != cases
print("test_sampler: OK", summ["by_source"], "reserve", len(reserve))
