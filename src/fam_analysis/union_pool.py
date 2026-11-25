"""Union partition over implementations of one source group + §3.6 pool counts (aggregates only).
Usage: union_pool.py ROOT OUT_PARQUET impl1 impl2 ...  Giant = component > 1% of a source's records (per source) and pooled."""
import json, sys, numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
root, outp, impls = sys.argv[1], sys.argv[2], sys.argv[3:]
T = [pq.read_table(f"{root}/{i}/families_{i}.parquet", columns=["record_id", "family_id", "pilot_only"]).to_pandas().assign(impl=i) for i in impls]
ids = pd.Index(sorted(set().union(*[set(t.record_id) for t in T])))
n = len(ids); rows, cols = [], []; off = n
for t in T:
    r = ids.get_indexer(t.record_id); f = pd.factorize(t.family_id)[0] + off; off = f.max() + 1
    rows += [r]; cols += [f]
r = np.concatenate(rows); c = np.concatenate(cols)
m = coo_matrix((np.ones(len(r)), (r, c)), shape=(off, off))
_, lab = connected_components(m, directed=False); lab = lab[:n]
df = pd.DataFrame({"record_id": ids, "comp": lab}); df["source"] = df.record_id.str.split(":").str[0]
# family id = smallest member under (source order, numeric id)
order = {s: k for k, s in enumerate(sorted(df.source.unique()))}
df["k1"] = df.source.map(order); df["k2"] = df.record_id.str.split(":").str[1].astype(np.int64)
df = df.sort_values(["k1", "k2"]); df["family_id"] = df.groupby("comp").record_id.transform("first")
size = df.groupby("comp").size(); df["fam_size"] = df.comp.map(size)
src_tot = df.source.value_counts()
per_src = df.groupby(["comp", "source"]).size().rename("k").reset_index()
per_src["frac"] = per_src.k / per_src.source.map(src_tot)
giant_ps = set(per_src.loc[per_src.frac > 0.01, "comp"]); giant_pool = set(size[size > 0.01 * n].index)
df["giant_per_source"] = df.comp.isin(giant_ps); df["giant_pooled"] = df.comp.isin(giant_pool)
df["giant"] = df.giant_per_source | df.giant_pooled
po = set().union(*[set(t.loc[t.pilot_only, "record_id"]) for t in T]); df["pilot_only"] = df.record_id.isin(po)
pq.write_table(pa.Table.from_pandas(df[["record_id", "source", "family_id", "giant", "pilot_only"]].sort_values("record_id"), preserve_index=False), outp)
fam = df.groupby("comp").agg(size=("record_id", "size"), giant=("giant", "first"), pilot=("pilot_only", "any"))
def counts(mask_fam, label):
    out = {}
    elig = fam[mask_fam & ~fam.giant & ~fam.pilot]
    out["families_nongiant_nonpilot"] = int(len(elig))
    out["records_in_them"] = int(elig["size"].sum())
    for k in (1, 3, 5, 15): out[f"families_size_ge_{k}"] = int((elig["size"] >= k).sum())
    return out
res = {"impls": impls, "records": int(n), "components": int(len(fam)), "largest": int(size.max()),
       "giant_components": int(fam.giant.sum()), "records_in_giant": int(df.giant.sum()),
       "pilot_only_records": int(df.pilot_only.sum()), "records_per_source": {k: int(v) for k, v in src_tot.items()},
       "pool_all": counts(pd.Series(True, index=fam.index), "all")}
for s in src_tot.index:
    has = per_src.loc[per_src.source == s, "comp"].unique()
    res[f"pool_with_{s}"] = counts(fam.index.isin(has), s)
print(json.dumps(res, indent=1))
