"""Aggregate-only: largest-component size when each edge reason is removed (dsld_fdc_a edges)."""
import json, sys, pyarrow.parquet as pq, numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
d = sys.argv[1]; impl = sys.argv[2]
fam = pq.read_table(f"{d}/families_{impl}.parquet", columns=["record_id"]).column(0).to_pylist()
idx = {r: i for i, r in enumerate(fam)}; n = len(fam)
e = pq.read_table(f"{d}/edges_{impl}.parquet").to_pandas()
a = e["a"].map(idx).to_numpy(); b = e["b"].map(idx).to_numpy(); r = e["reason"].to_numpy()
def lcc(mask):
    m = coo_matrix((np.ones(mask.sum()), (a[mask], b[mask])), shape=(n, n))
    k, lab = connected_components(m, directed=False)
    s = np.bincount(lab); s.sort()
    return {"n_components": int(k), "largest": int(s[-1]), "largest_frac": round(float(s[-1]) / n, 4), "top5": [int(x) for x in s[-5:][::-1]]}
out = {"impl": impl, "records": n, "unmapped_edges": int(np.isnan(a.astype(float)).sum() + np.isnan(b.astype(float)).sum()), "all": lcc(np.ones(len(r), bool))}
for reason in sorted(set(r)):
    out["without_" + reason] = lcc(r != reason)
    out["only_" + reason] = lcc(r == reason)
print(json.dumps(out, indent=1))
