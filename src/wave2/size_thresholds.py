"""Plan §3.4 step 5: per-source-type thresholds on u, sized with DUMMY salts (never SALT_SPLIT).
HOLD shares mirror §3.6: TEST_CAND 1000, DEV 300, DEV2 300, PILOT 150, RESERVE 200 (of 1950). For source s with E_s eligible
families and D21-3 quota q_s, the HOLD fraction f_s = min(1, q_s*1950/1000/E_s); the rest of u goes to TRAIN.
Dummy-salt simulation (2,000 salts 'c27-dummy-<k>', HMAC like the vault) reports P(TEST_CAND >= q_s) per source.
Usage: size_thresholds.py split_families.json quotas_json out_thresholds.json out_sim.json"""
import hmac, hashlib, json, sys, collections
fam = json.load(open(sys.argv[1]))["families"]; q = json.loads(sys.argv[2])
SH = [("PILOT", 150), ("DEV", 300), ("DEV2", 300), ("RESERVE", 200), ("TEST_CAND", 1000)]
elig = collections.defaultdict(list)
for f in fam:
    if not f["forced"]: elig[f["source_type"]].append(f["family_id"])
thr = {}
for s, ids in elig.items():
    fs = min(1.0, q[s] * 1950 / 1000 / len(ids)); lo = 1.0 - fs; t = [["TRAIN", lo]]; acc = lo
    for name, w in SH: acc += fs * w / 1950; t.append([name, acc])
    t[-1][1] = 1.0; thr[s] = t
sim = {}
K = 2000
for s, ids in elig.items():
    lo = next(hi for n, hi in thr[s] if n == "RESERVE"); cnt = []
    for k in range(K):
        key = f"c27-dummy-{k}".encode()
        cnt.append(sum(int.from_bytes(hmac.new(key, i.encode(), hashlib.sha256).digest(), "big") / 2**256 >= lo for i in ids))
    cnt.sort()
    sim[s] = dict(eligible=len(ids), quota=q[s], hold_fraction=min(1.0, q[s] * 1950 / 1000 / len(ids)), mean=sum(cnt) / K,
                  p01=cnt[int(0.01 * K)], p05=cnt[int(0.05 * K)], p50=cnt[K // 2], p_ge_quota=sum(c >= q[s] for c in cnt) / K)
json.dump(thr, open(sys.argv[3], "w"), indent=1); json.dump(sim, open(sys.argv[4], "w"), indent=1); print(json.dumps(sim, indent=1))
