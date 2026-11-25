"""Aggregate-only parser diagnostics over wave-1 raw archives (no row strings are written or printed)."""
import sys, json, zipfile, collections, statistics
sys.path.insert(0, "/workspace/c27_work/src")
from c27.parse import parse_dsld_label, parse_fdc_ingredients, PARSER_VERSION
import ijson
def summ(lens, agg):
    n=len(lens); c=collections.Counter(min(x,21) for x in lens)
    return {"rows":n,"empty_rows":c[0],"rows_ge3_items":sum(1 for x in lens if x>=3),"median_items":statistics.median(lens) if lens else None,
            "capped_rows":agg["capped"],"items_dropped_too_long":agg["dropped_too_long"],"items_dropped_empty":agg["dropped_empty"],"items_dropped_dup":agg["dropped_dup"],
            "allergen_tail_cut_rows":agg["allergen_tail_cut"]}
out={"parser":PARSER_VERSION}
z=zipfile.ZipFile("data/raw/DSLD-full-database-JSON.zip")
for mode in ("name","group"):
    lens=[]; agg=collections.Counter()
    for nm in z.namelist():
        if not nm.endswith(".json"): continue
        c,f,s=parse_dsld_label(json.loads(z.read(nm)),mode=mode); lens.append(len(f))
        for k,v in s.items():
            if isinstance(v,bool): agg[k]+=int(v)
            elif k!="n_before_cap": agg[k]+=v
    out[f"dsld_{mode}"]=summ(lens,agg); print(mode,out[f"dsld_{mode}"],flush=True)
zf=zipfile.ZipFile("data/raw/FoodData_Central_branded_food_json_2026-04-30.zip")
lens=[]; agg=collections.Counter()
with zf.open(zf.namelist()[0]) as fh:
    for food in ijson.items(fh,"BrandedFoods.item"):
        c,f,s=parse_fdc_ingredients(food.get("ingredients")); lens.append(len(f))
        for k,v in s.items():
            if isinstance(v,bool): agg[k]+=int(v)
            elif k!="n_before_cap": agg[k]+=v
out["fdc"]=summ(lens,agg); print("fdc",out["fdc"],flush=True)
json.dump(out,open("manifests/parse_diagnostics_draft0.json","w"),indent=1)
