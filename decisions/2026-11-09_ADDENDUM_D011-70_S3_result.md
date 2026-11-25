# Addendum (append-only), 2026-11-09 ~15:26 CET: D011-70 S3_s1 result

## Run
- Train: S3_s1_20261109_120743 on GPU2; 210 steps, warm-up 7; ended ok ~15:14 CET. Orch pid 290937; co2 pinned 64badf3 for the run.
- Eval: draw-index 0, B*=32768; **193/193**, 0 missing, 0 run errors (~15:23).
- Data: derived trace_v1 render, 8000 examples, arm_note=S3, parent 35117a0d…, data_sha256 b003392b…; G3 PASS; RT⊂S3 overlap asserted (4000/4000).

## Orchestrator crash and scoring (disclosed)
- After eval completed, `d70_orchestrate.sh` exited under `set -u` because `st()` referenced `$3` on calls with only two arguments (e.g. `st "eval_$A" done`).
- Watchdog ran the **registered** `d70_score.py` unchanged (md5 **a677bae2**, identical to `audit/d050/trace/d70_score.py` and Hub co2 copy) and wrote `~/c27_ops/d70/D70_SCORES.json` (sha256 **6998569f…ee345**). Log lines in `orchestrate.log` / `score_watchdog.out`.
- This is a **scoring-orchestration** failure after successful train+eval, not a training failure and not a score-script change. The `st()` fix is a separate follow-up commit (`${3:-}`).

## Exact-all (draw 0, B*=32768)

| arm | exact-all |
|---|---|
| S3_s1 | **0.487** |
| RT_s1 | **0.389** |
| R0_s1 | **0.171** |
| base | **0.642** |

## Pre-registered contrasts

| contrast | estimate | 95% CI | discordant |
|---|---|---|---|
| **A (combined format+scale): S3 − R0** | **+0.316** | **[0.259, 0.378]** | 61 vs 0 |
| **B (scale, format held): S3 − RT** | **+0.098** | **[0.047, 0.150]** | 23 vs 4 (p≈0.00011) |
| Secondary: S3 − base | **−0.155** | **[−0.228, −0.083]** | 25 vs 55 |

D011-65 exclusion sensitivity (n=166): S3−R0 **+0.343**; S3−RT **+0.096** (same direction).

## Readings (as pre-registered)
- Co-primary A tests the **combined** format+scale change vs R0 (not “more examples alone”).
- Co-primary B isolates scale at fixed trace_v1 (S3 vs RT).
- Identity check (descriptive): (S3−R0) 0.316 ≈ (RT−R0) 0.218 + (S3−RT) 0.098.
- S3 remains below base (−0.155).

## Disclosures (unchanged)
- Matched-step controls earlier matched steps, not tokens/compute.
- S3 format = owner-approved prospective deviation (t149s1343) from the original scratch stand-in.
- DEV only; no TEST. Case-bootstrap CIs; one training seed.
