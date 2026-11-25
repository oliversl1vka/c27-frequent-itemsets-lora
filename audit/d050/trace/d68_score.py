"""D011-68 pre-specified scoring (aggregates only; no gold/answers/think text printed). Unchanged D011-63 extract +
primary_analysis.contrast. P1 RT_s1-R0M_s1 (draw0); secondary R0M_s1-R0_s1; P2 RT_s2-R0_s2 (draw1); D011-65 exclusion
sensitivity; pooled pairs; generation stats; RT_s2 trace adherence (trace_v1.adherence)."""
import glob,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A; from c27.trace_v1 import adherence
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1, f"expected exactly one {arm}_s{seed} run, got {len(g)}"
    return os.path.basename(g[0])
RUNS={"RT_s1":run("RT",1),"R0M_s1":run("R0M",1),"R0_s1":run("R0",1),"RT_s2":run("RT",2),"R0_s2":run("R0",2)}
pin=json.load(open(H+"/c27_ops/d68/RUNS.json"))  # orchestrator-recorded run dirs (Sonnet d068 #7)
assert all(pin.get(k)==v for k,v in RUNS.items()), "run dir pin mismatch"  # all five (Sonnet d068-b #1)
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
DRAW={"RT_s1":0,"R0M_s1":0,"R0_s1":0,"RT_s2":1,"R0_s2":1}
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=DRAW[k]) for k in RAW}
tab["base_d0"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0); tab["base_d1"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=1)
ids=tab["RT_s1"]["case_ids"]; assert len(ids)==193
assert all(tab[k]["n_missing_raw"]==0 for k in tab), "missing raw records"  # Sonnet d068 #6
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["RT_s1"]["cells"]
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
pairs={"P1_RT_s1_vs_R0M_s1":("RT_s1","R0M_s1"),"S_R0M_s1_vs_R0_s1":("R0M_s1","R0_s1"),"P2_RT_s2_vs_R0_s2":("RT_s2","R0_s2"),
       "RT_s2_vs_base_d1":("RT_s2","base_d1"),"R0M_s1_vs_base_d0":("R0M_s1","base_d0"),"RT_s1_vs_R0_s1":("RT_s1","R0_s1")}
out={"kind":"C27_D068_SCORES","runs":RUNS,"draws":DRAW,"case_id_digest":tab["RT_s1"]["case_id_digest"],
     "missing":{k:tab[k]["n_missing_raw"] for k in tab},"exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
     "primary":{n:con(a,b) for n,(a,b) in pairs.items()},
     "sensitivity_D065":{"n_excluded":keep.count(False),**{n:con(a,b,keep) for n,(a,b) in pairs.items()}}}
pa=[(x+y)/2 for x,y in zip(sc["RT_s1"],sc["RT_s2"])]; pb=[(x+y)/2 for x,y in zip(sc["R0_s1"],sc["R0_s2"])]
out["pooled_RT_vs_R0_mean_of_pairs"]={"mean_a":S.mean(pa),"mean_b":S.mean(pb),"contrast":A.contrast(pa,pb,cells=cells)}
gs={}
for k in RAW:
    rr=[json.load(open(os.path.join(RAW[k],f"{i}_{DRAW[k]}.json")))["rungs"]["32768"] for i in ids]
    gs[k]={"median_think_tokens":S.median(x["n_think_tokens"] for x in rr),"trace_truncated_rate":sum(x["trace_cap_hit"] for x in rr)/len(rr),
           "answer_cap_hit_rate":sum(x["cap_hit"] for x in rr)/len(rr),"parse_ok_rate":sum(x["parse_ok"] for x in rr)/len(rr),"loop_rate":sum(x["looped"] for x in rr)/len(rr)}
    if k=="RT_s2":
        td=f"{FT}/think/{RUNS['RT_s2']}"; ad=[]
        for i,x in zip(ids,rr):
            p=os.path.join(td,f"{i}_1_32768.txt")
            if not os.path.isfile(p): ad.append(None); continue
            pa_=A.parse_answer(x.get("answer") or ""); n=len(pa_) if pa_ is not None else None
            ad.append(adherence(open(p,encoding="utf-8").read(),n))
        got=[a for a in ad if a]
        # denominator = all 193 cases; missing text counts as non-adherent and invalidates the readout (Sonnet d068 #4/#5)
        gs[k]["trace_adherence"]={"n_cases":len(ids),"n_text":len(got),"n_missing_text":ad.count(None),"valid":ad.count(None)==0,
            "grammar_ok_rate":sum(a["grammar_ok"] for a in got)/len(ids),"total_consistent_rate":sum(a["total_consistent"] for a in got)/len(ids)}
ta=gs["RT_s2"]["trace_adherence"]
if not ta["valid"]: ta["grammar_ok_rate"]=ta["total_consistent_rate"]=None; ta["status"]="UNREPORTED (missing text)"  # Sonnet d068-b #2
out["generation_stats"]=gs
P1=out["primary"]["P1_RT_s1_vs_R0M_s1"]["contrast"]; P2=out["primary"]["P2_RT_s2_vs_R0_s2"]["contrast"]
SM=out["primary"]["S_R0M_s1_vs_R0_s1"]["contrast"]
if SM["ci95"]["hi"]<0: p1="uninterpretable_as_step_only (R0M degraded vs R0_s1)"
elif P1["estimate"]<=0.109 and P1["ci95"]["hi"]<0.218: p1="step_count_explains_gain"
elif P1["ci95"]["lo"]>0 and P1["estimate"]>=0.109: p1="step_count_does_not_explain_gain"
else: p1="inconclusive"
out["noise_reference_R0_s1_vs_R0_s2"]={"mean_s1":S.mean(sc["R0_s1"]),"mean_s2":S.mean(sc["R0_s2"]),"diff":S.mean(sc["R0_s1"])-S.mean(sc["R0_s2"]),
  "note":"different training seed AND different DEV draw; only available run-to-run reference"}
out["pre_declared_readings"]={"P1":p1,"P2_rt_gain_replicates":bool(P2["ci95"]["lo"]>0)}
o=H+"/c27_ops/d68/D68_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact_all_mean":out["exact_all_mean"],"readings":out["pre_declared_readings"]}))
