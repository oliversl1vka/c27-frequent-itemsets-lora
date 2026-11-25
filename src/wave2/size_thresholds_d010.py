"""D010 SZ-2/SZ-3: outcome-blind per-source thresholds on u, sized with dummy salts only (never SALT_SPLIT).
Quotas q_s are the D009 PW-5 frozen composition (open 316 / DSLD 185 / FDC 333, n = 834) unless overridden by argv (a later decision).
p_T(s) = smallest TEST_CAND probability on a 0.001 grid with P(count < q_s) <= 1 % over K = 2000 dummy salts 'c27-dummy-<k>'.
Other hold-out splits: p_X = p_T * w_X / 1000 (DEV 300, DEV2 300, PILOT 150, RESERVE 200); if p_T + sum p_X > 1 they are scaled to
1 - p_T; TRAIN gets the rest (low end of u). Layout in u: TRAIN | PILOT | DEV | DEV2 | RESERVE | TEST_CAND.
Usage: size_thresholds_d010.py split_families.json out_thresholds.json out_sim.json ['{"open":316,"dsld":185,"fdc":333}']"""
import hmac, hashlib, json, sys, collections, bisect
fam = json.load(open(sys.argv[1]))["families"]
q = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {"open": 316, "dsld": 185, "fdc": 333}
W = [("PILOT", 150), ("DEV", 300), ("DEV2", 300), ("RESERVE", 200)]; K = 2000
elig = collections.defaultdict(list)
for f in fam:
    if not f["forced"]: elig[f["source_type"]].append(f["family_id"])
thr, sim = {}, {}
for s, ids in sorted(elig.items()):
    U = [sorted(int.from_bytes(hmac.new(f"c27-dummy-{k}".encode(), i.encode(), hashlib.sha256).digest(), "big") / 2**256 for i in ids) for k in range(K)]
    def p_short(p):  # TEST_CAND = u >= 1 - p
        return sum((len(u) - bisect.bisect_left(u, 1 - p)) < q[s] for u in U) / K
    pT = next((g / 1000 for g in range(1, 1001) if p_short(g / 1000) <= 0.01), None)
    if pT is None:
        sim[s] = dict(eligible=len(ids), quota=q[s], feasible=False, p_short_at_1=p_short(1.0)); continue
    px = {n: pT * w / 1000 for n, w in W}; tot = sum(px.values()); scaled = pT + tot > 1
    if scaled: px = {n: v * (1 - pT) / tot for n, v in px.items()}
    lo = max(0.0, 1 - pT - sum(px.values())); t = [["TRAIN", round(lo, 6)]]; acc = lo
    for n, _ in W: acc += px[n]; t.append([n, round(acc, 6)])
    t.append(["TEST_CAND", 1.0]); t[-2][1] = round(1 - pT, 6); thr[s] = t
    cnt = sorted(len(u) - bisect.bisect_left(u, 1 - pT) for u in U)
    sim[s] = dict(eligible=len(ids), quota=q[s], feasible=True, p_test=pT, p_other=px, p_train=round(lo, 6), hold_scaled=scaled,
                  p_short=p_short(pT), test_cand_mean=sum(cnt) / K, test_cand_p01=cnt[int(0.01 * K)], test_cand_p50=cnt[K // 2],
                  expected={n: round(len(ids) * v, 1) for n, v in px.items()} | {"TRAIN": round(len(ids) * lo, 1)})
for s in q:
    if s not in elig: sim[s] = dict(eligible=0, quota=q[s], feasible=False)
json.dump(thr, open(sys.argv[2], "w"), indent=1); json.dump(dict(quotas=q, K=K, sim=sim), open(sys.argv[3], "w"), indent=1)
print(json.dumps(sim, indent=1))
