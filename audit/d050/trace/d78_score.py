"""D011-78 E6 scoring. Primary: E6-E2_s1 (16k vs 8k, E2 baseline held).
Secondary: E6-base. D065 both. Aggregates only. Exploratory / outcome-aware."""
import glob,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E6_s1":run("E6",1),"E2_s1":run("E2",1)}
pin=json.load(open(H+"/c27_ops/d78/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E2_s1"]=="E2_s1_20261110_160811"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E6_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E6_s1"]["cells"]
d77=json.load(open(H+"/c27_ops/d77/D77_SCORES.json"))
assert abs(S.mean(sc["E2_s1"]) - d77["exact_all_mean"]["E2_s1"])<1e-15
assert abs(S.mean(sc["E2_s1"]) - 131/193)<1e-15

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
prim=con("E6_s1","E2_s1"); vs_base=con("E6_s1","base")
out={"kind":"C27_D078_E6_SCORES","runs":RUNS,"exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E6_vs_E2":prim,"secondary_E6_vs_base":vs_base,
 "sensitivity_D065":{"n_excluded":keep.count(False),"E6_vs_E2":con("E6_s1","E2_s1",keep),
                     "E6_vs_base":con("E6_s1","base",keep)},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "old_pool_sha256":"f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8",
         "pool_sha256":"7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab",
         "mix_sha256":"24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd",
         "e2_mix_sha256":"4a070e1b6264e2011f874b21e98944edf7c608300a168c23fff2e1648178a3f3",
         "train_real_sha256":"55cc8fa23ebc93c60fe36a13ece71890a230e209d9dcecfac9b32f49ff4d9159",
         "max_len":24576,"lr":2e-4,"n_examples":16000,"baseline":"E2"},
 "note":"Exploratory post-plan A/B (D011-78), not a star arm and not R* selection. Primary E6-E2 is nominally one-factor (n=16000 vs 8000) on the E2 baseline (20% c27gen, lr 2e-4, trace_v1, 2 epochs, seed 1). It is not a pure n contrast: replacement slots are re-derived over 16000 indices, so the 8k mix is not a position-wise prefix of the 16k mix (all 1600 E2 synth rows move index), even though as a set every E2 mix row is present (0 of E2's 6400 real rows absent), packing at fixed epochs implies about 2x optimizer steps, and the length tail is longer (32 of 16000 rows exceed RT inferred max_len 4729: 29 c27gen, 3 kept real; 0 exceed 24576). Do not exclude or stratify on those 32 rows afterwards except as a labelled exploratory look. Because 4729 is the RT cap and E2/E6 run at max_len 24576, no rows are dropped. The D074 pool was extended from 2000 to 4000 by continuing the frozen seed walk from 10002233; the original 2000 rows are a byte-identical prefix. E2's 1600 synth rows are a subset of the 3200 (0 evicted). The 16k real selection is a rank prefix of 4k then 8k. The parent 16k selection includes both copies of one duplicated case_sha256 (identical messages, different family_hash), so unique case_sha256 is 15999 of 16000 rows; this was disclosed and not used to drop or retune. The baseline was revised to E2 after E2 scores (outcome-aware). The arm was chosen after those scores, with pplx-decider-v1.2 Q1 E6_16k p=0.979. CIs cover case sampling only, not training-seed variance. Not token-matched. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST."}
o=H+"/c27_ops/d78/D78_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],"vs_base":vs_base["contrast"]["estimate"]}))
