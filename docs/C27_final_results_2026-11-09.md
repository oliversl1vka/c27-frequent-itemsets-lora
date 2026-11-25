# C27 final results — 9 November 2026 (Europe/Prague)

> **Status note (10 Nov 2026, D011-72 / t159u+t160u):** This document is the **9 Nov closure snapshot** written when training was stopped (D011-71). It is **not** a completed registered plan. Training reopened on 10 Nov to finish the remaining registered star arms (next: S5) with the trace_v1 format. Numbers below are unchanged historical results.


**Banner:** Final write-up at **training closure** (D011-71 / owner t155s1378). **DEV-only.** Registered star plan incomplete (S5/S6 not run). No TEST access in this campaign segment — **TEST is untouched**, not withheld.

**Audience:** Oliver Slivka and thesis supervisor.  
**Authority:** owner widget **t155s1378 (16:12 CET):** *"Stop training and write up the final C27 results."*  
**Sources on disk:** D011-63/64/65/67/68/69/70 score files + decision records; Hub `D70_SCORES.json` sha256 `6998569f…ee345`. No invented figures.

**Formal review:** Sonnet `d071_final_sonnet_b_20261109` — **APPROVE_WITH_CHANGES** (null first id `d071_final_sonnet_20261109` unused). Changes below address blockers/majors.

---

## Plain-language summary

We asked whether **the LoRA recipes we actually ran** on Qwen3.5-9B could match or beat the untuned base on a frozen DEV set (193 cases, 32,768-token thinking budget).

**None of those tested recipes beat the base.** The untuned base scored about **0.64** exact-all. Every finished fine-tune stayed below that.

What changed along the way:
1. Fine-tuning with a near-answer “scratch” pad (**R0**, 4,000 examples) scored **0.145–0.171** across three seeds — far below base.
2. Replacing that pad with an explicit step-by-step training trace (**RT**, 4,000 examples) scored about **0.39–0.42**. A control that matched optimizer **steps** (but not tokens) left a remaining RT−R0M gap; under the pre-registered D011-68 label rule both seeds read **“does not explain”** (step count alone does not account for the whole RT advantage). Format and token volume (~2.4×) remain confounded.
3. Scaling to **8,000** step-by-step examples (**S3**, **one seed**) reached **0.487** — still about **15–16** points below base.

So: among the recipes we tried, better traces and more of them raised scores relative to a weak fine-tune, but **none recovered the base** on this DEV set. The owner stopped training after S3. **S5, S6, and a second S3 seed** were left unrun by that stop. A **token-matched control was never authorized** and was not run.

---

## 1. Question and design

- **Task:** exact frequent-itemset answers (exact-all) from table prompts.
- **Model:** Qwen3.5-9B + LoRA (r32/α32), lr 1e-4, 2 epochs, assistant-only loss.
- **Split:** frozen train / DEV; **TEST untouched** (not accessed for this report).
- **Budget:** B\* = **32,768** thinking tokens (frozen).
- **DEV:** frozen §14 **193-case** draw; adapter seed *k* ↔ draw-index *k−1* (seed and draw effects are therefore confounded).
- **GPUs:** only GPU2 for later runs; GPU0/1 foreign. (R0 seed 1 trained earlier on GPU1.)
- **Example counts / steps:** R0/RT/R0M = 4,000 examples; S3 = 8,000. RT and R0M used **104** optimizer steps (2 epochs); S3 used **210**; ordinary R0 used **44**. R0M set `batch_tokens=26,700` to hit 104 steps on R0-length data.

**Completed vs replaced:** Original star training arms that finished under this closure: **R0 × 3**. Owner-approved prospective deviations then produced **RT × 2**, **R0M × 2**, **S3 × 1** (trace_v1 format). **S5** and **S6** (registered star arms) **did not run**.

## 2. All arms — exact-all at B\*=32768

| arm | seed / draw | exact-all |
|---|---|---|
| **base** | d0 / d1 | **0.642** |
| base | d2 (for R0_s3 only) | **0.653** |
| R0 | s1 / d0 | **0.171** |
| R0 | s2 / d1 | **0.171** |
| R0 | s3 / d2 | **0.145** † |
| R0M (104 steps, R0 data) | s1 / d0 | **0.264** |
| R0M | s2 / d1 | **0.249** |
| RT (trace_v1, 4,000 examples) | s1 / d0 | **0.389** |
| RT | s2 / d1 | **0.415** |
| **S3** (trace_v1, 8,000 examples) | s1 / d0 | **0.487** |

† Seed 3 pairs with draw 2; base on that draw is 0.653 (vs R0 0.145 → −0.508).

### Outside the main FT comparison — H1 budget contrast (DEV descriptive only)
On a **separate** set (196 cases, 2 draws; not the 193 FT draw): exact-all at **131,072** vs **8,192** thinking tokens. Estimate **+6.89 pp**, p = 0.0056 (unadjusted descriptive), 95% CI [0.018, 0.120]. Not the TEST confirmatory family; not used to rank R0/RT/R0M/S3. Distinct from **H1-solve** (Oliver’s hand-solve of 15 DEV cases — still outstanding).

**Contamination (D011-65):** 86 / 459 groups flagged; primary keeps all cases; exclusion is sensitivity only.

## 3. Key paired contrasts (95% cluster-bootstrap CIs)

Cluster unit = analysis cell from the SAP-A extractor (same as D011-63/68/69/70). CIs cover **case sampling**, not training-seed variance. Observed seed spread is ~2–3 pp for R0 and RT — small next to the ~15.5 pp S3−base gap, but S3 itself has only one seed.

| contrast | estimate | 95% CI | note |
|---|---|---|---|
| RT_s1 − R0_s1 | +0.218 | [0.166, 0.275] | first RT pilot |
| RT_s1 − R0M_s1 | +0.124 | [0.073, 0.181] | label: **does not explain** |
| R0M_s1 − R0_s1 | +0.093 | [0.057, 0.135] | 104 vs 44 steps alone |
| RT_s2 − R0_s2 | +0.244 | [0.187, 0.306] | RT > R0 replicates |
| RT_s2 − R0M_s2 | +0.166 | [0.109, 0.228] | label: **does not explain** |
| R0M_s2 − R0_s2 | +0.078 | [0.031, 0.124] | 104 vs 44 steps alone |
| Pooled RT−R0M (secondary) | +0.145 | [0.101, 0.194] | two-seed |
| **S3 − R0** (format+scale) | **+0.316** | **[0.259, 0.378]** | 61 vs 0 discordant |
| **S3 − RT** (scale, format held) | **+0.098** | **[0.047, 0.150]** | 23 vs 4 |
| **S3 − base** | **−0.155** | **[−0.228, −0.083]** | still below base |
| RT_s1 − base | −0.254 | [−0.326, −0.181] | |
| RT_s2 − base | −0.228 | [−0.290, −0.166] | |

**D011-68 label rule (disclosed post-RT1):** “does not explain” if CI lower bound > 0 **and** estimate ≥ 0.109 (half of the first RT−R0 = 0.218); “step count explains gain” if estimate ≤ 0.109 **and** CI upper < 0.218; else neither. Both seed contrasts met **does not explain**. That rules out “step count alone accounts for the whole RT advantage”; it does **not** isolate format from token/compute exposure.

**D065 sensitivity (27 DEV cases removed, n=166):** S3−R0 +0.343 [0.277, 0.410]; S3−RT +0.096 [0.042, 0.151]; **S3−base −0.114 [−0.193, −0.036]** (same exclusion mask; S3−base computed post-hoc for this write-up with the registered extractor/contrast code — not stored in the original `D70_SCORES.json`, which only had S3−R0 / S3−RT under sensitivity). Same direction as primary; gap to base shrinks but remains negative.

Contrasts use unrounded case-level means (arm table shows three-decimal rounding). Descriptive identity: (S3−R0) 0.316 ≈ (RT−R0) 0.218 + (S3−RT) 0.098.

### Post-hoc by table type (not pre-registered)
Exact-all on the same 193 DEV cases, split by surface:

| arm | attribute (n=115) | transaction (n=78) |
|---|---|---|
| base | 0.678 | 0.590 |
| R0_s1 | 0.043 | 0.359 |
| RT_s1 | 0.148 | 0.744 |
| S3_s1 | 0.252 | 0.833 |

Fine-tunes are strong on **transaction** tables and weak on **attribute** tables; base is stronger on attribute. This is consistent with the TRAIN mix being ~98.3% transaction (51,235 / 52,123) while DEV is 115/193 attribute — a **plausible partial** account of the base–FT gap, still not a full causal proof (RT/S3 subset mixes vs R0 not separately tabulated here).

## 4. Honest limitations

- **None of the tested recipes beat base** (~0.64). Scope is this LoRA setup, ≤8k examples, this split — not “fine-tuning cannot.”
- **Matched steps ≠ matched tokens/compute.** R0M matched 104 optimizer steps; supervised tokens/epoch ~2.79M for R0/R0M vs ~6.69M for RT (**~2.4×**; D011-68).
- **RT/S3 format** (trace_v1 instead of the original scratch) was an **owner-approved prospective deviation** (t147u / t149s1343), not the original star plan.
- **S3 is a single seed.** No S3 seed 2. Case-bootstrap CIs ignore training-seed noise.
- **TRAIN vs DEV table-type mix** + the post-hoc surface split above: possible **partial** contributor; not proven as the sole cause.
- Reading thresholds 0.109 / 0.218 were set **after** the first RT pilot (disclosed).
- Trace text is gold-derived; not evidence of model “reasoning.”
- **DEV only; TEST untouched.**
- **Orchestrator crash (D011-70):** after S3 eval finished **193/193** (`n_ok=193`, `n_missing=0` in summary; no generation rerun), `d70_orchestrate.sh` died under `set -u` (`st()` / unbound `$3`). The **watchdog** invoked the registered `d70_score.py` unchanged (repo md5 matched); wrote Hub `~/c27_ops/d70/D70_SCORES.json` (sha256 `6998569f6ec7d4bdebed2b7e6e50d215c55cad7c17ae432dcaee10b75c4ee345`). Paired contrasts and the two registered sensitivities were produced by that scorer; S3−base sensitivity above is additive for this write-up. Later fix: `${3:-}`.
- Other disclosed deviations: N5 allowlist extensions; R0_s1 on GPU1 vs later GPU2; example-order differences when data shas change; RT has 2 seeds vs R0’s 3.

## 5. What was not run

| item | status |
|---|---|
| S5 | **not run** — owner stopped after S3 (t155s1378) |
| S6 | **not run** — owner stopped after S3 (t155s1378) |
| Second S3 seed | **not run** — owner stopped after S3 (t155s1378) |
| Token-matched control | **not run — never authorized** (unchanged by the stop) |

**Still outstanding (owner work):** **H1-solve** — Oliver’s hand-solve of 15 DEV cases.  
**Holds:** Day-22 and item 249 remain held (campaign process holds; not accuracy results).

## 6. D-33 timeline note

Day 0 ≈ 25 Oct 2026; report date 9 Nov ≈ **15 calendar days** into a ~**30-day** budget. Only **one** GPU (GPU2) was available for our jobs. Prior D-33 re-projection already exceeded 30 days on actual GPUs; **D-4** (more GPUs / budget) stays escalated. Training stopped by owner before S5/S6, so remaining star wall-clock is moot unless training is reopened. No arm accuracy entered the projection.

## 7. Bottom line for the supervisor

Among the LoRA recipes we tried, near-answer scratch fine-tuning scored far below the untuned base on DEV exact-all; a step-by-step training format scored higher, and scaling to 8,000 examples scored higher still (**0.487**), but **no finished arm reached base (~0.64)**. Matched-step controls, under the pre-registered label rule, read that **step count alone does not account for the whole RT advantage**; format and token volume stay confounded. A post-hoc split shows fine-tunes doing far better on transaction than attribute tables, matching a severe TRAIN/DEV surface imbalance. This is the write-up at training closure: **S5, S6, and S3 seed 2** were left unrun by the owner stop; a **token-matched control was never authorized**; **H1-solve** remains outstanding; **TEST was not accessed**.
