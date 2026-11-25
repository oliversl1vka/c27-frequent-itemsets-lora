"""D011-17 diagnosis part 3: train-side overlap split by matcher file and reason. Counts only."""
import sys, os, json, collections
sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
import g2_det4 as D4
H = D4.H
fams, trainside, hold, neither, st = D4.sides(sys.argv[1], sys.argv[2])
members, _, _ = D4.members_of(hold, trainside)
ts = {r for f in trainside for r in members.get(f, ())}
F = json.load(open(f"{H}/c26bl/match_result_final.json")); B = json.load(open(f"{H}/c26bl/match_result_hubonly.json"))
fx, bx = set(map(str, F["excluded_record_ids"])), set(map(str, B["excluded_record_ids"]))
C = collections.Counter(ts_final=len(ts & fx), ts_hubonly=len(ts & bx), ts_hubonly_only=len(ts & (bx - fx)),
    ts_final_candidates=len(ts & set(F["candidates"])), ts_final_unread=len(ts & set(F["unread"])), ts_hubonly_unread=len(ts & set(B["unread"])))
print(json.dumps(C))
