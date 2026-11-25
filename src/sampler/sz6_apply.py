"""D010 SZ-6 apply: rewrite split_thresholds.json for the new case-level p_test values with the SZ-2 layout rule unchanged
(p_X = p_T * w_X / 1000, scaled to 1 - p_T if needed; TRAIN takes the low end). Keeps the pre-SZ-6 file as split_thresholds_sz2.json.
Usage: sz6_apply.py split_families.json split_thresholds.json sz6_search.json out_sz6_sizing.json"""
import json, sys, shutil, collections
fam = json.load(open(sys.argv[1]))["families"]; old = json.load(open(sys.argv[2])); srch = json.load(open(sys.argv[3]))
W = [("PILOT", 150), ("DEV", 300), ("DEV2", 300), ("RESERVE", 200)]
n_el = collections.Counter(f["source_type"] for f in fam if not f["forced"])
new, rep = {}, {}
for s, t in old.items():
    sm = srch["summary"][s]; p_old = round(1 - t[-2][1], 6)
    pT = sm["p_test_new"] if sm["p_test_new"] is not None else 1.0
    pT = max(pT, p_old)
    px = {n: pT * w / 1000 for n, w in W}; tot = sum(px.values()); scaled = pT + tot > 1
    if scaled: px = {n: v * (1 - pT) / tot for n, v in px.items()}
    lo = max(0.0, 1 - pT - sum(px.values())); nt = [["TRAIN", round(lo, 6)]]; acc = lo
    for n, _ in W: acc += px[n]; nt.append([n, round(acc, 6)])
    nt.append(["TEST_CAND", 1.0]); nt[-2][1] = round(1 - pT, 6); new[s] = nt
    exp = lambda th: {th[i][0]: round(n_el[s] * (th[i][1] - (th[i - 1][1] if i else 0.0)), 1) for i in range(len(th))}
    rep[s] = dict(p_test_before=p_old, p_test_after=pT, reached=sm["p_test_new"] is not None, expected_before=exp(old[s]), expected_after=exp(nt),
                  p_short_cases_before=sm["p_short_cases_at_p0"], p_short_est_after=sm["p_short_est_at_new"], mean_cases_before=sm["mean_cases_at_p0"])
shutil.copy(sys.argv[2], sys.argv[2].replace(".json", "_sz2.json"))
json.dump(new, open(sys.argv[2], "w"), indent=1); json.dump(rep, open(sys.argv[4], "w"), indent=1)
print(json.dumps(rep, indent=1))
