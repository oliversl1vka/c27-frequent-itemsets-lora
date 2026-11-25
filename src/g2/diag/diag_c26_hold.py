"""D011-17 diagnosis: HOLD records in the C26 excluded set. Counts and 12-hex hashes only; no row content, no ids in clear."""
import sys, os, json, collections, hashlib
sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
import g2_det4 as D4
H = D4.H
sf, tp = sys.argv[1], sys.argv[2]
fams, trainside, hold, neither, st = D4.sides(sf, tp)
members, rec_side, _ = D4.members_of(hold, trainside)
hold_recs = {r for f in hold for r in members.get(f, ())}
fam_of = {r: f for f in hold for r in members.get(f, ())}
C = collections.Counter(); src = {}
for fn in ("match_result_final.json", "match_result_hubonly.json"):
    m = json.load(open(f"{H}/c26bl/{fn}")); src[fn] = m
    ex = set(map(str, m["excluded_record_ids"]))
    C[f"excluded_total|{fn}"] = len(ex)
    C[f"hold_overlap|{fn}"] = len(hold_recs & ex)
    C[f"mtime|{fn}"] = int(os.path.getmtime(f"{H}/c26bl/{fn}"))
C["mtime|split_families"] = int(os.path.getmtime(sf)); C["mtime|train_pilot_assigned"] = int(os.path.getmtime(tp))
exc = set()
for m in src.values(): exc |= set(map(str, m["excluded_record_ids"]))
ov = sorted(hold_recs & exc)
C["overlap"] = len(ov)
C["overlap_casefold"] = len({r.casefold().strip() for r in hold_recs} & {e.casefold().strip() for e in exc})
for r in ov:
    reasons = set()
    for fn, m in src.items():
        if r in set(map(str, m["excluded_record_ids"])):
            reasons.add("in_" + fn.split("_")[-1].split(".")[0])
            if r in m.get("candidates", {}): reasons |= {"cand_rule_" + x[0] for x in m["candidates"][r]}
            if r in set(m.get("unread", [])): reasons.add("unread")
            if r in set(m.get("aj2_present", [])): reasons.add("aj2")
    if not any(x.startswith("cand") or x in ("unread", "aj2") for x in reasons): reasons.add("family_mate_only")
    C["reason|" + "+".join(sorted(reasons))] += 1
    C["prefix|" + r.split(":")[0]] += 1
    C["family_status|" + str(st.get(fam_of[r]))] += 1
aff = {fam_of[r] for r in ov}
C["hold_families_affected"] = len(aff)
for f in aff:
    mem = set(members[f]); k = len(mem & exc)
    C["family_fully_excluded" if k == len(mem) else "family_partially_excluded"] += 1
fz = {str(f["family_id"]): f["forced"] for f in json.load(open(sf))["families"]}
for f in aff: C["forced|" + str(fz.get(f))] += 1
ts_recs = {r for f in trainside for r in members.get(f, ())}
C["trainside_overlap"] = len(ts_recs & exc)
print(json.dumps(dict(sorted(C.items())), indent=1))
print("overlap_set_sha256_16", hashlib.sha256("\n".join(ov).encode()).hexdigest()[:16])
