"""Parallel driver for expected_composition.py (D010 SZ-4): identical per-k computation (dummy keys only, outcome-blind), run
across worker processes; output file format unchanged. Usage: same as expected_composition.py plus optional NPROC."""
import json, sys, os, hmac, hashlib, collections, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sampler as S
fam = json.load(open(sys.argv[1]))["families"]; thr = json.load(open(sys.argv[2])); q = json.loads(sys.argv[4]); K = int(sys.argv[5])
NP = int(sys.argv[7]) if len(sys.argv) > 7 else 24
U = {}
for l in open(sys.argv[3]):
    u = json.loads(l); U[u["family_id"]] = u
def split(f, key):
    if f["forced"]: return f["forced"]
    u = int.from_bytes(hmac.new(key, f["family_id"].encode(), hashlib.sha256).digest(), "big") / 2**256
    return next(s for s, hi in thr[f["source_type"]] if u < hi)
def one(k):
    tc = [U[f["family_id"]] for f in fam if split(f, f"c27-dummy-{k}".encode()) == "TEST_CAND"]
    key = f"c27-dummy-sampler-{k}".encode(); cases, reserve, summ = S.fill(S.hmac_order(tc, key), q, key)
    return dict(candidates=dict(collections.Counter(u["source_type"] for u in tc)), cases=summ["by_source"], n=summ["n_cases"])
if __name__ == "__main__":
    with mp.get_context("fork").Pool(NP) as p: res = p.map(one, range(K), chunksize=1)
    json.dump(dict(K=K, quotas=q, runs=res), open(sys.argv[6], "w"), indent=1)
    n = [r["n"] for r in res]; srt = sorted(n)
    short = {s: sum(r["cases"].get(s, 0) < v for r in res) / K for s, v in q.items()}
    print(json.dumps({"K": K, "mean_n": sum(n) / K, "p05_n": srt[int(0.05 * K)], "min_n": srt[0], "p_short_cases": short}))
