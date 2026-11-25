"""D011-77 E2 scoring. Primary: E2-E1_s1 (8k vs 4k, E1 baseline held).
Secondary: E2-base. D065 both. Aggregates only. Exploratory / outcome-aware."""
import glob,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E2_s1":run("E2",1),"E1_s1":run("E1",1)}
pin=json.load(open(H+"/c27_ops/d77/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E1_s1"]=="E1_s1_20261110_134315"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E2_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E2_s1"]["cells"]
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
prim=con("E2_s1","E1_s1"); vs_base=con("E2_s1","base")
out={"kind":"C27_D077_E2_SCORES","runs":RUNS,"exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E2_vs_E1":prim,"secondary_E2_vs_base":vs_base,
 "sensitivity_D065":{"n_excluded":keep.count(False),"E2_vs_E1":con("E2_s1","E1_s1",keep),
                     "E2_vs_base":con("E2_s1","base",keep)},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8",
         "mix_sha256":"4a070e1b6264e2011f874b21e98944edf7c608300a168c23fff2e1648178a3f3",
         "s6_mix_sha256":"516aea3dd5a1284c499fc0ea13b7d4e7cbc859680df1ad8f9d77b785d6c82c5b",
         "train_real_sha256":"9d7446439f1c732366a7627648f3097a8099bfc5ce146f7ab3db0838a64c0630",
         "max_len":24576,"lr":2e-4,"n_examples":8000,"baseline":"E1"},
 "note":"Exploratory post-plan A/B (D011-77), not a star arm and not R* selection. Primary E2-E1 is nominally one-factor (n=8000 vs 4000) on the E1 baseline (S6 mix recipe, lr 2e-4, 20% c27gen, trace_v1, 2 epochs, seed 1). It is not a pure n contrast: replacement slots are re-derived over 8000 indices (the 8k mix is not a row-wise superset of the 4k S6/E1 mix), packing at fixed epochs implies about 2x optimizer steps, and the length tail is longer (17 of 8000 rows exceed RT inferred max_len 4729: 16 c27gen, 1 kept real; 0 exceed 24576). Do not exclude or stratify on those 17 rows afterwards except as a labelled exploratory look. Because 4729 is the RT cap and E1/E2 run at max_len 24576, no rows are dropped. The queue was revised after E1 scores (outcome-aware): the baseline for later arms is the E1 config, not the original S6 config. The 4k real selection is a rank prefix of the 8k selection and the S6 800 synth rows are a subset of the 1600. CIs cover case sampling only, not training-seed variance. Not token-matched. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST."}
o=H+"/c27_ops/d77/D77_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],"vs_base":vs_base["contrast"]["estimate"]}))
