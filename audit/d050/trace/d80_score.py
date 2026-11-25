"""D011-80 E7 scoring. Primary: E7-E6_s1 (32k vs 16k, E6 baseline held, seed 1).
Secondary: E7-base. Additional exploratory: E7 vs E6_s2 and vs pooled s1+s2.
D065 on primary and vs base. Aggregates only. Exploratory / outcome-aware."""
import glob,hashlib,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E7_s1":run("E7",1),"E6_s1":run("E6",1),"E6_s2":run("E6",2)}
pin=json.load(open(H+"/c27_ops/d80/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E6_s1"]=="E6_s1_20261110_202755"
assert RUNS["E6_s2"]=="E6_s2_20261111_033917"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E7_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E7_s1"]["cells"]
sc["E6_pooled"]=[(a+b)/2 for a,b in zip(sc["E6_s1"],sc["E6_s2"])]
D79_PATH=H+"/c27_ops/d79/D79_SCORES.json"
D79_SHA="a9d67082b1b7e678a5dc9329954068757168794496588d145b57e0f79b33649d"
assert hashlib.sha256(open(D79_PATH,"rb").read()).hexdigest()==D79_SHA
d79=json.load(open(D79_PATH))
assert abs(S.mean(sc["E6_s1"]) - d79["exact_all_mean"]["E6_s1"])<1e-15
assert abs(S.mean(sc["E6_s2"]) - d79["exact_all_mean"]["E6_s2"])<1e-15
assert abs(S.mean(sc["E6_s1"]) - 152/193)<1e-15
assert abs(S.mean(sc["E6_s2"]) - 158/193)<1e-15
assert abs(S.mean(sc["base"]) - 124/193)<1e-15

fl=json.load(open(H+"/c27_ops/d65/D65_CONTAM.json"))["flag_rule"]["flagged"]; fx=set()
for g in fl:
    if g.get("role")=="dev":
        for c in g.get("case_ids") or []: fx.add(str(c)); fx.add(DD.sha16(str(c)))
keep=[i not in fx for i in ids]
def con(a,b,mask=None,alternative="greater"):
    ix=[i for i in range(len(ids)) if mask is None or mask[i]]
    x=[sc[a][i] for i in ix]; y=[sc[b][i] for i in ix]
    return {"n":len(x),"mean_a":S.mean(x),"mean_b":S.mean(y),
            "contrast":A.contrast(x,y,cells=[cells[i] for i in ix],alternative=alternative),
            "discordant_a_only":sum(p>q for p,q in zip(x,y)),"discordant_b_only":sum(p<q for p,q in zip(x,y))}
def n_steps(run):
    path=H+f"/c27_runs/real/{run}/metrics.jsonl"
    return sum(1 for l in open(path) if l.strip() and json.loads(l).get("event")=="step")
observed_steps={k:n_steps(v) for k,v in RUNS.items()}
prim=con("E7_s1","E6_s1")
vs_base=con("E7_s1","base")
vs_s2=con("E7_s1","E6_s2")
vs_pooled=con("E7_s1","E6_pooled")
out={"kind":"C27_D080_E7_SCORES","runs":RUNS,"observed_steps":observed_steps,
 "exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E7_vs_E6_s1":prim,
 "secondary_E7_vs_base":vs_base,
 "additional_E7_vs_E6_s2":vs_s2,
 "additional_E7_vs_E6_pooled":vs_pooled,
 "sensitivity_D065":{"n_excluded":keep.count(False),
                     "E7_vs_E6_s1":con("E7_s1","E6_s1",keep),
                     "E7_vs_base":con("E7_s1","base",keep),
                     "E7_vs_E6_s2":con("E7_s1","E6_s2",keep),
                     "E7_vs_E6_pooled":con("E7_s1","E6_pooled",keep)},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "old_pool_sha256":"7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab",
         "pool_sha256":"0a1628ea900b7f4b32a1e981590cabb11334e8f76c0a081c30077ab7f2771048",
         "mix_sha256":"37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927",
         "e6_mix_sha256":"24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd",
         "train_real_sha256":"3da740fdf2d4fea2df7df3ffa35a25184c612166e6153fe95442dea64bc9d55b",
         "max_len":24576,"lr":2e-4,"n_examples":32000,"epochs":2,"synthetic_frac":0.20,
         "seed":1,"e6_s1_run":"E6_s1_20261110_202755","e6_s2_run":"E6_s2_20261111_033917",
         "base_run":"d50_20261104_174758",
         "d79_scores_sha256":"a9d67082b1b7e678a5dc9329954068757168794496588d145b57e0f79b33649d",
         "baseline":"E6"},
 "note":"Exploratory post-plan A/B (D011-80), not a star arm and not R* selection. Primary E7-E6_s1 is the registered n=32000 vs 16000 contrast on the E6 baseline (20% c27gen, lr 2e-4, trace_v1, 2 epochs, seed 1, max_len 24576). It is not a pure one-factor n contrast: replacement slots are re-derived over 32000 indices, so the 16k mix is not a position-wise prefix of the 32k mix and is not a set subset (70 of E6's 16000 mix rows are absent: 55 kept real and 15 synth). 15 of E6's 3200 synth rows were evicted by new pool rows. Packing at fixed epochs implies about 2x optimizer steps. The length tail is disclosed separately and was not used to drop or retune. The D078 pool was extended from 4000 to 8000 by continuing the frozen seed walk from 10004468; the original 4000 rows (and the D074 2000-row prefix) are byte-identical. The 16k real selection is a rank prefix of 32k. The parent 32k selection has 31999 unique case_sha256 of 32000 rows (the same one duplicated pair as in 16k); this was disclosed and not used to drop or retune. The baseline was revised to E6 after E6_s2 replicated the vs-base result (outcome-aware). Additional E7 vs E6_s2 and vs the case-level E6 s1+s2 pool, and the secondary vs base, are non-confirmatory. A gain on this single seed supports 32k on seed 1 on this DEV draw, not a general 32k effect. CIs cover case sampling only, not training-seed variance. The ~2x step count is a disclosed confound and is not asserted. Not token-matched. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST. Step count is not asserted: E6_s1 recorded 462 steps, E7 is expected around 924."}
o=H+"/c27_ops/d80/D80_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],
                  "vs_base":vs_base["contrast"]["estimate"]}))
