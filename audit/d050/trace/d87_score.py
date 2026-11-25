"""D011-87 E9 seed-1 scoring (4 epochs on the frozen E7 32k/20% mix, LoRA r=32).
Primary: E9_s1-E7_s1 (one-sided greater), seed-matched duration contrast at the frozen 32k mix.
Descriptive two-sided E9_s1-E7_s1 with a pre-declared drop / plateau / inconclusive reading.
Additional: E9_s1 vs E7_pooled, vs E4_s1 and E4_pooled and E4_s2 (pool/slot confounds remain),
vs E6_s1 and E6_pooled, vs E8_s1, vs E5_s1 (descriptive; different rank), vs base (expected-positive, non-confirmatory).
D065 on all. The failed rundir E4_s2_20261113_043928 is never scored or modified."""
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
RUNS={"E9_s1":run("E9",1),"E7_s1":run("E7",1),"E7_s2":run("E7",2),"E4_s1":run("E4",1),"E4_s2":run("E4",2),
      "E8_s1":run("E8",1),"E5_s1":run("E5",1),"E6_s1":run("E6",1),"E6_s2":run("E6",2)}
assert RUNS["E9_s1"].startswith("E9_s1_")
assert RUNS["E4_s2"]=="E4_s2_20261116_060321"
assert RUNS["E7_s1"]=="E7_s1_20261111_104432"
assert RUNS["E7_s2"]=="E7_s2_20261112_004127"
assert os.path.isdir(H+f"/c27_runs/real/{FAILED}")
pin=json.load(open(H+"/c27_ops/d87/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["E4_s1"]=="E4_s1_20261112_143748"
assert RUNS["E8_s1"]=="E8_s1_20261115_092200"
assert RUNS["E5_s1"]=="E5_s1_20261116_195422"
assert RUNS["E6_s1"]=="E6_s1_20261110_202755"
assert RUNS["E6_s2"]=="E6_s2_20261111_033917"
assert FAILED not in RUNS.values()
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
assert not os.path.isdir(f"{FT}/{FAILED}_B32768")
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E9_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E9_s1"]["cells"]
sc["E7_pooled"]=[(a+b)/2 for a,b in zip(sc["E7_s1"],sc["E7_s2"])]
sc["E4_pooled"]=[(a+b)/2 for a,b in zip(sc["E4_s1"],sc["E4_s2"])]
sc["E6_pooled"]=[(a+b)/2 for a,b in zip(sc["E6_s1"],sc["E6_s2"])]
D86_PATH=H+"/c27_ops/d86/D86_SCORES.json"
D86_SHA="5ff72c56c4de897fb3c6522fd87c753f4268ca95363d2f3b43a3d2c5d4b67daa"
assert hashlib.sha256(open(D86_PATH,"rb").read()).hexdigest()==D86_SHA
d86=json.load(open(D86_PATH))
for k in ("E5_s1","E4_s1","E4_s2","E7_s1","E7_s2","E6_s1","E6_s2","E8_s1","E7_pooled","E6_pooled","E4_pooled","base"):
    assert abs(S.mean(sc[k]) - d86["exact_all_mean"][k])<1e-15
assert abs(S.mean(sc["E7_s1"]) - 166/193)<1e-15
assert abs(S.mean(sc["E7_s2"]) - 168/193)<1e-15
assert abs(S.mean(sc["E4_s1"]) - 168/193)<1e-15
assert abs(S.mean(sc["E5_s1"]) - 167/193)<1e-15
assert abs(S.mean(sc["base"]) - 124/193)<1e-15
D85_PATH=H+"/c27_ops/d85/D85_SCORES.json"
D85_SHA="aa882028f8e8ca3b8861b0d80642497b6207540984e66ef5f58d94bf1c057b9d"
assert hashlib.sha256(open(D85_PATH,"rb").read()).hexdigest()==D85_SHA
D84_PATH=H+"/c27_ops/d84/D84_SCORES.json"
D84_SHA="da474c1711f37b059be1e6ec456ca18eec1d1d2ff4bb35caf3d1d02de0d80e2b"
assert hashlib.sha256(open(D84_PATH,"rb").read()).hexdigest()==D84_SHA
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
assert FAILED not in observed_steps.values()
prim=con("E9_s1","E7_s1")
two=con("E9_s1","E7_s1",alternative="two-sided")
vs_e7p=con("E9_s1","E7_pooled")
vs_e4s1=con("E9_s1","E4_s1",alternative="two-sided")
vs_e4p=con("E9_s1","E4_pooled",alternative="two-sided")
vs_e4s2=con("E9_s1","E4_s2",alternative="two-sided")
vs_e6s1=con("E9_s1","E6_s1")
vs_e6p=con("E9_s1","E6_pooled")
vs_e8=con("E9_s1","E8_s1",alternative="two-sided")
vs_e5=con("E9_s1","E5_s1",alternative="two-sided")
vs_base=con("E9_s1","base")
out={"kind":"C27_D087_E9S1_SCORES","runs":RUNS,"observed_steps":observed_steps,
 "exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E9_s1_vs_E7_s1":prim,
 "descriptive_two_sided_E9_s1_vs_E7_s1":two,
 "additional_E9_s1_vs_E7_pooled":vs_e7p,
 "additional_E9_s1_vs_E4_s1":vs_e4s1,
 "additional_E9_s1_vs_E4_pooled":vs_e4p,
 "additional_E9_s1_vs_E4_s2":vs_e4s2,
 "additional_E9_s1_vs_E6_s1":vs_e6s1,
 "additional_E9_s1_vs_E6_pooled":vs_e6p,
 "additional_E9_s1_vs_E8_s1":vs_e8,
 "additional_E9_s1_vs_E5_s1":vs_e5,
 "additional_E9_s1_vs_base":vs_base,
 "sensitivity_D065":{"n_excluded":keep.count(False),
                     "E9_s1_vs_E7_s1":con("E9_s1","E7_s1",keep),
                     "E9_s1_vs_E7_s1_two_sided":con("E9_s1","E7_s1",keep,alternative="two-sided"),
                     "E9_s1_vs_E7_pooled":con("E9_s1","E7_pooled",keep),
                     "E9_s1_vs_E4_s1":con("E9_s1","E4_s1",keep,alternative="two-sided"),
                     "E9_s1_vs_E4_pooled":con("E9_s1","E4_pooled",keep,alternative="two-sided"),
                     "E9_s1_vs_E4_s2":con("E9_s1","E4_s2",keep,alternative="two-sided"),
                     "E9_s1_vs_E6_s1":con("E9_s1","E6_s1",keep),
                     "E9_s1_vs_E6_pooled":con("E9_s1","E6_pooled",keep),
                     "E9_s1_vs_E8_s1":con("E9_s1","E8_s1",keep,alternative="two-sided"),
                     "E9_s1_vs_E5_s1":con("E9_s1","E5_s1",keep,alternative="two-sided"),
                     "E9_s1_vs_base":con("E9_s1","base",keep)},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"0a1628ea900b7f4b32a1e981590cabb11334e8f76c0a081c30077ab7f2771048",
         "mix_sha256":"37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927",
         "train_real_sha256":"279ba2619269d720e31416c8b576d3e0396d3da7bd6df8d540727073cb43f19d",
         "prior_train_real_sha256":"46863c7413095f421195779e2982d3712a1560b2040f20be64d0776f6bca3447",
         "max_len":24576,"lr":2e-4,"n_examples":32000,"epochs":4,"synthetic_frac":0.20,
         "seed":1,"lora_r":32,"lora_alpha":32,"lora_dropout":0.05,
         "e7_s1_run":"E7_s1_20261111_104432","e7_s2_run":"E7_s2_20261112_004127",
         "e4_s1_run":"E4_s1_20261112_143748","e4_s2_run":"E4_s2_20261116_060321",
         "e8_s1_run":"E8_s1_20261115_092200","e5_s1_run":"E5_s1_20261116_195422",
         "e6_s1_run":"E6_s1_20261110_202755","e6_s2_run":"E6_s2_20261111_033917",
         "base_run":"d50_20261104_174758","failed_e4_s2_run":FAILED,
         "d86_scores_sha256":D86_SHA,"d85_scores_sha256":D85_SHA,"d84_scores_sha256":D84_SHA,
         "baseline":"E7_s1",
         "authority":"t160s1409 plus pplx-decider-v1.2 at 09:53 CET 17 Nov: E9_32k_4epochs p=0.988 vs E5_s2 p=0.012"},
 "note":"Exploratory post-plan A/B (D011-87), not a star arm and not R* selection. One-factor duration contrast: 4 epochs vs 2 epochs on the frozen E7 32k/20% mix, otherwise identical to E7 (lr 2e-4, LoRA r=32, alpha=32, dropout=0.05, max_len 24576, seed 1). Primary is E9_s1 vs E7_s1, one-sided greater, seed-matched. The descriptive two-sided companion uses a pre-declared drop / plateau / inconclusive reading (same numeric rule as D011-84/D011-86): a 95% CI entirely below 0 is a drop consistent with harm; a 90% CI inside ±SESOI is a plateau; otherwise, if not two-sided significant, inconclusive. Additional contrasts are descriptive and not multiplicity-adjusted. E9 vs E4 still carries D011-80 pool/slot confounds and is not a pure n or pure-duration effect. E9 vs E5 also differs in LoRA rank. E9 vs base is expected-positive and is not a new beats-base finding. CIs cover case sampling only. One seed. No TEST. The failed rundir E4_s2_20261113_043928 is left untouched and is not scored. Step count is recorded, not asserted."}
o=H+"/c27_ops/d87/D87_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],
                  "two":two["contrast"]["estimate"],"vs_e7p":vs_e7p["contrast"]["estimate"],
                  "vs_e4s1":vs_e4s1["contrast"]["estimate"],"vs_base":vs_base["contrast"]["estimate"],
                  "observed_steps":observed_steps,"run":RUNS["E9_s1"]}))
