"""D011-67 RT pilot scoring. Unchanged D011-63 extract (dev_dryrun.extract) + primary_analysis.contrast; draw 0 for RT,
R0_s1 and base (seed-paired). Aggregates only (no gold/answers printed). Pre-registered readouts (D011-67 §4) + registered
D011-65 exclusion sensitivity (flagged DEV case ids removed; primary keeps all)."""
import json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
RAW={"RT":FT+"/RT_s1_20261108_190124_B32768/raw","R0_s1":FT+"/R0_s1_20261105_155551_B32768/raw","base":H+"/c27_runs/base_eval/d50_20261104_174758/raw"}
tab={k:DD.extract(CASES,v,3,rungs=[32768],draw_index=0) for k,v in RAW.items()}
for k in tab: A.require_aligned(tab["RT"]["case_ids"],tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["RT"]["cells"]
def con(a,b,keep=None):
    ia=[i for i in range(len(sc[a])) if keep is None or keep[i]]
    x=[sc[a][i] for i in ia]; y=[sc[b][i] for i in ia]; c=[cells[i] for i in ia]
    r=A.contrast(x,y,cells=c); n01=sum(1 for p,q in zip(x,y) if p>q); n10=sum(1 for p,q in zip(x,y) if p<q)
    return {"n":len(x),"mean_a":S.mean(x),"mean_b":S.mean(y),"contrast":r,"discordant_a_only":n01,"discordant_b_only":n10}
out={"kind":"C27_D067_RT_PILOT_SCORES","bstar":32768,"draw_index":0,"case_id_digest":tab["RT"]["case_id_digest"],
 "missing":{k:tab[k]["n_missing_raw"] for k in tab},"exact_all_mean":{k:S.mean(sc[k]) for k in sc},
 "RT_vs_R0s1":con("RT","R0_s1"),"RT_vs_base":con("RT","base"),"R0s1_vs_base":con("R0_s1","base")}
recs={}
for k,v in RAW.items():
    rr=[json.load(open(os.path.join(v,f"{key}_0.json")))["rungs"]["32768"] for key in tab["RT"]["case_ids"]]
    recs[k]={"median_think_tokens":S.median(x["n_think_tokens"] for x in rr),"mean_think_tokens":S.mean(x["n_think_tokens"] for x in rr),
      "trace_truncated_rate":sum(x["trace_cap_hit"] for x in rr)/len(rr),"natural_finish_rate":sum(x["natural_finish"] for x in rr)/len(rr),
      "answer_cap_hit_rate":sum(x["cap_hit"] for x in rr)/len(rr),"parse_ok_rate":sum(x["parse_ok"] for x in rr)/len(rr),"loop_rate":sum(x["looped"] for x in rr)/len(rr)}
out["generation_stats"]=recs
fl=json.load(open(H+"/c27_ops/d65/D65_CONTAM.json"))["flag_rule"]["flagged"]
ids=set()
for g in fl:
    if g.get("role")=="dev":
        for c in g.get("case_ids") or []: ids.add(str(c)); ids.add(DD.sha16(str(c)))
keep=[k not in ids for k in tab["RT"]["case_ids"]]
out["sensitivity_D065_exclude_flagged_dev"]={"n_flagged_dev_groups":sum(1 for g in fl if g.get("role")=="dev"),"n_excluded_cases":keep.count(False),
 "RT_vs_R0s1":con("RT","R0_s1",keep),"RT_vs_base":con("RT","base",keep)}
o=H+"/c27_ops/d67/D67_RT_SCORES.json"; json.dump(out,open(o,"w"),indent=1,default=str); print(json.dumps(out,default=str)[:4000])
