"""Brand distribution inside the union giant (TRAIN-only) family, for the per-brand cap (D007 BC-1). Aggregates only; brand
names are never printed (counts and shares only). Primary brand = first E_BRAND key of the record (dsld_fdc_v raw_io)."""
import os, sys, json, collections, numpy as np, pyarrow.parquet as pq
sys.path.insert(0, os.path.expanduser("~/c27_ops/famV_run/src"))
from families.dsld_fdc_v import raw_io
from families.dsld_fdc_v.graph import record_id
def main():
    RAW = os.path.expanduser("~/c27_data/raw")
    d, _ = raw_io.read_dsld(raw_io.find_archive(RAW, raw_io.DSLD_ARCHIVE, "DSLD*.zip"), workers=2)
    f, _ = raw_io.read_fdc(raw_io.find_archive(RAW, raw_io.FDC_ARCHIVE, "FoodData_Central_branded*.zip"), workers=2)
    brand = {record_id(r): (r.brand[0] if r.brand else "<none>") for r in d + f}
    u = pq.read_table(os.path.expanduser("~/c27_data/fam/union/families_union_dsld_fdc.parquet")).to_pandas()
    g = u[u.giant]; gf = g.family_id.value_counts().index[0]; g = g[g.family_id == gf]
    b = collections.Counter(brand.get(r, "<missing>") for r in g.record_id)
    c = np.array(sorted(b.values(), reverse=True)); N = c.sum()
    res = dict(giant_records=int(N), n_brands=len(b), missing=int(b.get("<missing>", 0)), none=int(b.get("<none>", 0)),
               top1_share=round(float(c[0] / N), 4), top10_share=round(float(c[:10].sum() / N), 4), top100_share=round(float(c[:100].sum() / N), 4),
               brands_over_1pct=int((c > 0.01 * N).sum()), brands_over_0p1pct=int((c > 0.001 * N).sum()),
               records_per_brand_quantiles={q: float(np.percentile(c, q)) for q in (50, 75, 90, 99, 99.9)},
               brands_with_ge12=int((c >= 12).sum()), brands_with_ge3=int((c >= 3).sum()), brands_with_ge5=int((c >= 5).sum()))
    json.dump(res, open(os.path.expanduser("~/c27_data/fam/union/brand_dist_giant.json"), "w"), indent=1); print(json.dumps(res))
if __name__ == "__main__":
    main()
