"""D010 SZ-6 (ruling 09:26 CET): size p_test on the CASE-level fill, dummy salts only (outcome-blind, before assignment).
For each dummy k (split key 'c27-dummy-<k>', sampler key 'c27-dummy-sampler-<k>', same as expected_composition.py) and each source s,
find the smallest p on the 0.001 grid, starting at the current p_test, at which the frozen sampler fills >= quota_s cases from the
TEST_CAND families of s (u >= 1 - p). Search: check p0, else gallop up (p0+1, +2, +4, ... capped at 1.0) and bisect the last
bracket (assumes monotone supply; the joint 1,000-run
composition re-check confirms the chosen values exactly). The per-source fill can only under-fill relative to the joint fill
(its reallocation loop stops when s fills nothing), so the search errs high. Draws are memoised per k (pure function of unit, key, j, surface).
Usage: sz6_search.py split_families.json split_thresholds.json units.jsonl quotas_json K out.json NPROC"""
import json, sys, os, hmac, hashlib, collections, multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sampler as S
fam = json.load(open(sys.argv[1]))["families"]; thr = json.load(open(sys.argv[2])); q = json.loads(sys.argv[4]); K = int(sys.argv[5])
NP = int(sys.argv[7])
U = {}
for l in open(sys.argv[3]):
    u = json.loads(l); U[u["family_id"]] = u
elig = collections.defaultdict(list)
for f in fam:
    if not f["forced"]: elig[f["source_type"]].append(f["family_id"])
p0 = {s: round(1 - thr[s][-2][1], 6) for s in q}
_draw = S.draw
def _wrap(k): return k, one(k)
def one(k):
    memo = {}
    def mdraw(unit, key, j, sf):
        kk = (unit["family_id"], j, sf)
        if kk not in memo: memo[kk] = _draw(unit, key, j, sf)
        c, r = memo[kk]; return (dict(c) if c is not None else None), r
    S.draw = mdraw
    ka, kb = f"c27-dummy-{k}".encode(), f"c27-dummy-sampler-{k}".encode()
    out = {}
    for s in sorted(q):
        uv = {i: int.from_bytes(hmac.new(ka, i.encode(), hashlib.sha256).digest(), "big") / 2**256 for i in elig[s]}
        def n_cases(g):
            tc = [U[i] for i in elig[s] if uv[i] >= 1 - g / 1000]
            return S.fill(S.hmac_order(tc, kb), {s: q[s]}, kb)[2]["by_source"].get(s, 0)
        g0 = round(p0[s] * 1000); n0 = n_cases(g0)
        if n0 >= q[s]: out[s] = dict(g=g0, n_at_p0=n0); continue
        lo, step, hi = g0, 1, None
        while hi is None:
            g = min(1000, lo + step)
            if n_cases(g) >= q[s]: hi = g
            elif g == 1000: break
            else: lo, step = g, step * 2
        if hi is None: out[s] = dict(g=None, n_at_p0=n0); continue
        while hi - lo > 1:
            m = (lo + hi) // 2
            if n_cases(m) >= q[s]: hi = m
            else: lo = m
        out[s] = dict(g=hi, n_at_p0=n0)
    S.draw = _draw
    return out
if __name__ == "__main__":
    res = [None] * K
    with mp.get_context("fork").Pool(NP) as p:
        for i, (k, r) in enumerate(p.imap_unordered(_wrap, range(K))):
            res[k] = r
            if (i + 1) % 25 == 0: print(f"progress {i + 1}/{K}", flush=True)
    summ = {}
    for s in sorted(q):
        gs = [r[s]["g"] for r in res]; n0 = [r[s]["n_at_p0"] for r in res]
        short0 = sum(x < q[s] for x in n0) / K
        cand = None
        for g in range(round(p0[s] * 1000), 1001):
            if sum(x is None or x > g for x in gs) / K <= 0.01: cand = g; break
        summ[s] = dict(p0=p0[s], p_short_cases_at_p0=short0, mean_cases_at_p0=sum(n0) / K, unreachable_at_1=sum(x is None for x in gs) / K,
                       p_test_new=None if cand is None else cand / 1000, p_short_est_at_new=None if cand is None else sum(x is None or x > cand for x in gs) / K)
    json.dump(dict(K=K, quotas=q, p0=p0, per_k=res, summary=summ), open(sys.argv[6], "w"), indent=1)
    print(json.dumps(summ, indent=1))
