"""D011-76 E1 scoring. Primary: E1-S6_s1 (lr 2e-4 vs 1e-4, S6 mix held).
Secondary: E1-base. D065 both. Aggregates only. Exploratory / outcome-aware."""
import glob,json,os,sys,statistics as S
H=os.path.expanduser("~"); CO=H+"/c27_ops/d50/co2"; sys.path[:0]=[CO+"/src",CO+"/audit/d050/sapa"]
import dev_dryrun as DD; from sapa import primary_analysis as A
CASES=H+"/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl"; FT=H+"/c27_runs/ft_eval"
def run(arm,seed):
    g=glob.glob(H+f"/c27_runs/real/{arm}_s{seed}_*"); assert len(g)==1; return os.path.basename(g[0])
RUNS={"E1_s1":run("E1",1),"S6_s1":run("S6",1)}
pin=json.load(open(H+"/c27_ops/d76/RUNS.json")); assert all(pin.get(k)==v for k,v in RUNS.items())
assert RUNS["S6_s1"]=="S6_s1_20261110_105246"
RAW={k:f"{FT}/{v}_B32768/raw" for k,v in RUNS.items()}; BASE=H+"/c27_runs/base_eval/d50_20261104_174758/raw"
tab={k:DD.extract(CASES,RAW[k],3,rungs=[32768],draw_index=0) for k in RAW}
tab["base"]=DD.extract(CASES,BASE,3,rungs=[32768],draw_index=0)
ids=tab["E1_s1"]["case_ids"]; assert len(ids)==193 and all(tab[k]["n_missing_raw"]==0 for k in tab)
for k in tab: A.require_aligned(ids,tab[k]["case_ids"])
sc={k:tab[k]["scores"]["32768"] for k in tab}; cells=tab["E1_s1"]["cells"]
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
prim=con("E1_s1","S6_s1"); vs_base=con("E1_s1","base")
out={"kind":"C27_D076_E1_SCORES","runs":RUNS,"exact_all_mean":{k:S.mean(v) for k,v in sc.items()},
 "primary_E1_vs_S6":prim,"secondary_E1_vs_base":vs_base,
 "sensitivity_D065":{"n_excluded":keep.count(False),"E1_vs_S6":con("E1_s1","S6_s1",keep),
                     "E1_vs_base":con("E1_s1","base",keep)},
 "pins":{"parent_sha256":"35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db",
         "pool_sha256":"f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8",
         "mix_sha256":"516aea3dd5a1284c499fc0ea13b7d4e7cbc859680df1ad8f9d77b785d6c82c5b",
         "train_real_sha256":"5cd9337ec4c07efcded3710d3aac62095a776e314c17faa757dc23c20d64bb08",
         "max_len":24576,"lr":2e-4,"baseline":"S6"},
 "note":"Exploratory post-plan A/B (D011-76), not a star arm and not R* selection. Primary E1-S6 is one factor (lr 2e-4 vs 1e-4) on the same pinned S6 mix, trace_v1, 4k, 2 epochs, seed 1. The first-arm choice is outcome-aware: made after S5 and S6 DEV scores were seen (S5-RT +4.1 pp, 95% CI included 0; S6 still 16.6 pp below base). CIs cover case sampling only, not training-seed variance. Eight synthetic mix rows exceed RT inferred max_len 4729 and are kept under max_len 24576 (same disclosure as S6; pins unchanged). Not token-matched. No TEST."}
o=H+"/c27_ops/d76/D76_SCORES.json"; json.dump(out,open(o+".tmp","w"),indent=1,default=str); os.replace(o+".tmp",o)
print(json.dumps({"exact":out["exact_all_mean"],"P":prim["contrast"]["estimate"],"vs_base":vs_base["contrast"]["estimate"]}))
