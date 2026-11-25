"""Aggregate-only comparison of two family partitions on their shared record_ids.
Pair-level agreement (same-family pairs), ARI, and the union partition (conservative: same family if either says so)."""
import json, sys, pyarrow.parquet as pq, numpy as np, pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
def load(d, i):
    t = pq.read_table(f"{d}/{i}/families_{i}.parquet", columns=["record_id", "family_id", "giant"]).to_pandas()
    return t.set_index("record_id")
def c2(x): x = np.asarray(x, dtype=np.float64); return float((x * (x - 1) / 2).sum())
root, x, y = sys.argv[1:4]
X, Y = load(root, x), load(root, y)
common = X.index.intersection(Y.index)
fx = pd.factorize(X.loc[common, "family_id"])[0]; fy = pd.factorize(Y.loc[common, "family_id"])[0]
n = len(common)
ct = pd.crosstab(fx, fy) if n < 20000 else None
nij = pd.Series(list(zip(fx, fy))).value_counts().to_numpy()
sx, sy, sij = c2(np.bincount(fx)), c2(np.bincount(fy)), c2(nij)
tot = n * (n - 1) / 2
exp = sx * sy / tot if tot else 0
ari = (sij - exp) / (0.5 * (sx + sy) - exp) if (0.5 * (sx + sy) - exp) else 1.0
# union partition
m = coo_matrix((np.ones(2 * n), (np.r_[np.arange(n), np.arange(n)], np.r_[n + fx, n + fx.max() + 1 + fy])),
               shape=(n + fx.max() + 1 + fy.max() + 1,) * 2)
k, lab = connected_components(m, directed=False)
u = np.bincount(lab[:n]); u = np.sort(u[u > 0])[::-1]
out = {"x": x, "y": y, "records_x": len(X), "records_y": len(Y), "common": int(n),
       "only_x": int(len(X) - n), "only_y": int(len(Y) - n),
       "families_x_on_common": int(fx.max() + 1), "families_y_on_common": int(fy.max() + 1),
       "same_family_pairs_x": sx, "same_family_pairs_y": sy, "same_family_pairs_both": sij,
       "pair_agreement_y_given_x": round(sij / sx, 4) if sx else None,
       "pair_agreement_x_given_y": round(sij / sy, 4) if sy else None,
       "ARI": round(ari, 4),
       "identical_partition": bool(sij == sx == sy),
       "union_families": int(len(u)), "union_largest": int(u[0]), "union_largest_frac": round(u[0] / n, 4),
       "union_top5": [int(v) for v in u[:5]],
       "giant_x": int(X.loc[common, "giant"].sum()), "giant_y": int(Y.loc[common, "giant"].sum()),
       "giant_both": int((X.loc[common, "giant"] & Y.loc[common, "giant"]).sum())}
print(json.dumps(out, indent=1))
