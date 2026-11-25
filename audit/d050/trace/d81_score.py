"""D011-81 E7 seed-2 scoring. Primary: E7_s2-base (identical mix pin, seed 2).
Secondary: E7_s2-E6_s2, and pooled (case-level mean of E7 s1+s2) vs pooled E6.
Descriptive two-sided E7_s2-E7_s1. D065 on all. Aggregates only. Exploratory / outcome-aware."""
import glob,hashlib,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E7_s2":run("E7",2),"E7_s1":run("E7",1),"E6_s1":run("E6",1),"E6_s2":run("E6",2)}
pin=json.load(open(H+"/c27_ops/d81/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E7_s1"]=="E7_s1_20261111_104432"
assert RUNS["E6_s1"]=="E6_s1_20261110_202755"
assert RUNS["E6_s2"]=="E6_s2_20261111_033917"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E7_s2"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E7_s2"]["cells"]
sc["E7_pooled"]=[(a+b)/2 for a,b in zip(sc["E7_s1"],sc["E7_s2"])]
sc["E6_pooled"]=[(a+b)/2 for a,b in zip(sc["E6_s1"],sc["E6_s2"])]
D80_PATH=H+"/c27_ops/d80/D80_SCORES.json"
D80_SHA="32fcf0dc06b5e96a16f0fa1faa0a3de88e39bd12d02b406cb59c239db47cf5f8"
assert hashlib.sha256(open(D80_PATH,"rb").read()).hexdigest()==D80_SHA
d80=json.load(open(D80_PATH))
assert abs(S.mean(sc["E7_s1"]) - d80["exact_all_mean"]["E7_s1"])<1e-15
assert abs(S.mean(sc["E6_s1"]) - d80["exact_all_mean"]["E6_s1"])<1e-15
assert abs(S.mean(sc["E6_s2"]) - d80["exact_all_mean"]["E6_s2"])<1e-15
assert abs(S.mean(sc["E7_s1"]) - 166/193)<1e-15
assert abs(S.mean(sc["E6_s1"]) - 152/193)<1e-15
assert abs(S.mean(sc["E6_s2"]) - 158/193)<1e-15
assert abs(S.mean(sc["base"]) - 124/193)<1e-15
assert abs(S.mean(sc["E6_pooled"]) - d80["exact_all_mean"]["E6_pooled"])<1e-15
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
prim=con("E7_s2","base")
vs_e6s2=con("E7_s2","E6_s2")
pooled=con("E7_pooled","E6_pooled")
vs_s1=con("E7_s2","E7_s1",alternative="two-sided")
out={"kind":"C27_D081_E7S2_SCORES","runs":RUNS,"observed_steps":observed_steps,
 "exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E7_s2_vs_base":prim,
 "secondary_E7_s2_vs_E6_s2":vs_e6s2,
 "secondary_pooled_E7_vs_pooled_E6":pooled,
 "descriptive_E7_s2_vs_E7_s1":vs_s1,
 "sensitivity_D065":{"n_excluded":keep.count(False),
                     "E7_s2_vs_base":con("E7_s2","base",keep),
                     "E7_s2_vs_E6_s2":con("E7_s2","E6_s2",keep),
                     "pooled_E7_vs_pooled_E6":con("E7_pooled","E6_pooled",keep),
                     "E7_s2_vs_E7_s1":con("E7_s2","E7_s1",keep,alternative="two-sided")},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"0a1628ea900b7f4b32a1e981590cabb11334e8f76c0a081c30077ab7f2771048",
         "mix_sha256":"37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927",
         "e6_mix_sha256":"24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd",
         "train_real_sha256":"b1cd07a615f280b1a4037f34c128eeb8d164b17d6ecd0fbb45e635544fc507a7",
         "e7_s1_train_real_sha256":"3da740fdf2d4fea2df7df3ffa35a25184c612166e6153fe95442dea64bc9d55b",
         "max_len":24576,"lr":2e-4,"n_examples":32000,"epochs":2,"synthetic_frac":0.20,
         "seed":2,"e7_s1_run":"E7_s1_20261111_104432",
         "e6_s1_run":"E6_s1_20261110_202755","e6_s2_run":"E6_s2_20261111_033917",
         "base_run":"d50_20261104_174758",
         "d80_scores_sha256":"32fcf0dc06b5e96a16f0fa1faa0a3de88e39bd12d02b406cb59c239db47cf5f8",
         "baseline":"E7"},
 "note":"Exploratory post-plan A/B (D011-81), not a star arm and not R* selection. E7 seed-2 replicate of the D011-80 32k/20% c27gen pin (lr 2e-4, trace_v1, 2 epochs, max_len 24576, mix sha 37d6381c..., pool sha 0a1628ea...). The only registered change vs E7_s1 is the training seed (2 vs 1), which reorders packing and the optimizer path; the mix row set is identical. Primary reading is E7_s2 vs base on DEV 193 x draw 0 at B*=32768; this is a training-seed robustness check of the vs-base result on the same DEV draw, not a check of DEV reuse or winner's-curse. Secondary: E7_s2 vs E6_s2 is the seed-2 n contrast and is not a pure one-factor n contrast (pool extension, slot re-derivation / evictions, and about 2x optimizer steps remain disclosed confounds, as in D011-80). Also secondary: the pooled contrast is the paired case-level mean of E7 s1 and s2 exact scores minus the case-level mean of E6 s1 and s2 on the same 193 cases (bootstrap resamples cases, not seed-case cells; one-sided greater). That pooled n-contrast is not independent of E7_s1, which was selected outcome-aware, and is never headlined if E7_s2 vs E6_s2 fails to show a gain in the same direction. E7_s2 vs E7_s1 is a descriptive two-sided seed difference, not a one-factor improvement claim. This replicate was chosen after E7_s1 scored above E6_s1 and base (outcome-aware). train_real.py sha b1cd07a6... differs from the E7_s1 trainer (3da740fd...) only by officially allowing E7 seed 2; the mix and hparams path is otherwise unchanged. CIs cover case sampling only. Two seeds do not estimate a full seed-variance component. Not token-matched. The series reuses DEV 193 x draw 0 with no multiplicity adjustment. No TEST. Step count is not asserted: E7_s1 recorded 928 steps, but seed-2 packing may differ slightly."}
o=H+"/c27_ops/d81/D81_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],
                  "vs_e6s2":vs_e6s2["contrast"]["estimate"],"pooled":pooled["contrast"]["estimate"],
                  "s2_vs_s1":vs_s1["contrast"]["estimate"]}))
