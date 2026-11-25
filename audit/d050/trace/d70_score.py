"""D011-70 S3 scoring. Co-primary A: S3-R0_s1; co-primary B: S3-RT_s1; secondary S3-base. Aggregates only."""
import glob,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"S3_s1":run("S3",1),"R0_s1":run("R0",1),"RT_s1":run("RT",1)}
pin=json.load(open(H+"/c27_ops/d70/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["S3_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["S3_s1"]["cells"]
fl=json.load(open(H+"/c27_ops/d65/D65_CONTAM.json"))["flag_rule"]["flagged"]; fx=set()
for g in fl:
    if g.get("role")=="dev":
        for c in g.get("case_ids") or []: fx.add(str(c)); fx.add(DD.sha16(str(c)))
keep=[i not in fx for i in ids]
def con(a,b,mask=None):
    ix=[i for i in range(len(ids)) if mask is None or mask[i]]
    x=[sc[a][i] for i in ix]; y=[sc[b][i] for i in ix]
    return {"n":len(x),"mean_a":S.mean(x),"mean_b":S.mean(y),"contrast":A.contrast(x,y,cells=[cells[i] for i in ix]),
            "discordant_a_only":sum(p>q for p,q in zip(x,y)),"discordant_b_only":sum(p<q for p,q in zip(x,y))}
out={"kind":"C27_D070_S3_SCORES","runs":RUNS,"exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "co_primary_A_S3_vs_R0":con("S3_s1","R0_s1"),"co_primary_B_S3_vs_RT":con("S3_s1","RT_s1"),
 "secondary_S3_vs_base":con("S3_s1","base"),
 "sensitivity_D065":{"n_excluded":keep.count(False),"S3_vs_R0":con("S3_s1","R0_s1",keep),"S3_vs_RT":con("S3_s1","RT_s1",keep)},
 "note":"A=combined format+scale; B=scale with format held. Identity S3-R0 ≈ (RT-R0)+(S3-RT)."}
o=H+"/c27_ops/d70/D70_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"A":out["co_primary_A_S3_vs_R0"]["contrast"]["estimate"],"B":out["co_primary_B_S3_vs_RT"]["contrast"]["estimate"]}))
