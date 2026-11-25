"""D011-17 diagnosis part 2: were the 97 HOLD/hubonly records in the final matcher's universe and read there? Counts only."""
import sys, os, json, collections
sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
import g2_det4 as D4, pyarrow.parquet as pq
H = D4.H
fams, trainside, hold, neither, st = D4.sides(sys.argv[1], sys.argv[2])
members, _, _ = D4.members_of(hold, trainside)
hold_recs = {r for f in hold for r in members.get(f, ())}
F = json.load(open(f"{H}/c26bl/match_result_final.json")); B = json.load(open(f"{H}/c26bl/match_result_hubonly.json"))
ov = hold_recs & set(map(str, B["excluded_record_ids"]))
u = pq.read_table(f"{H}/fam/union/families_union_open.parquet").to_pandas()
U = set(map(str, u.record_id))
C = collections.Counter()
for k in ("n_c26_tables", "n_c26_matchable", "c27_open_records", "read", "n_candidates", "families_excluded", "records_excluded"):
    C[f"final|{k}"] = F.get(k); C[f"hubonly|{k}"] = B.get(k)
C["final|unread"] = len(F["unread"]); C["hubonly|unread"] = len(B["unread"])
C["final|by_rule"] = json.dumps(F.get("by_rule")); C["hubonly|by_rule"] = json.dumps(B.get("by_rule"))
C["ov_in_current_universe_parquet"] = len(ov & U)
C["ov_in_final_unread"] = len(ov & set(F["unread"])); C["ov_in_final_candidates"] = len(ov & set(F["candidates"]))
C["ov_in_hubonly_unread"] = len(ov & set(B["unread"])); C["ov_in_hubonly_candidates"] = len(ov & set(B["candidates"]))
C["mtime|universe_parquet"] = int(os.path.getmtime(f"{H}/fam/union/families_union_open.parquet"))
C["hold_open_recs_in_universe"] = len({r for r in hold_recs if r.split(':')[0] in ('uci','openml','kaggle','zenodo','dryad')} - U)
print(json.dumps(dict(sorted(C.items())), indent=1, default=str))
