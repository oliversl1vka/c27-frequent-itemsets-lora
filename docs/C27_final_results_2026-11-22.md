# C27 final results — 22 November 2026 (Europe/Prague)

**Banner:** DEV write-up with a TEST addendum (§8) at the end of authorized exploratory training, covering (i) the completed registered star plan through S6 and (ii) the post-plan exploratory E-series (10–22 Nov). This file supersedes the 9 Nov closure snapshot as the current DEV results report; that snapshot is kept as history in `docs/C27_final_results_2026-11-09.md`. **Every main-comparison result is on the frozen DEV 193-case draw, specifically draw 0**, except the noted R0 seed-3 pairing (draw 2) and the separate H1 side analysis (196 cases). **TEST update (23 Nov 2026):** the single pre-registered TEST evaluation (D011-90) has now been run and scored once. §8 below and `docs/C27_TEST_results_2026-11-23.md` give the result. §§1–7 are unchanged DEV text from 22 Nov; where they say TEST was untouched, that was true when they were written.

**Audience:** Oliver Slivka and thesis supervisor.  
**Authority:** owner widget **t160s1409 (13:30 CET, 10 Nov 2026):** *“Start new A/B experiments to try to beat the base model.”* Report update requested **t165u (21:06 CET, 22 Nov 2026).** The 9 Nov snapshot was written under t155s1378 (training stop); training later reopened (D011-72) to finish S5/S6, then this exploratory series.  
**Sources on disk only:** official score files under `audit/d050/trace/` and `audit/d050/sapa/`. Earlier star-arm means (R0, R0M, RT, S3, and base on draw 2) come from `D63_R0_SCORES.json`, `D67_RT_SCORES.json`, `D68_SCORES.json`, `D69_SCORES.json`, and `D70_SCORES.json`. Post-9-Nov scores come from `D72_SCORES.json`, `D75_SCORES.json`, and `D76`–`D82` plus `D84`–`D88` (there is no D73 or D74 score file; those ids are pin/launch packages). Sha256 prefixes: D72 `7da98d9d11a3`, D75 `6bc0d4f3b45d`, D76 `7e6c69333100`, D77 `350d580fbf80`, D78 `b8cdea35e524`, D79 `a9d67082b1b7`, D80 `32fcf0dc06b5`, D81 `8fc1b88a2655`, D82 `342b9db697b5`, D84 `da474c1711f3`, D85 `aa882028f8e8`, D86 `5ff72c56c4de`, D87 `a4b5b24a1d2c`, D88 `4dc97eae6070`. Matching addenda are the plain-language source for confounds, crash facts, and eval walls. **No invented figures.** D011-83 produced **no scores** (training failure; see §2). The H1 contrast is carried from the 9 Nov snapshot and was not recomputed for this file.  
**Formal review:** Sonnet `d089_final_results_sonnet_20261122` — **APPROVE_WITH_CHANGES**. The wording below addresses that review’s blockers and majors.

---

## Plain-language summary

> **TEST result (23 Nov):** on the 735 held-out TEST cases, E4 pooled scores **0.835** against base **0.648**, a gain of **+18.7 pp** (95% CI +15.6 to +22.0; one-sided p ≤ 1×10⁻⁵, the resampling floor). The pre-registered rule says **E4 beats base on TEST**. See §8.

We asked whether **the LoRA recipes we actually ran** on Qwen3.5-9B could match or beat the untuned base on a frozen DEV set (193 cases, 32,768-token thinking budget).

On 9 Nov, after the first recipes — a near-answer “scratch” pad, a step-by-step training trace, and a scale-up to 8,000 examples — **none had beaten the base** (about **0.64** exact-all; the best of those arms, S3, was **0.487**). The owner stopped training, then reopened it to finish the remaining registered arms, and then authorized a new exploratory series aimed at beating the base.

That later series changed the picture:

1. **Raising the learning rate, then adding data, took a recipe past the base.** E1 (same 4k mix as S6, lr 2e-4 only) scored **0.565**, still below base. E2 (8k, one seed) scored **0.679** — the first point estimate *above* base, but its 95% CI versus base still included 0 (p=0.23), so this is **not a confirmed beat**. E6 (16k, two seeds) scored **0.788** and **0.819** (pooled **0.803**) and was the **first clear 95% gain versus base**, confirmed in direction on a second seed.
2. **On the 16k mix, 4 epochs beat 2 epochs, and the duration direction was also positive on a second seed.** E4 seed 1 scored **0.870**; the official primary versus the matched 2-epoch E6 seed 1 was +8.3 pp (p=0.00048). Seed 2 was first attempted on 13 Nov, crashed with no scores, and was rerun from scratch on 16 Nov (owner instruction); the official seed-2 score is **0.865**. The seed-2 duration contrast versus E6 seed 2, a pre-declared secondary on the same DEV cases, was also positive. The two-seed E4 mean is **0.868**. **Six epochs showed no improvement** on the one seed that was run (E8, **0.845**; the pre-declared reading is inconclusive). A wider adapter (E5, LoRA r=64, one seed, **0.865**) was a **plateau** versus E4.
3. **A 32k mix at 2 epochs roughly tied E4, but that comparison is confounded.** E7 scored **0.860** / **0.870** (pooled **0.865**). The E7 versus E6 contrast is not a pure data-size effect (about 2× optimizer steps, an extended synthetic pool, and 70 of E6’s 16k mix rows absent). E7 and E4 have nearly the same step counts (928 versus 924–925), so their tie is closer to a confounded mix comparison at similar steps than a steps mismatch. Extending that 32k mix to 4 epochs (**E9**) looked strong on seed 1 (**0.896**, +3.6 pp versus E7 seed 1, p=0.0198). **Seed 2 did not confirm the gain** (**0.881**, +1.0 pp versus E7 seed 2, p=0.40, a plateau). E9’s two-seed mean (**0.889**) is the highest two-seed point estimate; official additional (not primary) contrasts of E9 versus E4 exist in the D87/D88 score files and are descriptive only, and they still carry the E7 confounds.

**Every finished trained recipe from E6 onward sits well above the base on this DEV set** (0.64 versus about 0.80–0.89). The best two-seed setting with a clean, confirmed-in-direction one-factor duration contrast is **E4 (16k examples, 4 epochs, LoRA r=32)**. That “best” label is an outcome-aware DEV definition, not a claim that E4 must remain best on TEST. All of this is **DEV only**. **TEST has never been touched.**

---

## 1. Question and design

- **Task:** exact frequent-itemset answers (exact-all) from table prompts.
- **Model:** Qwen3.5-9B + LoRA. S6 already used assistant-only loss, `--max_len 24576`, 2 epochs, LoRA r=32 / α=32, and the pinned 20% c27gen mix, at lr 1e-4. **E1 changed only the learning rate, to 2e-4.** From E1 onward those other settings were held unless an arm’s one factor changed them (epochs for E4/E8/E9; LoRA rank for E5; example count for E2/E6/E7). GPU2 only.
- **Split:** frozen train / DEV. **TEST untouched** (not accessed for this report, and not accessed at any earlier campaign step).
- **Budget:** B\* = **32,768** thinking tokens (frozen).
- **DEV:** frozen 193-case draw. The earlier star arms paired adapter seed *k* with draw-index *k−1*. **The E-series reused DEV draw 0 for every seed**, including seed 2. Case-bootstrap CIs cover **case sampling only**, not training-seed variance.
- **Example counts:** S6/E1 = 4,000; E2 = 8,000; E4/E5/E6/E8 = 16,000; E7/E9 = 32,000. All later mixes are a pinned 20% c27gen / 80% parent blend.
- **Series policy (D011-76):** exploratory and **outcome-aware**. One factor changed per arm. The same DEV 193 × draw 0 is reused with **no multiplicity adjustment**. A “beats base” claim meant to be robust was stated to need fresh confirmation data, not further reads of this DEV draw. **No informal R\* selection. No TEST.**
- **Arm labels:** E3 was reserved in the D011-76 queue for a higher synthetic share (40%) and was **never run**. After E2, the next launched arm was E6 (16k data), chosen outcome-aware over E3, E4, and E5 at that fork; E4 and E5 were run later as their own one-factor arms. There is no missing scored E3 result.

**What was completed after the 9 Nov snapshot:** registered star arms **S5** and **S6** (one seed each), then the exploratory arms **E1, E2, E6×2, E7×2, E4×2** (seed 2 after a failed first attempt), **E8×1, E5×1, E9×2**. S3 seed 2 and a token-matched control were still not run (the control was never authorized). The ~21 Nov finish-by for new training has passed; this report does not launch a new arm.

---

## 2. All arms — exact-all at B\*=32768 (DEV, n=193)

Three-decimal rounding of the official unrounded case-level means. Counts are exact (k/193). Pooled rows are the case-level mean of the two official seeds.

| arm | setup | seed | exact-all | k/193 |
|---|---|---|---|---|
| **base** | untuned | draw 0 | **0.642** | 124 |
| R0 | scratch, 4k, 2 ep, lr 1e-4 | s1 / s2 / s3 | 0.171 / 0.171 / 0.145 | 33 / 33 / 28 |
| R0M | scratch, 104 steps | s1 / s2 | 0.264 / 0.249 | 51 / 48 |
| RT | trace_v1, 4k, 2 ep | s1 / s2 | 0.389 / 0.415 | 75 / 80 |
| S3 | trace_v1, 8k, 2 ep | s1 | 0.487 | 94 |
| S5 | registered follow-on | s1 | 0.430 | 83 |
| S6 | 4k, 20% synth, lr 1e-4, 2 ep | s1 | 0.477 | 92 |
| E1 | S6 mix, **lr 2e-4**, 4k, 2 ep | s1 | 0.565 | 109 |
| E2 | 8k, lr 2e-4, 2 ep | s1 | 0.679 | 131 |
| E6 | 16k, lr 2e-4, 2 ep | s1 / s2 / **pooled** | 0.788 / 0.819 / **0.803** | 152 / 158 / 155 |
| E7 | 32k, lr 2e-4, 2 ep | s1 / s2 / **pooled** | 0.860 / 0.870 / **0.865** | 166 / 168 / 167 |
| E4 | 16k, lr 2e-4, **4 ep**, r=32 | s1 / s2 / **pooled** | 0.870 / 0.865 / **0.868** | 168 / 167 / 167.5 |
| E8 | 16k, lr 2e-4, **6 ep**, r=32 | s1 | 0.845 | 163 |
| E5 | 16k, 4 ep, **LoRA r=64** | s1 | 0.865 | 167 |
| E9 | 32k, lr 2e-4, **4 ep**, r=32 | s1 / s2 / **pooled** | 0.896 / 0.881 / **0.889** | 173 / 170 / 171.5 |

R0 seed 3 is still paired with DEV draw 2, where base is 0.653 (28/193 versus 126/193). All E-series scores, and S5/S6, use DEV draw 0, where base is 124/193.

**E4 seed-2 crash (no scores):** run `E4_s2_20261113_043928` stopped at step 917/924 (last metrics 17:49:54 CET, 13 Nov), kind `TRAINING_FAILED_INFRA_SUSPECTED`. No eval, no scores. The step-884 checkpoint (346,294,736 bytes, mtime 17:21:33 CET 13 Nov) was left untouched and was not resumed. Oliver authorized a from-scratch rerun on 15 Nov (17:09 CET). Official E4 seed-2 scores are from `E4_s2_20261116_060321` only.

### Outside the main FT comparison — H1 budget contrast (DEV descriptive only)

On a **separate** set (196 cases, 2 draws; not the 193 FT draw): exact-all at **131,072** vs **8,192** thinking tokens. Estimate **+6.89 pp**, p = 0.0056 (unadjusted descriptive), 95% CI [0.018, 0.120]. These figures are carried from the 9 Nov snapshot and were not recomputed here. Not the TEST confirmatory family; not used to rank any FT arm. Distinct from **H1-solve** (Oliver’s hand-solve of 15 DEV cases — still outstanding).

**Contamination (D011-65):** 86 / 459 groups flagged; primary analyses keep all 193 cases; exclusion of 27 cases (n=166) is sensitivity only. Official D065 figures for the E-series primaries are in the same score files. Direction was unchanged for the data-size, duration, and vs-base primaries that were already clearly signed on n=193 (for example E6_s1 − E2 +0.108, p=0.00048; E6_s1 − base +0.181, p≈0.00002; E4_s1 − E6_s1 +0.090, p=0.00017; E9_s1 − E7_s1 +0.042, p=0.00830; E9_s2 − E7_s2 +0.018, p=0.275, still not significant). One exception to note, without changing the official n=193 reading: E8_s1 − E4_s1 on n=166 has a 95% CI entirely below 0 ([−0.066, −0.006], one-sided p=0.996), whereas the official n=193 CI includes 0 and remains inconclusive. D065 was not used to pick a winner.

---

## 3. Pre-declared primary contrasts (95% cluster-bootstrap CIs)

Cluster unit = analysis cell from the SAP-A extractor. Alternative is one-sided **greater** unless noted. p-values marked p≈0.00001 are at the sign-flip floor (1/100,001; B=100,000). CIs cover case sampling only. Estimates use the official unrounded means, shown here to three decimals.

| contrast | official primary of | estimate | p | 95% CI | reading |
|---|---|---|---|---|---|
| S5_s1 − RT_s1 | D011-72 | +0.041 | 0.0764 | [−0.005, 0.093] | did not beat RT; still below base (−0.212) |
| S6_s1 − RT_s1 | D011-75 | +0.088 | 0.00469 | [0.031, 0.150] | beat RT; still below base (−0.166) |
| E1_s1 − S6_s1 | D011-76 | +0.088 | 0.00335 | [0.031, 0.145] | lr 2e-4 beat S6; still below base (−0.078, p=0.969) |
| E2_s1 − E1_s1 | D011-77 | +0.114 | 0.000060 | [0.062, 0.166] | 8k beat 4k. Secondary vs base +0.036, p=0.231, CI [−0.036, 0.109] — first point estimate above base, **not a confirmed beat** |
| E6_s1 − E2_s1 | D011-78 | +0.109 | 0.00028 | [0.057, 0.166] | 16k beat 8k. Secondary vs base **+0.145**, p=0.00031, CI [0.073, 0.218] — **first clear 95% gain versus base** |
| E6_s2 − base | D011-79 | +0.176 | 0.000020 | [0.109, 0.244] | **vs-base gain confirmed in direction** on seed 2 (158/193). E6 pooled 0.803 |
| E7_s1 − E6_s1 | D011-80 | +0.073 | 0.00783 | [0.021, 0.124] | statistically clear, but **not a pure n effect** (see confounds) |
| E7_s2 − base | D011-81 | +0.228 | ≈0.00001 | [0.166, 0.295] | vs-base again clear. Secondary E7_s2 − E6_s2 +0.052, p=0.0111, CI [0.016, 0.093]. E7 pooled 0.865 |
| E4_s1 − E6_s1 | D011-82 | +0.083 | 0.00048 | [0.041, 0.130] | **4 epochs beat 2 epochs** on the 16k mix (seed 1). E7_s1 − E4_s1 −0.010, CI [−0.047, 0.026], equivalent at SESOI — a tie, but E7 vs E4 is confounded |
| E4_s2 − base (see correction C1 below) | D011-85 | +0.223 | ≈0.00001 | [0.155, 0.290] | official primary of the from-scratch seed-2 rerun (expected-positive). Secondary E4_s2 − E6_s2 **+0.047**, p=0.0170, CI [0.010, 0.083] — duration direction also positive on seed 2, on the same DEV cases. E4_s2 − E4_s1 −0.005, two-sided p=1.00, equivalent at SESOI. E4 pooled 0.868; E4 pooled − base +0.225, CI [0.161, 0.290] |
| E8_s1 − E4_s1 | D011-84 | −0.026 | 0.955 (greater) | [−0.062, 0.005] | **6 epochs did not beat 4.** Two-sided p=0.267; 90% CI [−0.057, 0.000] is not inside ±SESOI (±0.05), and the 95% CI includes 0, so the pre-declared reading is **inconclusive** (not a confirmed drop, not a plateau, not a win). No improvement was observed on this seed |
| E5_s1 − E4_s1 | D011-86 | −0.005 | 0.714 (greater) | [−0.041, 0.031] | **r=64 did not beat r=32.** Two-sided 90% CI [−0.036, 0.026] is inside ±SESOI — **plateau** (one seed) |
| E9_s1 − E7_s1 | D011-87 | +0.036 | 0.0198 | [0.010, 0.067] | seed-1 duration gain on the 32k mix (two-sided p=0.0390). Highest single-seed score (173/193). Versus E4 still confounded; additional E9−E4 contrasts are descriptive only |
| E9_s2 − E7_s2 | D011-88 | +0.010 | 0.400 | [−0.031, 0.052] | **seed-1 gain not confirmed.** Two-sided p=0.804; 90% CI [−0.021, 0.041] inside ±SESOI — **plateau**. Positive point estimate and CI overlap with the seed-1 interval: neither a failed replication nor a win. Descriptive E9 pooled − E7 pooled +0.023, p=0.054, is upward-biased by the outcome-aware selection of seed 1 and is **not a confirmation** |

### Confounds and caveats (plain words)

- **Outcome-aware series, no multiplicity adjustment.** Later arms were chosen with earlier DEV scores in view, always on the same 193 cases. p-values are not a family-wise error rate. A crude Bonferroni over the ~14 listed primaries is not the series rule; it would leave the seed-1 E4 duration primary (p=0.00048) standing, but not the seed-2 E4−E6 secondary (p=0.017).
- **CIs ignore training-seed noise.** Observed two-seed spreads were small (E6 +3.1 pp, E4 −0.5 pp, E7 +1.0 pp, E9 −1.6 pp) next to the E4/E7/E9 gaps versus base (about 22–25 pp; E6 is smaller, +14.5 and +17.6 pp). Several arms have only one seed: E1, E2, E8, E5, and the late star arms S5/S6 (and S3).
- **E7 / E9 versus E6 / E4 are not pure data-size or “more data at 4 epochs” effects.** Official observed steps: E6 462, E7 928 (about 2×), E4 924–925, E4 seed-2 rerun 924. The synthetic pool was extended 4,000→8,000, replacement slots were re-derived over 32,000 indices, and **70 of E6’s 16,000 mix rows are absent from E7** (55 kept real, 15 synth). Those confounds carry into every E9 versus E4 comparison. E7 versus E4 is nearly step-matched (928 versus 924–925).
- **Duration contrasts are one-factor in the registered sense** (epochs changed, mix held) but are not a pairing of training stochasticity: because the recipes differ in epochs, data order can diverge after epoch 1. That caveat applies to **E4 versus E6** as well as to E9 versus E7. “Seed-matched” means comparison by training-seed label; the bootstrap pairing is on the 193 cases, not a new case sample. For E4, seed 2’s duration contrast is a secondary, on the same DEV cases as seed 1.
- **E9 duration on 32k:** seed 2 **did not confirm** the seed-1 gain (plateau, +1.0 pp). That is not a failed replication.
- **E4 is the clean two-seed duration result** (4 vs 2 epochs on the same frozen 16k mix). E8 and E5 are single-seed and showed no improvement on it.
- **Matched steps still do not mean matched tokens** for the earlier R0M control (unchanged from the 9 Nov snapshot).

---

## 4. Honest limitations

- **DEV only; TEST untouched.** No TEST result exists, so none is being withheld. Nothing in this file is a TEST confirmatory result.
- Scope is this LoRA setup, these mixes, this split — not a claim that some other recipe could not do better, or worse, on another set.
- The E-series is exploratory and outcome-aware. It is not formal R* selection and not the original star-plan TEST family.
- E1, E2, E8, and E5 have one seed each. A single non-significant 6-epoch or r=64 contrast does not prove that those knobs could never matter. E2’s “first point estimate above base” is also one-seed and unconfirmed versus base.
- The 32k mix is not a set superset of the 16k mix (the 70-row slot issue above). Do not sell E7 or E9 as a pure “more data” win over E6 or E4.
- D065 exclusion (n=166) is sensitivity only; it was not used to pick a winner.
- Trace text is gold-derived; not evidence of model “reasoning.”
- **Failed E4 seed-2 rundir** `E4_s2_20261113_043928` and its step-884 checkpoint remain untouched.
- **Still outstanding (owner work):** **H1-solve** — Oliver’s hand-solve of 15 DEV cases.
- **Holds:** Day-22 and item 249 remain held (campaign process holds; not accuracy results).
- Other disclosed deviations from the 9 Nov snapshot still apply where they affect the earlier arms (RT/S3 format change, N5 allowlist, R0_s1 on GPU1, orchestrator crash after S3 eval had already finished 193/193).

---

## 5. What this does — and does not — settle

| question | DEV answer |
|---|---|
| Did any tested recipe beat the untuned base? | **Yes, from E6 onward, clearly, on this DEV draw.** E2 was first above base on the point estimate but not confirmed (one seed). E1 and all pre-E star arms stayed below base. |
| Is 4 epochs better than 2 on the 16k mix? | **Yes on seed 1 (official primary).** The seed-2 duration contrast versus E6_s2 was also positive (secondary, same DEV cases). |
| Do 6 epochs help on the 16k mix? | **No improvement observed on the one seed that was run** (E8; official reading inconclusive). |
| Does a wider adapter (r=64) help? | **No gain on the one seed that was run** (E5 plateau vs E4). |
| Does 32k at 2 epochs beat 16k at 4 epochs? | **Not shown.** The two-seed means are essentially tied (0.865 vs 0.868), and the comparison is confounded. Official steps are nearly matched (928 vs 924–925). |
| Does 4 epochs help on the 32k mix (E9 vs E7)? | **Seed 1 yes; seed 2 not confirmed** (plateau, +1.0 pp). E9’s two-seed mean is higher than E4’s; that comparison is descriptive and still confounded. |
| Which recipe is the best two-seed, one-factor setting? | **E4 (16k, 4 epochs, r=32)**, under the outcome-aware DEV definition “clean duration contrast confirmed in direction on two seeds.” E6, E7, and E9 are also two-seed and clearly above base; E9 is the highest two-seed *point estimate*, not a confirmed one-factor winner versus E4 or E7. |

A further E-series training seed would not change this DEV story. The ~21 Nov finish-by for new training has passed.

---

## 6. Proposed pre-registration for a TEST evaluation (as proposed 22 Nov; run 23 Nov — see §8)

This section is a **proposal only**, written under t165u. It does not unlock TEST, does not authorize decrypt or eval, and reports **no TEST scores**. The default below follows that 22 Nov request: evaluate the best *two-seed-confirmed* recipe, plus the untuned base as the reference.

**Selection rule (declared in advance, outcome-aware on DEV).** “Best two-seed-confirmed” here means E4: the only later recipe with a clean one-factor duration contrast whose direction was also positive on a second seed, on the same frozen 16k mix. E6, E7, and E9 also have two seeds and are clearly above base on DEV; E9 has the highest two-seed point estimate (0.889). Those are not substituted in after TEST is seen. The DEV E4 pooled mean (0.868) is a winner’s-curse-biased predictor and **must not be read as the expected TEST value**.

- **Cases:** the frozen TEST set has **n = 735** cases, from the aggregate-only file `manifests/test_sample_summary.json` (`n_cases`: 735; `cases_sha256` `01a60d24c9da6ee22efb9f14a0a41e25716c4847ee449ac9045b8bf7ce9a290b`; source fill 185 DSLD + 294 FDC + 256 open; shortfall 0). This count is taken from that committed summary. The TEST cases themselves have not been opened, decrypted, or listed for this report.
- **Arms (already trained; no new training):** E4 seed 1 (`E4_s1_20261112_143748`) and E4 seed 2 (`E4_s2_20261116_060321`) — 16k examples, 4 epochs, LoRA r=32, lr 2e-4 — plus the untuned **base**. The DEV base eval id `d50_20261104_174758` identifies the already-scored DEV baseline only; **base on TEST requires a new TEST inference of the same untuned model**, not a reuse of those DEV generations. The failed rundir `E4_s2_20261113_043928` remains unused.
- **Metric and budget:** exact-all, B\* = 32,768, same SAP-A extractor and paired cluster bootstrap (B=100,000 sign-flip, 10,000 CI resamples, seed 0) as the DEV official scores.
- **Draw:** one TEST draw (draw-index 0), matching the E-series DEV protocol (all E4 seeds were scored on a single DEV draw). Multiple TEST draws were contemplated in earlier SAP-A discussion for a different (star-plan) family; they are not part of this default.
- **Official primary contrast:** case-level **E4 pooled (seed 1 and seed 2) − base**, one-sided greater, on all 735 TEST cases. This is the confirmatory “does the best two-seed-confirmed recipe beat the untuned base on the held-out set?” question.
- **Decision rule:** reject the one-sided null at **α = 0.05** if the official primary p-value is < 0.05 **and** the 95% CI lies entirely above 0. Otherwise the primary does not show a TEST beat of base; a CI that includes 0 is not a confirmed deficit either. There is **one look** at TEST under this package. All pre-declared primaries and secondaries will be reported, including non-significant ones. No further arm, seed, or threshold is chosen from TEST.
- **Failed or incomplete generations:** any case with a missing, crashed, or unparsable generation is scored as exact-all incorrect (the DEV convention). If more than 5% of cases in any arm are missing or in error, scoring stops and the package is reported as incomplete; it is not patched by a silent rerun. A registered rerun, if needed, must disclose the failure.
- **Pre-declared secondaries (not for winner-picking):** each E4 seed versus base (one-sided greater); E4 seed 2 versus E4 seed 1 (two-sided, descriptive). No E7/E9, no E8/E5, and no informal substitution of a higher DEV point estimate after seeing TEST.
- **Contamination:** the D011-65 27-case DEV mask does **not** automatically transfer to TEST. No TEST contamination probe has been run (that would itself be TEST access). The primary keeps all 735 cases.
- **Can the frozen pipeline run this read-only today?** **No, not as currently frozen.** Official DEV scoring (`audit/d050/sapa/dev_dryrun.py` and the arm score scripts) has an explicit **TEST path guard** and will refuse TEST-looking inputs. TEST cases live in the vault ciphertext `test_cases.age` and have never been decrypted for evaluation. A later authorized package would need a reviewed, fail-closed TEST eval path: decrypt on the Hub only, no TEST write into the c27 repo, no training, no touch of foreign GPUs or the failed E4 checkpoint. That path does not exist in the frozen DEV pipeline today.
- **GPU-time estimate (scale only; TEST has not been timed):** official DEV eval walls for 193 cases were about **7–18 minutes** (examples from the official addenda: E1 416 s, E6_s1 422 s, E4_s2 rerun 452 s, E7_s2 658 s, E8 991 s, E2 1,077 s). Scaling by 735/193 ≈ 3.81 gives about **25–70 minutes per arm**. Three sequential GPU2 evals (E4_s1, E4_s2, and a new base TEST inference) therefore come to about **1.3–3.5 hours** of GPU2 time, plus a short CPU scoring step. This is a scale from DEV walls, not a TEST measurement. Whether base sits toward the slower end is not known and is not assumed here.

Nothing in §6 is an instruction to start that evaluation.

---

## 7. Bottom line for the supervisor

Among the LoRA recipes we tried, the early scratch and short step-by-step fine-tunes stayed well below the untuned base on DEV exact-all (base **0.642**, S3 **0.487**). After the owner authorized a new exploratory series, scaling the data and then training for 4 epochs produced a clear gain versus base. The two-seed 16k, 4-epoch recipe (**E4**) scores **0.868** on this DEV set, about 22–23 points above base (E4 pooled − base +0.225). Six epochs showed no improvement on the one seed that was run, and a wider adapter did not improve on E4. A 32k mix can score as high or slightly higher (E9 pooled **0.889**), but the 32k comparisons are confounded, and the 4-versus-2-epoch gain on 32k **was not confirmed on seed 2 (plateau, +1.0 pp)**. **Every accuracy number in this report is DEV-only. TEST has never been touched; no TEST result exists, so none is being withheld.** The recommended next measurement, if TEST is unlocked, is a single pre-registered evaluation of both E4 seeds plus a new base inference on the 735 frozen TEST cases — no new training.

**Still outstanding:** H1-solve (owner). Day-22 and item 249 remain held.

---

## 8. Held-out TEST result (23 Nov 2026, D011-90, one look)

Source: `audit/d090/test_scores/TEST_SCORES.json`, released by vault `score-test` run 45133351033 (Oliver-dispatched, 08:44–08:46 CET). The pre-registration is in `decisions/2026-11-22_D011-90_TEST_preregistration.md`. Full addendum with confounds: `docs/C27_TEST_results_2026-11-23.md`.

| Arm (n=735, B\*=32768, draw 0) | TEST exact-all | Correct | DEV (n=193) |
|---|---|---|---|
| base (fresh TEST inference) | **0.648** | 476 | 0.642 |
| E4_s1 | **0.827** | 608 | 0.870 |
| E4_s2 | **0.842** | 619 | 0.865 |
| E4 pooled | **0.835** | — | 0.868 |

- **Primary (confirmatory):** E4 pooled − base = **+0.187** (95% cluster-bootstrap CI [+0.156, +0.220]; one-sided case-level paired sign-flip p ≤ 1.0×10⁻⁵, the floor 1/(B+1) for B = 100,000; the true p is smaller). Cases where E4 pooled was above base: 191; below base: 50.
- **Decision rule:** reject H0 iff p < 0.05 and the 95% CI lower bound > 0. It is met: **E4 pooled beats base on TEST.**
- **Secondary (descriptive):**
  - E4_s1 − base: +0.180 [+0.146, +0.215].
  - E4_s2 − base: +0.195 [+0.162, +0.229].
  - E4_s2 − E4_s1: +0.015 [−0.007, +0.037], two-sided p = 0.22; descriptively within ±5 pp (not a pre-registered equivalence test).
- **Where the gain is (descriptive; source and surface are correlated):**
  - dsld source: 0.784 → 0.978. fdc source: 0.643 → 0.952. open source: only 0.555 → 0.596.
  - Transaction surface: 0.655 → 0.972. Attribute surface: 0.643 → 0.748.
  - Largest gold bin (31–60): 0.242 → 0.551.
- **Confounds:** E4 was selected on DEV. Its TEST value is about 3 pp below DEV, which is consistent with, but not demonstrated to be, winner's curse. E9 was not on TEST. The base inference is new. Two seeds only, and E4_s2's trainer differs (D011-85). CIs cover case sampling only. Leakage was checked only at the time of the g2g3-test run, against the train bundle of that time. The later E-series mixes were not re-checked against TEST, and any residual overlap would favour E4 over base. The full list is in the addendum.
- **Process deviations (all logged, none changed the analysis):**
  - Vault provenance moved to pinned hashes (Deviation 1).
  - The gh colour output was fixed with NO_COLOR.
  - Inference waited for a foreign GPU2 job.
  - A false 02:03 stall alarm.
  - Seal exit 9: a false-positive leak scan on 87 pre-decrypt DEV files, and the three TEST vLLM serve logs shredded as a precaution.

**Updated bottom line:** the E4 fine-tune (16k examples, 4 epochs) beats the untuned Qwen3.5-9B base on held-out TEST by about 19 points of exact-all, and the pre-registered test confirms it, subject to the unchecked-leakage caveat. This answers the campaign's main question for that recipe. E9 and other budgets remain DEV-only. **Still outstanding:** H1-solve (owner). Day-22 and item 249 remain held.

## Corrections (23 Nov 2026, after the independent Claude Code review of article v0.4)

- **C1, estimand change for E4 seed 2 (disclosure).** D011-83 registered **E4_s2 − E6_s2** as the primary of the E4 seed-2 run. When that run crashed and was repeated from scratch, D011-85 (line 54) moved it to secondary and made **E4_s2 − base** the primary. D011-85 records that this change was made by the executing agent after the E4_s1, E6, E7 and E8 scores were known, and that Oliver authorised the from-scratch rerun but not separately the estimand swap. The registered primary is therefore E4_s2 − E6_s2: **+0.047, p = 0.0170, 95% CI [0.010, 0.083]** (`audit/d050/trace/D85_SCORES.json`, `secondary_E4_s2_vs_E6_s2`), positive. Table §3 above and the Q&A row on 4 vs 2 epochs should be read with this in mind; no number changes. On 23 Nov 2026 Oliver reviewed the change and did not accept it: E4_s2 − E6_s2 remains the registered primary, and E4_s2 − base is a secondary; the switch is a disclosed deviation.
- **C3, interval label.** The "cluster-bootstrap" intervals in this report are stratified case bootstraps: `primary_analysis.cluster_bootstrap_ci` resamples cases within source × surface × gold-bin cells and keeps each cell's size; no clusters are resampled. Every DEV case comes from a different family (`src/sampler/sampler.py`), so cases are treated as independent within strata. The numbers are unchanged.
- **Per-case DEV scores** for every run are now committed (`audit/d095/DEV_CASE_VECTORS.json`), and `audit/d095/check_dev_case_vectors.py` reproduces every DEV mean and contrast in this report exactly.
