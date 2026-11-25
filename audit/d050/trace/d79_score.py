"""D011-79 E6 seed-2 scoring. Primary: E6_s2-base (identical mix pin, seed 2).
Also: pooled (case-level mean of E6 s1+s2) vs base. Descriptive two-sided E6_s2-E6_s1.
D065 on primary and pooled. Aggregates only. Exploratory / outcome-aware."""
import glob,hashlib,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E6_s2":run("E6",2),"E6_s1":run("E6",1)}
pin=json.load(open(H+"/c27_ops/d79/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E6_s1"]=="E6_s1_20261110_202755"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E6_s2"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E6_s2"]["cells"]
sc["E6_pooled"]=[(a+b)/2 for a,b in zip(sc["E6_s1"],sc["E6_s2"])]
D78_PATH=H+"/c27_ops/d78/D78_SCORES.json"
D78_SHA="b8cdea35e5244c47bbf1d3d335e957ceaaf77a6e8f9310c40c0cb4e4d7855d2e"
assert hashlib.sha256(open(D78_PATH,"rb").read()).hexdigest()==D78_SHA
d78=json.load(open(D78_PATH))
assert abs(S.mean(sc["E6_s1"]) - d78["exact_all_mean"]["E6_s1"])<1e-15
assert abs(S.mean(sc["E6_s1"]) - 152/193)<1e-15
assert abs(S.mean(sc["base"]) - 124/193)<1e-15
assert abs(S.mean(sc["base"]) - d78["exact_all_mean"]["base"])<1e-15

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
prim=con("E6_s2","base")
pooled=con("E6_pooled","base")
vs_s1=con("E6_s2","E6_s1",alternative="two-sided")
out={"kind":"C27_D079_E6S2_SCORES","runs":RUNS,
 "exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E6_s2_vs_base":prim,
 "pooled_E6_s1s2_vs_base":pooled,
 "descriptive_E6_s2_vs_E6_s1":vs_s1,
 "sensitivity_D065":{"n_excluded":keep.count(False),
                     "E6_s2_vs_base":con("E6_s2","base",keep),
                     "pooled_E6_s1s2_vs_base":con("E6_pooled","base",keep),
                     "E6_s2_vs_E6_s1":con("E6_s2","E6_s1",keep,alternative="two-sided")},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab",
         "mix_sha256":"24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd",
         "train_real_sha256":"285c77fa99fddec955ef9337699c2522f87ef95c3da9a4a996aae2edc504be49",
         "e6_s1_train_real_sha256":"55cc8fa23ebc93c60fe36a13ece71890a230e209d9dcecfac9b32f49ff4d9159",
         "max_len":24576,"lr":2e-4,"n_examples":16000,"epochs":2,"synthetic_frac":0.20,
         "seed":2,"e6_s1_run":"E6_s1_20261110_202755","base_run":"d50_20261104_174758",
         "d78_scores_sha256":"b8cdea35e5244c47bbf1d3d335e957ceaaf77a6e8f9310c40c0cb4e4d7855d2e","baseline":"E6"},
 "note":"Exploratory post-plan A/B (D011-79), not a star arm and not R* selection. E6 seed-2 replicate of the D011-78 16k/20% c27gen pin (lr 2e-4, trace_v1, 2 epochs, max_len 24576, mix sha 24db6264...). The only registered change vs E6_s1 is the training seed (2 vs 1), which reorders packing and the optimizer path; the mix row set is identical. Primary reading is E6_s2 vs base on DEV 193 x draw 0 at B*=32768; this is a training-seed robustness check on the same DEV draw, not a check of DEV reuse or winner's-curse. Also registered: the pooled contrast is the paired case-level mean of E6 s1 and s2 exact scores minus base on the same 193 cases (bootstrap resamples cases, not seed-case cells; one-sided greater). That pooled contrast is not independent of E6_s1, which was selected outcome-aware, and is never headlined if E6_s2 vs base fails to replicate. E6_s2 vs E6_s1 is a descriptive two-sided seed difference, not a one-factor improvement claim. This replicate was chosen after E6_s1 scored above base (outcome-aware). train_real.py sha 285c77fa... differs from the E6_s1 trainer (55cc8fa2...) only by officially allowing E6 seed 2; the mix and hparams path is otherwise unchanged. CIs cover case sampling only. Two seeds do not estimate a full seed-variance component. Not token-matched. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST. Step count is not asserted: E6_s1 recorded 462 steps, but seed-2 packing may differ slightly."}
o=H+"/c27_ops/d79/D79_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],
                  "pooled":pooled["contrast"]["estimate"],"s2_vs_s1":vs_s1["contrast"]["estimate"]}))
