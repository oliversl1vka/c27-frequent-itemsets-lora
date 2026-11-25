"""Recompute wave-1 open eval-usable pool: D006 (PL-1, C26-1, L4) exclusions as in pool_open_after_h1a.json, then the
D008 S-2b all-refs matcher (match_result_final.json; family-level exclusion incl. unread & AJ-2). Ids/counts only."""
import json, pandas as pd, sys
u = pd.read_parquet("data/families_union_open.parquet")
pl = {r["record_id"] for r in json.load(open("evidence/families/person_level_review_open.json"))["flagged_records"]}
l4 = set(json.load(open("manifests/licence_audit_L4_result.json"))["excluded_ids"])
c26u = {f"openml:{i}" for i in (1461, 1558, 43972, 44071, 44074, 44086, 46910, 44967)}
c26f = set(u.family_id[u.record_id.isin(c26u)])
m = json.load(open("data/match_result_final.json")); mx = set(m["excluded_record_ids"])
fam_of = dict(zip(u.record_id, u.family_id))
excl_union = set(u.record_id[u.family_id.isin(c26f)])
kept = u[~u.record_id.isin(pl | l4 | excl_union)]
ev = kept[~kept.giant & ~kept.pilot_only]
check = dict(kept=len(kept), eval_usable_records=len(ev), eval_usable_families=ev.family_id.nunique())
ev2 = ev[~ev.record_id.isin(mx)]
out = dict(check_vs_D006=check, mc_families_excluded_total=m["families_excluded"], mc_records_excluded_total=m["records_excluded"],
           mc_unread=len(m["unread"]), mc_candidates=m["n_candidates"], mc_by_rule=m["by_rule"],
           eval_usable_records_after_mc=len(ev2), eval_usable_families_after_mc=ev2.family_id.nunique(),
           eval_usable_family_ids_after_mc=sorted(ev2.family_id.unique()))
json.dump(out, open("evidence/families/pool_open_after_mc.json", "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k != "eval_usable_family_ids_after_mc"}))
