"""D010 SZ-4 support: expected TEST composition with dummy salts only (outcome-blind). For k dummy salts: assign with the sized
thresholds (key 'c27-dummy-<k>'), run the frozen sampler on the TEST candidates with key 'c27-dummy-sampler-<k>', count cases per
source. Usage: expected_composition.py split_families.json split_thresholds.json units.jsonl quotas_json K out.json"""
import json, sys, os, hmac, hashlib, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sampler as S
fam = json.load(open(sys.argv[1]))["families"]; thr = json.load(open(sys.argv[2])); q = json.loads(sys.argv[4]); K = int(sys.argv[5])
U = {}
for l in open(sys.argv[3]):
    u = json.loads(l); U[u["family_id"]] = u
def split(f, key):
    if f["forced"]: return f["forced"]
    u = int.from_bytes(hmac.new(key, f["family_id"].encode(), hashlib.sha256).digest(), "big") / 2**256
    return next(s for s, hi in thr[f["source_type"]] if u < hi)
res = []
for k in range(K):
    tc = [U[f["family_id"]] for f in fam if split(f, f"c27-dummy-{k}".encode()) == "TEST_CAND"]
    key = f"c27-dummy-sampler-{k}".encode(); cases, reserve, summ = S.fill(S.hmac_order(tc, key), q, key)
    res.append(dict(candidates=dict(collections.Counter(u["source_type"] for u in tc)), cases=summ["by_source"], n=summ["n_cases"]))
    print(json.dumps(res[-1]), flush=True)
json.dump(dict(K=K, quotas=q, runs=res), open(sys.argv[6], "w"), indent=1)
