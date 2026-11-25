"""D011-85 E4 seed-2 from-scratch rerun scoring.
Primary: E4_s2-base (one-sided greater), with E4_pooled-base reported only if the primary
gains in the same direction (mirror of E6/E7 seed-2 vs-base pooling).
Secondary: E4_s2-E6_s2 (seed-2 duration contrast at the frozen 16k mix).
Additional: E4_pooled-E6_pooled (never headlined if secondary fails same direction);
descriptive two-sided E4_s2-E4_s1; two-sided E7_s2-E4_s2 (approx. step-matched only if
observed_steps support it; pool/slot confounds remain). D065 on all.
The failed rundir E4_s2_20261113_043928 is excluded and must not be scored or modified."""
import glob,hashlib,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
FAILED="E4_s2_20261113_043928"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*")
    if arm=="E4" and seed==2:
        g=[p for p in g if os.path.basename(p)!=FAILED]
    assert len(g)==1, (arm,seed,g)
    name=os.path.basename(g[0])
    assert name!=FAILED
    return name
RUNS={"E4_s2":run("E4",2),"E4_s1":run("E4",1),"E7_s1":run("E7",1),"E7_s2":run("E7",2),"E6_s1":run("E6",1),"E6_s2":run("E6",2)}
assert RUNS["E4_s2"]!=FAILED and RUNS["E4_s2"].startswith("E4_s2_")
assert os.path.isdir(H+f"/c27_runs/real/{FAILED}")
pin=json.load(open(H+"/c27_ops/d85/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E4_s1"]=="E4_s1_20261112_143748"
assert RUNS["E7_s1"]=="E7_s1_20261111_104432"
assert RUNS["E7_s2"]=="E7_s2_20261112_004127"
assert RUNS["E6_s1"]=="E6_s1_20261110_202755"
assert RUNS["E6_s2"]=="E6_s2_20261111_033917"
assert FAILED not in (pin.get("E4_s2"), RUNS["E4_s2"])
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
# The failed rundir must not have an eval that this script could accidentally read.
assert not os.path.isdir(f"{FT}/{FAILED}_B32768")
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
# Do not read metrics from the failed rundir into observed_steps.
assert FAILED not in observed_steps.values() and all(v!=FAILED for v in RUNS.values())
prim=con("E4_s2","base")
pooled_base=con("E4_pooled","base")
vs_e6s2=con("E4_s2","E6_s2")
pooled=con("E4_pooled","E6_pooled")
vs_s1=con("E4_s2","E4_s1",alternative="two-sided")
vs_e7s2=con("E7_s2","E4_s2",alternative="two-sided")
out={"kind":"C27_D085_E4S2_RERUN_SCORES","runs":RUNS,"observed_steps":observed_steps,
 "exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E4_s2_vs_base":prim,
 "pooled_E4_vs_base":pooled_base,
 "secondary_E4_s2_vs_E6_s2":vs_e6s2,
 "additional_E4_pooled_vs_E6_pooled":pooled,
 "descriptive_E4_s2_vs_E4_s1":vs_s1,
 "additional_E7_s2_vs_E4_s2":vs_e7s2,
 "sensitivity_D065":{"n_excluded":keep.count(False),
                     "E4_s2_vs_base":con("E4_s2","base",keep),
                     "E4_pooled_vs_base":con("E4_pooled","base",keep),
                     "E4_s2_vs_E6_s2":con("E4_s2","E6_s2",keep),
                     "E4_pooled_vs_E6_pooled":con("E4_pooled","E6_pooled",keep),
                     "E4_s2_vs_E4_s1":con("E4_s2","E4_s1",keep,alternative="two-sided"),
                     "E7_s2_vs_E4_s2":con("E7_s2","E4_s2",keep,alternative="two-sided")},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab",
         "mix_sha256":"24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd",
         "e7_mix_sha256":"37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927",
         "train_real_sha256":"1d2dd42b7ed0cbbd19e0f509cdcbf38e2e1cac03bc58009b99782e67044ab8fc",
         "e4_s1_train_real_sha256":"431523ffa2ee73f3513f7c199cbb6ef42b455b6160c85282bea76b9ce038f8a7",
         "d083_train_real_sha256":"1a24d166b1da7aea50da08d4825987c96c8d28e0719e95bda02e6656b98f22af",
         "max_len":24576,"lr":2e-4,"n_examples":16000,"epochs":4,"synthetic_frac":0.20,
         "seed":2,"e4_vs_e6_epochs":"4 vs 2 on the same 16k mix",
         "e4_s1_run":"E4_s1_20261112_143748",
         "e7_s1_run":"E7_s1_20261111_104432","e7_s2_run":"E7_s2_20261112_004127",
         "e6_s1_run":"E6_s1_20261110_202755","e6_s2_run":"E6_s2_20261111_033917",
         "base_run":"d50_20261104_174758",
         "failed_e4_s2_run":FAILED,
         "d82_scores_sha256":"342b9db697b59348e8f6e132613a4cf3759c2edc57f23340b3d169f0f2405a12",
         "d84_scores_sha256":"da474c1711f37b059be1e6ec456ca18eec1d1d2ff4bb35caf3d1d02de0d80e2b",
         "baseline":"base",
         "authority":"Oliver 17:09 CET 15 Nov 2026: rerun E4 seed-2 from scratch and note the crash; failure addendum b73dc32"},
 "note":"Exploratory post-plan A/B (D011-85), not a star arm and not R* selection. From-scratch rerun of the D011-83 E4 seed-2 package, authorized by Oliver at 17:09 CET 15 Nov 2026: 'Rerun the E4 seed-2 run from scratch and note the crash in the write-up.' The failed run E4_s2_20261113_043928 (TRAINING_FAILED_INFRA_SUSPECTED, addendum b73dc32ed5ab8094c52a50997848f7eecd62f46d, last step 917/924, 17:21 CET checkpoint = step 884) is left completely untouched and is not scored, resumed, or deleted. This is not an auto-retry under the standing no-retry rule; it is a new rundir started from scratch under that direct instruction. Config is otherwise identical to D011-83: frozen E6 16k/20% mix sha 24db6264..., pool 7fd19850..., lr 2e-4, trace_v1, max_len 24576, 4 epochs, seed 2, LoRA r=32. The trainer sha 1d2dd42b... differs from the D011-83 trainer 1a24d166... only by the later E8 hooks; the E4 path and epochs==4 guard are unchanged. Primary reading is E4_s2 vs base on DEV 193 x draw 0 at B*=32768 (one-sided greater), with E4_pooled vs base (case-level mean of E4_s1 and this new E4_s2) reported only if the primary shows a gain in the same direction — the E6/E7 seed-2 pooling rule. A positive vs-base result is expected given that E4_s1 and both E6 seeds already beat base on this draw; do not claim a new 'beats base' finding from the primary alone. Secondary: E4_s2 vs E6_s2 is the seed-2 training-duration contrast at the frozen 16k mix (the discriminating replicate of the D011-82 primary). Additional: pooled E4 vs pooled E6 is not independent of outcome-aware E4_s1 and is never headlined if E4_s2 vs E6_s2 fails to show a gain in the same direction. Descriptive: E4_s2 vs E4_s1 is a two-sided seed difference, not a one-factor improvement claim. Additional: E7_s2 vs E4_s2 is two-sided and still carries the D011-80 pool/slot confounds; call it approximately step-matched only if observed_steps support it (E4_s1 was 925 vs E7 928). Step count is recorded, not asserted. CIs cover case sampling only. Two seeds do not estimate a full seed-variance component. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST."}
o=H+"/c27_ops/d85/D85_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],
                  "pooled_base":pooled_base["contrast"]["estimate"],
                  "vs_e6s2":vs_e6s2["contrast"]["estimate"],"pooled":pooled["contrast"]["estimate"],
                  "s2_vs_s1":vs_s1["contrast"]["estimate"],"e7s2_vs_e4s2":vs_e7s2["contrast"]["estimate"],
                  "observed_steps":observed_steps,"run":RUNS["E4_s2"]}))
