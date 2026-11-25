"""D011-72 S5 scoring. Primary: S5-RT_s1 (lr, format held). Secondary: S5-R0_s1, S5-base. D065 all three. Aggregates only."""
import glob,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"S5_s1":run("S5",1),"R0_s1":run("R0",1),"RT_s1":run("RT",1)}
pin=json.load(open(H+"/c27_ops/d72/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["S5_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["S5_s1"]["cells"]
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
prim=con("S5_s1","RT_s1"); vs_r0=con("S5_s1","R0_s1")
# Registered kill (plan §5): star arm > 2 SE below the mean of R0's 3 seeds after first eval.
# SE^2 = SE_case^2 + (4/3) sigma_train^2, sigma_train := max(sd(R0 s1,s2,s3), 0.02).
# SE_case from S5-R0_s1 95% CI half-width / 1.96. R0 seeds on paired draws 0/1/2 (disclosed approximation).
# Flag only: never deletes outputs or triggers retries.
r0m={}
for sd,di in ((1,0),(2,1),(3,2)):
    rr=run("R0",sd); t=DD.extract(CASES,f"{FT}/{rr}_B32768/raw",3,rungs=[32768],draw_index=di)
    assert t["n_missing_raw"]==0; r0m[f"R0_s{sd}"]=S.mean(t["scores"]["32768"])
r0_mean=S.mean(r0m.values()); sig=max(S.stdev(list(r0m.values())),0.02)
ci=vs_r0["contrast"]["ci95"]; se_case=(ci["hi"]-ci["lo"])/(2*1.96)
se=(se_case**2+(4/3)*sig**2)**0.5; s5=S.mean(sc["S5_s1"])
kill={"rule":"plan §5: star arm > 2 SE below mean(R0 s1..s3) after first evaluation",
      "R0_seed_means":r0m,"R0_mean":r0_mean,"sigma_train":sig,"se_case":se_case,"se":se,
      "S5":s5,"S5_minus_R0_mean":s5-r0_mean,"threshold":-2*se,"trips":bool(s5-r0_mean < -2*se)}
out={"kind":"C27_D072_S5_SCORES","runs":RUNS,"exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_S5_vs_RT":prim,"secondary_S5_vs_R0":vs_r0,"secondary_S5_vs_base":con("S5_s1","base"),
 "sensitivity_D065":{"n_excluded":keep.count(False),"S5_vs_RT":con("S5_s1","RT_s1",keep),
                     "S5_vs_R0":con("S5_s1","R0_s1",keep),"S5_vs_base":con("S5_s1","base",keep)},
 "kill_2se_below_R0_s1":kill,
 "note":"Primary S5-RT is an owner-approved format-held one-factor (lr) contrast on a single seed pair; not the SAP-A registered star comparison (that is vs R0). CIs cover case sampling only, not training-seed variance. S5-R0 and the plan-§5 kill flag are format+lr (R0 is original scratch); a trip/non-trip is not attributable to lr. sigma_train is context only, not a new threshold."}
o=H+"/c27_ops/d72/D72_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],"vs_R0":vs_r0["contrast"]["estimate"],"kill":kill["trips"],"sigma_train":kill["sigma_train"]}))
