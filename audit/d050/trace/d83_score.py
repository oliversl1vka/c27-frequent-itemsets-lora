"""D011-83 E4 seed-2 scoring.
Primary: E4_s2-E6_s2 (epochs/steps at the frozen E6 16k mix, seed 2).
Descriptive: E4_s2-E4_s1 two-sided.
Additional: E7_s2-E4_s2 two-sided (approx. step-matched n-read at seed 2; pool/slot confounds remain);
E4_pooled-E6_pooled (never headlined if primary fails same direction); E4_s2-base (non-confirmatory).
D065 on all. Aggregates only. Exploratory / outcome-aware."""
import glob,hashlib,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E4_s2":run("E4",2),"E4_s1":run("E4",1),"E7_s1":run("E7",1),"E7_s2":run("E7",2),"E6_s1":run("E6",1),"E6_s2":run("E6",2)}
pin=json.load(open(H+"/c27_ops/d83/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E4_s1"]=="E4_s1_20261112_143748"
assert RUNS["E7_s1"]=="E7_s1_20261111_104432"
assert RUNS["E7_s2"]=="E7_s2_20261112_004127"
assert RUNS["E6_s1"]=="E6_s1_20261110_202755"
assert RUNS["E6_s2"]=="E6_s2_20261111_033917"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E4_s2"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E4_s2"]["cells"]
sc["E4_pooled"]=[(a+b)/2 for a,b in zip(sc["E4_s1"],sc["E4_s2"])]
sc["E7_pooled"]=[(a+b)/2 for a,b in zip(sc["E7_s1"],sc["E7_s2"])]
sc["E6_pooled"]=[(a+b)/2 for a,b in zip(sc["E6_s1"],sc["E6_s2"])]
D82_PATH=H+"/c27_ops/d82/D82_SCORES.json"
D82_SHA="342b9db697b59348e8f6e132613a4cf3759c2edc57f23340b3d169f0f2405a12"
assert hashlib.sha256(open(D82_PATH,"rb").read()).hexdigest()==D82_SHA
d82=json.load(open(D82_PATH))
assert abs(S.mean(sc["E4_s1"]) - d82["exact_all_mean"]["E4_s1"])<1e-15
assert abs(S.mean(sc["E7_s1"]) - d82["exact_all_mean"]["E7_s1"])<1e-15
assert abs(S.mean(sc["E7_s2"]) - d82["exact_all_mean"]["E7_s2"])<1e-15
assert abs(S.mean(sc["E6_s1"]) - d82["exact_all_mean"]["E6_s1"])<1e-15
assert abs(S.mean(sc["E6_s2"]) - d82["exact_all_mean"]["E6_s2"])<1e-15
assert abs(S.mean(sc["E7_pooled"]) - d82["exact_all_mean"]["E7_pooled"])<1e-15
assert abs(S.mean(sc["E6_pooled"]) - d82["exact_all_mean"]["E6_pooled"])<1e-15
assert abs(S.mean(sc["E4_s1"]) - 168/193)<1e-15
assert abs(S.mean(sc["E7_s2"]) - 168/193)<1e-15
assert abs(S.mean(sc["E7_s1"]) - 166/193)<1e-15
assert abs(S.mean(sc["E6_s1"]) - 152/193)<1e-15
assert abs(S.mean(sc["E6_s2"]) - 158/193)<1e-15
assert abs(S.mean(sc["base"]) - 124/193)<1e-15
assert abs(S.mean(sc["E7_pooled"]) - 167/193)<1e-15
assert abs(S.mean(sc["E6_pooled"]) - 155/193)<1e-15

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
prim=con("E4_s2","E6_s2")
vs_s1=con("E4_s2","E4_s1",alternative="two-sided")
vs_e7s2=con("E7_s2","E4_s2",alternative="two-sided")
pooled=con("E4_pooled","E6_pooled")
vs_base=con("E4_s2","base")
out={"kind":"C27_D083_E4S2_SCORES","runs":RUNS,"observed_steps":observed_steps,
 "exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E4_s2_vs_E6_s2":prim,
 "descriptive_E4_s2_vs_E4_s1":vs_s1,
 "additional_E7_s2_vs_E4_s2":vs_e7s2,
 "additional_E4_pooled_vs_E6_pooled":pooled,
 "additional_E4_s2_vs_base":vs_base,
 "sensitivity_D065":{"n_excluded":keep.count(False),
                     "E4_s2_vs_E6_s2":con("E4_s2","E6_s2",keep),
                     "E4_s2_vs_E4_s1":con("E4_s2","E4_s1",keep,alternative="two-sided"),
                     "E7_s2_vs_E4_s2":con("E7_s2","E4_s2",keep,alternative="two-sided"),
                     "E4_pooled_vs_E6_pooled":con("E4_pooled","E6_pooled",keep),
                     "E4_s2_vs_base":con("E4_s2","base",keep)},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab",
         "mix_sha256":"24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd",
         "e7_mix_sha256":"37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927",
         "train_real_sha256":"1a24d166b1da7aea50da08d4825987c96c8d28e0719e95bda02e6656b98f22af",
         "e4_s1_train_real_sha256":"431523ffa2ee73f3513f7c199cbb6ef42b455b6160c85282bea76b9ce038f8a7",
         "max_len":24576,"lr":2e-4,"n_examples":16000,"epochs":4,"synthetic_frac":0.20,
         "seed":2,"e4_vs_e6_epochs":"4 vs 2 on the same 16k mix",
         "e4_s1_run":"E4_s1_20261112_143748",
         "e7_s1_run":"E7_s1_20261111_104432","e7_s2_run":"E7_s2_20261112_004127",
         "e6_s1_run":"E6_s1_20261110_202755","e6_s2_run":"E6_s2_20261111_033917",
         "base_run":"d50_20261104_174758",
         "d82_scores_sha256":"342b9db697b59348e8f6e132613a4cf3759c2edc57f23340b3d169f0f2405a12",
         "baseline":"E4"},
 "note":"Exploratory post-plan A/B (D011-83), not a star arm and not R* selection. E4 seed-2 replicate of the D011-82 steps-matched control: the frozen E6 16k/20% c27gen mix (sha 24db6264..., pool 7fd19850...), lr 2e-4, trace_v1, max_len 24576, 4 epochs, with only the training seed changed to 2. No new mix or pool work. Primary reading is E4_s2 vs E6_s2 on DEV 193 x draw 0 at B*=32768 (one-sided greater): this is the seed-2 training-duration contrast at a fixed 16k mix, the direct replicate of the registered D011-82 primary (E4_s1 vs E6_s1). Vs base is additional and non-confirmatory because E4_s1 already treated it that way (a positive result is expected given that both E6 seeds already beat base). Descriptive: E4_s2 vs E4_s1 is a two-sided seed difference, not a one-factor improvement claim. Additional: E7_s2 vs E4_s2 is a two-sided data-size contrast at seed 2 and still carries the D011-80 pool-extension and slot-re-derivation confounds; do not call a residual a pure n effect; call it approximately step-matched only if the recorded observed_steps support it (E4_s1 was 925 vs E7 928); it is two-sided because the D011-82 reading was equivalence, not a predicted E7 gain (outcome-aware). Additional: pooled E4 vs pooled E6 is not independent of outcome-aware E4_s1 and is never headlined if E4_s2 vs E6_s2 fails to show a gain in the same direction. This arm was chosen after E4_s1 beat E6_s1 (outcome-aware), following the established seed-2-after-baseline-win pattern; 6 epochs and E5 were not chosen. Step count is not asserted: E4_s1 recorded 925 steps with warmup 28; seed 2 may differ slightly; the score script only records observed_steps from metrics.jsonl. CIs cover case sampling only. Two seeds do not estimate a full seed-variance component. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST. Not token-matched in unique rows."}
o=H+"/c27_ops/d83/D83_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],
                  "s2_vs_s1":vs_s1["contrast"]["estimate"],"e7s2_vs_e4s2":vs_e7s2["contrast"]["estimate"],
                  "pooled":pooled["contrast"]["estimate"],"vs_base":vs_base["contrast"]["estimate"],
                  "observed_steps":observed_steps}))
