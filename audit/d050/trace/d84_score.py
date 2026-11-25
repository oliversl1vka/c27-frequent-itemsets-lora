"""D011-84 E8 seed-1 scoring.
Primary: E8_s1-E4_s1 one-sided greater (epochs 4→6 plus the schedule that follows, frozen E6 16k mix, seed 1).
Descriptive: E8_s1-E4_s1 two-sided, reported alongside the primary (pre-declared overfit/plateau read).
Additional: E8_s1-E6_s1 (epochs 2→6, same mix, seed-matched, not the incremental primary);
E8_s1-E6_pooled; E8_s1 vs E7_s1/E7_s2/E7_pooled two-sided (not step-matched; no predicted direction);
E8_s1-base (non-confirmatory). D065 on all. Aggregates only. Exploratory / outcome-aware.
E4_s2 is not scored: that run failed mid-training and was not retried."""
import glob,hashlib,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E8_s1":run("E8",1),"E4_s1":run("E4",1),"E7_s1":run("E7",1),"E7_s2":run("E7",2),"E6_s1":run("E6",1),"E6_s2":run("E6",2)}
pin=json.load(open(H+"/c27_ops/d84/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E4_s1"]=="E4_s1_20261112_143748"
assert RUNS["E7_s1"]=="E7_s1_20261111_104432"
assert RUNS["E7_s2"]=="E7_s2_20261112_004127"
assert RUNS["E6_s1"]=="E6_s1_20261110_202755"
assert RUNS["E6_s2"]=="E6_s2_20261111_033917"
# Do not glob or require E4_s2: that rundir exists, failed mid-training, and must stay untouched.
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E8_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E8_s1"]["cells"]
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
prim=con("E8_s1","E4_s1")
vs_e4_two=con("E8_s1","E4_s1",alternative="two-sided")
vs_e6s1=con("E8_s1","E6_s1")
vs_e6p=con("E8_s1","E6_pooled")
vs_e7s1=con("E8_s1","E7_s1",alternative="two-sided")
vs_e7s2=con("E8_s1","E7_s2",alternative="two-sided")
vs_e7p=con("E8_s1","E7_pooled",alternative="two-sided")
vs_base=con("E8_s1","base")
out={"kind":"C27_D084_E8S1_SCORES","runs":RUNS,"observed_steps":observed_steps,
 "exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E8_s1_vs_E4_s1":prim,
 "descriptive_E8_s1_vs_E4_s1_twosided":vs_e4_two,
 "additional_E8_s1_vs_E6_s1":vs_e6s1,
 "additional_E8_s1_vs_E6_pooled":vs_e6p,
 "additional_E8_s1_vs_E7_s1":vs_e7s1,
 "additional_E8_s1_vs_E7_s2":vs_e7s2,
 "additional_E8_s1_vs_E7_pooled":vs_e7p,
 "additional_E8_s1_vs_base":vs_base,
 "sensitivity_D065":{"n_excluded":keep.count(False),
                     "E8_s1_vs_E4_s1":con("E8_s1","E4_s1",keep),
                     "E8_s1_vs_E4_s1_twosided":con("E8_s1","E4_s1",keep,alternative="two-sided"),
                     "E8_s1_vs_E6_s1":con("E8_s1","E6_s1",keep),
                     "E8_s1_vs_E6_pooled":con("E8_s1","E6_pooled",keep),
                     "E8_s1_vs_E7_s1":con("E8_s1","E7_s1",keep,alternative="two-sided"),
                     "E8_s1_vs_E7_s2":con("E8_s1","E7_s2",keep,alternative="two-sided"),
                     "E8_s1_vs_E7_pooled":con("E8_s1","E7_pooled",keep,alternative="two-sided"),
                     "E8_s1_vs_base":con("E8_s1","base",keep)},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab",
         "mix_sha256":"24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd",
         "e7_mix_sha256":"37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927",
         "train_real_sha256":"1d2dd42b7ed0cbbd19e0f509cdcbf38e2e1cac03bc58009b99782e67044ab8fc",
         "e4_s1_train_real_sha256":"431523ffa2ee73f3513f7c199cbb6ef42b455b6160c85282bea76b9ce038f8a7",
         "max_len":24576,"lr":2e-4,"n_examples":16000,"epochs":6,"synthetic_frac":0.20,
         "seed":1,"e8_vs_e4_epochs":"6 vs 4 on the same 16k mix",
         "e4_s1_run":"E4_s1_20261112_143748",
         "e7_s1_run":"E7_s1_20261111_104432","e7_s2_run":"E7_s2_20261112_004127",
         "e6_s1_run":"E6_s1_20261110_202755","e6_s2_run":"E6_s2_20261111_033917",
         "base_run":"d50_20261104_174758",
         "d82_scores_sha256":"342b9db697b59348e8f6e132613a4cf3759c2edc57f23340b3d169f0f2405a12",
         "baseline":"E4_s1",
         "e4_s2":"not scored; TRAINING_FAILED_INFRA_SUSPECTED; rundir left untouched"},
 "note":"Exploratory post-plan A/B (D011-84), not a star arm and not R* selection. E8 is 6 epochs on the frozen E6 16k/20% c27gen mix (sha 24db6264..., pool 7fd19850...), lr 2e-4, trace_v1, max_len 24576, LoRA r=32, seed 1. The only registered factor vs E4 is epochs 4→6 (training duration, with schedule consequences: warmup is 0.03 of total_steps and will be longer than E4's 28; the LR-decay length scales with total_steps; epochs 5–6 are seed+epoch shuffles). No new mix or pool work. Primary reading is E8_s1 vs E4_s1 on DEV 193 x draw 0 at B*=32768 (one-sided greater): epochs 4→6 plus the schedule that follows from it (warmup 0.03 of total_steps; LR decay scales; epochs 5–6 are shuffles). A descriptive two-sided E8_s1 vs E4_s1 is reported alongside. Pre-declared reading of that two-sided contrast: a 95% CI entirely below 0 is a drop consistent with overfit (or another harm from further repetition); the one-sided primary being non-significant is not, by itself, an overfit finding. Equivalence at the campaign SESOI is a plateau read. A two-sided result that is neither significant nor equivalent nor entirely below 0 is inconclusive: no overfit or plateau claim. A significant one-sided primary is the primary win, with the two-sided CI still reported. Additional E8_s1 vs E6_s1 is the same mix at epochs 2→6 and is not the incremental primary. E8 vs E7 contrasts are two-sided and are not step-matched (E8 is expected near ~1387 steps vs E7's 928); they still carry the D011-80 pool/slot confounds; do not call a residual a pure n effect. Vs base is additional and non-confirmatory. E4_s2 produced no scores (infra-suspected failure at step 917/924) and is not retried or resumed; it is not in this score file. This arm was chosen after E4_s1 beat E6_s1 and after E7 vs E4 was equivalent, and after Oliver had not answered the D011-83 no-retry widget for ~40 h (outcome-aware). Step count is not asserted: E4_s1 recorded 925 steps; E8 may differ slightly from 6/4 of that; the score script only records observed_steps from metrics.jsonl. CIs cover case sampling only. One seed does not estimate a seed-variance component. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST. Not token-matched in unique rows (further repetition of the same 16k mix)."}
o=H+"/c27_ops/d84/D84_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],
                  "vs_e4_two":vs_e4_two["contrast"]["estimate"],
                  "vs_e6s1":vs_e6s1["contrast"]["estimate"],"vs_e6p":vs_e6p["contrast"]["estimate"],
                  "vs_e7s1":vs_e7s1["contrast"]["estimate"],"vs_e7s2":vs_e7s2["contrast"]["estimate"],
                  "vs_e7p":vs_e7p["contrast"]["estimate"],"vs_base":vs_base["contrast"]["estimate"],
                  "observed_steps":observed_steps}))
