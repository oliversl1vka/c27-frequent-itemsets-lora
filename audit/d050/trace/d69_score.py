"""D011-69 scoring (aggregates only). Unchanged D011-63 extract + contrast. P1s2 = RT_s2-R0M_s2 (draw1); secondary
R0M_s2-R0_s2; pooled two-seed mean of (RT-R0M) pairs; D011-65 exclusion sensitivity. Readings reuse D011-68 thresholds."""
import glob,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1, f"expected exactly one {arm}_s{seed}, got {len(g)}"
    return os.path.basename(g[0])
RUNS={"RT_s1":run("RT",1),"R0M_s1":run("R0M",1),"R0_s1":run("R0",1),"RT_s2":run("RT",2),"R0M_s2":run("R0M",2),"R0_s2":run("R0",2)}
pin=json.load(open(H+"/c27_ops/d69/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items()), "run dir pin mismatch"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
DRAW={"RT_s1":0,"R0M_s1":0,"R0_s1":0,"RT_s2":1,"R0M_s2":1,"R0_s2":1}
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=DRAW[k]) for k in RAW}
tab["base_d1"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=1)
ids=tab["RT_s2"]["case_ids"]; assert len(ids)==193
assert all(tab[k]["n_missing_raw"]==0 for k in tab), "missing raw"
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["RT_s2"]["cells"]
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
def reading(p1,sm):
    if sm["ci95"]["hi"]<0: return "uninterpretable_as_step_only (R0M degraded vs R0)"
    if p1["estimate"]<=0.109 and p1["ci95"]["hi"]<0.218: return "step_count_explains_gain"
    if p1["ci95"]["lo"]>0 and p1["estimate"]>=0.109: return "step_count_does_not_explain_gain"
    return "inconclusive"
pairs={"P1s2_RT_s2_vs_R0M_s2":("RT_s2","R0M_s2"),"S_R0M_s2_vs_R0_s2":("R0M_s2","R0_s2"),
       "R0M_s2_vs_base_d1":("R0M_s2","base_d1"),"RT_s2_vs_R0_s2":("RT_s2","R0_s2")}
out={"kind":"C27_D069_SCORES","runs":RUNS,"draws":DRAW,"case_id_digest":tab["RT_s2"]["case_id_digest"],
     "missing":{k:tab[k]["n_missing_raw"] for k in tab},"exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
     "primary":{n:con(a,b) for n,(a,b) in pairs.items()},
     "sensitivity_D065":{"n_excluded":keep.count(False),**{n:con(a,b,keep) for n,(a,b) in pairs.items()}}}
# pooled: case-wise mean of the two (RT-R0M) pair diffs, and of the two (R0M-R0) diffs
rt_r0m=[(sc["RT_s1"][i]-sc["R0M_s1"][i]+sc["RT_s2"][i]-sc["R0M_s2"][i])/2 for i in range(193)]
r0m_r0=[(sc["R0M_s1"][i]-sc["R0_s1"][i]+sc["R0M_s2"][i]-sc["R0_s2"][i])/2 for i in range(193)]
zeros=[0.0]*193
out["pooled"]={"RT_minus_R0M_mean_of_pairs":{"mean":S.mean(rt_r0m),"contrast":A.contrast(rt_r0m,zeros,cells=cells)},
               "R0M_minus_R0_mean_of_pairs":{"mean":S.mean(r0m_r0),"contrast":A.contrast(r0m_r0,zeros,cells=cells)}}
P1=out["primary"]["P1s2_RT_s2_vs_R0M_s2"]["contrast"]; SM=out["primary"]["S_R0M_s2_vs_R0_s2"]["contrast"]
P1p=out["pooled"]["RT_minus_R0M_mean_of_pairs"]["contrast"]; SMp=out["pooled"]["R0M_minus_R0_mean_of_pairs"]["contrast"]
out["pre_declared_readings"]={"P1s2_primary":reading(P1,SM),
  "pooled_RT_minus_R0M_secondary":reading(P1p,SMp),
  "note":"primary = P1s2 only; pooled is secondary/descriptive (Haiku d069). Thresholds 0.109/0.218 from RT1; D011-68 P1 result known when D011-69 written."}
gs={}
for k in ("R0M_s2","RT_s2","R0_s2"):
    rr=[json.load(open(os.path.join(RAW[k],f"{i}_{DRAW[k]}.json")))["rungs"]["32768"] for i in ids]
    gs[k]={"median_think_tokens":S.median(x["n_think_tokens"] for x in rr),"trace_truncated_rate":sum(x["trace_cap_hit"] for x in rr)/len(rr),
           "answer_cap_hit_rate":sum(x["cap_hit"] for x in rr)/len(rr),"parse_ok_rate":sum(x["parse_ok"] for x in rr)/len(rr)}
out["generation_stats"]=gs
o=H+"/c27_ops/d69/D69_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact_all_mean":out["exact_all_mean"],"readings":out["pre_declared_readings"]}))
