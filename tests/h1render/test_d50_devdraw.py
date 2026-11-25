"""Synthetic-only test of audit/d050/d50_dev_eval_draw.py (no DEV data)."""
import json, os, random, sys, subprocess, hashlib
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def synth(seed=1):
    r = random.Random(seed); U = []
    for i in range(40):
        cols = [f"c{k}" for k in range(r.randint(3, 10))]; voc = {c: [f"v{x}" for x in range(r.randint(2, 6))] for c in cols}
        U.append({"family_id": f"open:{i}", "source_type": "open", "tables": [{"cols": cols, "rows": [[r.choice(voc[c]) for c in cols] for _ in range(r.randint(3, 200))]}]})
    ing = [f"ing{x}" for x in range(30)]
    for s in ("dsld", "fdc"):
        for i in range(30):
            P = [{"cat": r.choice(["a", "b"]), "tx": r.sample(ing[:r.randint(6, 30)], r.randint(1, 6)), "attr": {"form": r.choice(["x", "y", "z"]), "grp": r.choice(["p", "q"]), "u": r.choice(["g", "ml", "oz"]), "k": "const"}} for _ in range(r.randint(2, 40))]
            U.append({"family_id": f"{s}:{i}", "source_type": s, "products": P})
    return U
def _run(tmp, env):
    a = [sys.executable, f"{R}/audit/d050/d50_dev_eval_draw.py", f"{tmp}/u.jsonl", f"{tmp}/dp.json", f"{tmp}/ex.json", f"{tmp}/h1.json", f"{tmp}/out", f"{R}/src/ledger"]
    return subprocess.run(a, env=env, capture_output=True, text=True)
def test_devdraw(tmp_path):
    U = synth(); t = str(tmp_path)
    with open(f"{t}/u.jsonl", "w") as f:
        for u in U: f.write(json.dumps(u) + "\n")
    dev = [u["family_id"] for u in U if not u["family_id"].endswith(":0")]
    json.dump({"DEV": dev}, open(f"{t}/dp.json", "w")); json.dump({"families": ["open:1"]}, open(f"{t}/ex.json", "w"))
    json.dump([{"family_id": "open:2", "sha256": "x", "role": "render"}], open(f"{t}/h1.json", "w"))
    env = dict(os.environ, C27_DEVTEST_LEDGER=f"{t}/ledger.jsonl", C27_SAMPLER_SRC=f"{R}/src")
    p = _run(t, env); assert p.returncode == 0, p.stderr
    o = json.loads(p.stdout); assert o["n_cases"] > 0 and o["n_excluded_dev"] == 1
    assert o["quotas"] == {"dsld": 29, "fdc": 29, "open": 38}
    rows = [json.loads(l) for l in open(f"{t}/out/DEV_EVAL_CASES.jsonl")]
    assert all("family_id" not in r and r["case_id"] == r["sha256"] for r in rows)
    L = [json.loads(l) for l in open(f"{t}/ledger.jsonl")]
    assert len(L) == 1 and L[0]["purpose"] == "base_eval_dev" and L[0]["question_id"] == "manifest:" + o["manifest_sha256"]
    assert L[0]["cases_sha256"] == hashlib.sha256(open(f"{t}/out/DEV_EVAL_CASES.jsonl", "rb").read()).hexdigest()
    p2 = _run(t, env); assert p2.returncode == 0 and "VERIFIED" in p2.stdout
    assert len(open(f"{t}/ledger.jsonl").read().splitlines()) == 1
    open(f"{t}/out/DEV_EVAL_CASES.jsonl", "a").write("{}\n")
    p3 = _run(t, env); assert p3.returncode != 0 and "REFUSE" in p3.stderr
