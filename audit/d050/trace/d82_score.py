"""D011-82 E4 steps-matched control scoring.
Primary: E4_s1-E6_s1 (epochs/steps at the frozen E6 16k mix).
Secondary: E7_s1-E4_s1 (data-size at approximately matched steps; pool/slot confounds remain).
Additional: E7_s2-E4, E7_pooled-E4, E4-base. D065 on all. Aggregates only. Exploratory / outcome-aware."""
import glob,hashlib,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E4_s1":run("E4",1),"E7_s1":run("E7",1),"E7_s2":run("E7",2),"E6_s1":run("E6",1),"E6_s2":run("E6",2)}
pin=json.load(open(H+"/c27_ops/d82/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E7_s1"]=="E7_s1_20261111_104432"
assert RUNS["E7_s2"]=="E7_s2_20261112_004127"
assert RUNS["E6_s1"]=="E6_s1_20261110_202755"
assert RUNS["E6_s2"]=="E6_s2_20261111_033917"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E4_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E4_s1"]["cells"]
sc["E7_pooled"]=[(a+b)/2 for a,b in zip(sc["E7_s1"],sc["E7_s2"])]
sc["E6_pooled"]=[(a+b)/2 for a,b in zip(sc["E6_s1"],sc["E6_s2"])]
D81_PATH=H+"/c27_ops/d81/D81_SCORES.json"
D81_SHA="8fc1b88a265591f5d0ae2bcb47b96fc9ebeaf2ba07b12ddf282ec6ecd3e67e6d"
assert hashlib.sha256(open(D81_PATH,"rb").read()).hexdigest()==D81_SHA
d81=json.load(open(D81_PATH))
assert abs(S.mean(sc["E7_s1"]) - d81["exact_all_mean"]["E7_s1"])<1e-15
assert abs(S.mean(sc["E7_s2"]) - d81["exact_all_mean"]["E7_s2"])<1e-15
assert abs(S.mean(sc["E6_s1"]) - d81["exact_all_mean"]["E6_s1"])<1e-15
assert abs(S.mean(sc["E6_s2"]) - d81["exact_all_mean"]["E6_s2"])<1e-15
assert abs(S.mean(sc["E7_pooled"]) - d81["exact_all_mean"]["E7_pooled"])<1e-15
assert abs(S.mean(sc["E6_pooled"]) - d81["exact_all_mean"]["E6_pooled"])<1e-15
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
prim=con("E4_s1","E6_s1")
vs_e7s1=con("E7_s1","E4_s1")
vs_e7s2=con("E7_s2","E4_s1")
vs_e7p=con("E7_pooled","E4_s1")
vs_base=con("E4_s1","base")
vs_e6p=con("E4_s1","E6_pooled")
out={"kind":"C27_D082_E4_SCORES","runs":RUNS,"observed_steps":observed_steps,
 "exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E4_s1_vs_E6_s1":prim,
 "secondary_E7_s1_vs_E4_s1":vs_e7s1,
 "additional_E7_s2_vs_E4_s1":vs_e7s2,
 "additional_E7_pooled_vs_E4_s1":vs_e7p,
 "additional_E4_s1_vs_E6_pooled":vs_e6p,
 "additional_E4_s1_vs_base":vs_base,
 "sensitivity_D065":{"n_excluded":keep.count(False),
                     "E4_s1_vs_E6_s1":con("E4_s1","E6_s1",keep),
                     "E7_s1_vs_E4_s1":con("E7_s1","E4_s1",keep),
                     "E7_s2_vs_E4_s1":con("E7_s2","E4_s1",keep),
                     "E7_pooled_vs_E4_s1":con("E7_pooled","E4_s1",keep),
                     "E4_s1_vs_E6_pooled":con("E4_s1","E6_pooled",keep),
                     "E4_s1_vs_base":con("E4_s1","base",keep)},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab",
         "mix_sha256":"24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd",
         "e7_mix_sha256":"37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927",
         "train_real_sha256":"431523ffa2ee73f3513f7c199cbb6ef42b455b6160c85282bea76b9ce038f8a7",
         "e7_s2_train_real_sha256":"b1cd07a615f280b1a4037f34c128eeb8d164b17d6ecd0fbb45e635544fc507a7",
         "e7_s1_train_real_sha256":"3da740fdf2d4fea2df7df3ffa35a25184c612166e6153fe95442dea64bc9d55b",
         "e6_s1_train_real_sha256":"55cc8fa23ebc93c60fe36a13ece71890a230e209d9dcecfac9b32f49ff4d9159",
         "max_len":24576,"lr":2e-4,"n_examples":16000,"epochs":4,"synthetic_frac":0.20,
         "seed":1,"e4_vs_e6_epochs":"4 vs 2 on the same 16k mix",
         "e7_s1_run":"E7_s1_20261111_104432","e7_s2_run":"E7_s2_20261112_004127",
         "e6_s1_run":"E6_s1_20261110_202755","e6_s2_run":"E6_s2_20261111_033917",
         "base_run":"d50_20261104_174758",
         "d81_scores_sha256":"8fc1b88a265591f5d0ae2bcb47b96fc9ebeaf2ba07b12ddf282ec6ecd3e67e6d",
         "baseline":"E6"},
 "note":"Exploratory post-plan A/B (D011-82), not a star arm and not R* selection. E4 is a steps-matched control: the frozen E6 16k/20% c27gen mix (sha 24db6264..., pool 7fd19850...), lr 2e-4, trace_v1, max_len 24576, seed 1, with only epochs changed 2→4. It is also the historical E4 (more epochs) fallback applied to the current E6 baseline, not 4 epochs on E7. No new mix or pool work. Primary reading is E4_s1 vs E6_s1 on DEV 193 x draw 0 at B*=32768 (one-sided greater): this is the cleanest one-factor contrast in the package (epochs/steps at a fixed 16k mix). Warmup is 0.03 of total_steps and will roughly double vs E6; epochs 3–4 are seed+epoch shuffles, not a replay of epochs 1–2. Secondary: E7_s1 vs E4_s1 is the approximately step-matched data-size contrast (32k vs 16k near ~928 steps) and still carries the D011-80 pool-extension and slot-re-derivation confounds (70 of E6's 16000 mix rows absent, including 15 synth evicted); do not call a residual gap a pure n effect. Additional: E7_s2 vs E4 and E7_pooled vs E4 (the pooled contrast is not independent of outcome-aware E7_s1 and is never headlined if E7_s1 vs E4 fails to show a gain in the same direction); E4 vs E6_pooled is an additional seed-averaged E6 read (E6_s1 is the seed-matched primary comparator and is also the lower of the two E6 seeds, so the primary is slightly easier to win than a pooled read; this pooled contrast is descriptive and is not a confirmation interval). E4 vs base is non-confirmatory and is expected to be positive given that both E6 seeds already beat base. This arm was chosen after E7_s2 because the E7 vs E6 n-contrast stayed positive but remained confounded by step count (outcome-aware). Step count is not asserted: E6 recorded 462 steps and E7 recorded 928; 4 epochs on the same 16k mix is expected to land near ~924 because packing restarts each epoch, but the score script only records observed_steps from metrics.jsonl. CIs cover case sampling only. One seed. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST. Not token-matched."}
o=H+"/c27_ops/d82/D82_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],
                  "e7s1_vs_e4":vs_e7s1["contrast"]["estimate"],"e7s2_vs_e4":vs_e7s2["contrast"]["estimate"],
                  "e7p_vs_e4":vs_e7p["contrast"]["estimate"],"vs_e6p":vs_e6p["contrast"]["estimate"],
                  "vs_base":vs_base["contrast"]["estimate"],
                  "observed_steps":observed_steps}))
