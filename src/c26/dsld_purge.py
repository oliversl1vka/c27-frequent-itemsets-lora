"""D-15 DSLD purge impact (aggregates only). Touched = union of C26 id hashes (all refs + main/LFS + Hub).
Fail-closed: every family containing a touched DSLD record leaves the eval pool. Identical-formula clause (D-15): records sharing a touched record's >=3-item formula_id also leave the eval pool.
Usage: dsld_purge.py UNION_PARQUET FORMULAS_PARQUET OUT id_json..."""
import sys, json, hashlib, pyarrow.parquet as pq
up, FORM, outp, files = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
assert outp.endswith('.json') and '/c26bl/' in '/' + outp and FORM.endswith('.parquet') and up.endswith('.parquet'), 'refusing: bad argument order'
touched = set()
for f in files:
    d = json.load(open(f))
    for v in d.get("id_hashes_by_pattern", {}).values(): touched |= set(v)
df = pq.read_table(up).to_pandas()
ds = df[df.source == "dsld"].copy()
ds["h"] = [hashlib.sha256(f"dsld:{int(r.split(':')[1])}".encode()).hexdigest()[:16] for r in ds.record_id]
hit = ds[ds.h.isin(touched)]
fo = pq.read_table(FORM).to_pandas()
tf = set(fo[fo.record_id.isin(set(hit.record_id)) & (fo.n_items >= 3)].formula_id)
same = fo[fo.formula_id.isin(tf)].record_id.unique()
fams_formula = set(df[df.record_id.isin(same)].family_id)
fams_hit = set(hit.family_id) | fams_formula
size = df.groupby("family_id").size(); giant = df.groupby("family_id").giant.first(); pilot = df.groupby("family_id").pilot_only.any()
has_dsld = set(ds.family_id)
def pool(excl):
    m = [f for f in has_dsld if not giant[f] and not pilot[f] and f not in excl]
    return dict(ge5=int(sum(size[f] >= 5 for f in m)), ge3=int(sum(size[f] >= 3 for f in m)), ge1=len(m))
res = dict(touched_hashes=len(touched), dsld_records=int(len(ds)), touched_records_found=int(len(hit)),
           touched_frac=round(len(hit) / len(ds), 6), escalate_gt5pct=len(hit) / len(ds) > 0.05,
           touched_formulas_ge3=len(tf), records_sharing_formula=int(len(same)), families_via_formula_only=len(fams_formula - set(hit.family_id)), families_hit=len(fams_hit), families_hit_in_giant=int(sum(bool(giant[f]) for f in fams_hit)),
           pool_with_dsld_before=pool(set()), pool_with_dsld_after=pool(fams_hit))
json.dump(res, open(outp, "w"), indent=1); print(json.dumps(res))
