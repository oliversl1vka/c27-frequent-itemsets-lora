# Addendum: D011-81 E7_s2 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-12 ~14:25 CET from Hub `~/c27_ops/d81/D81_SCORES.json` (sha256 `8fc1b88a265591f5d0ae2bcb47b96fc9ebeaf2ba07b12ddf282ec6ecd3e67e6d`), copied unchanged to `audit/d050/trace/D81_SCORES.json`. This does not rewrite the D011-81 launch package. Oliver was already told the live Hub read; this is the official file.

This is an **exploratory post-plan A/B**, not a star arm and not R* selection. It is an **outcome-aware** seed-2 replicate of the E7 32k pin (chosen after E7_s1 scored above E6_s1 and base). The **primary reading is vs base**. The vs-E6_s2 and pooled contrasts carry the D011-80 confounds (pool extension, slot re-derivation, ~2× steps). The pooled contrast is not independent of the outcome-aware E7_s1. CIs cover case sampling only. No TEST. DEV 193 × draw 0 is reused with no multiplicity adjustment. One training seed per arm (two E7 seeds in total).

## Run

- Run: `E7_s2_20261112_004127`. Launch pin co2 `028cb8887f545927d4e1b0006c0723f3dac00259`, orch pid 452291, trainer pid 452431, GPU2 only. Identical E7 32k/20% mix sha `37d6381c…`, pool sha `0a1628ea…`, `--max_len 24576`, lr 2e-4, 2 epochs; only the training seed is 2.
- Train ended ok 14:05:00 CET, 928/928 steps, final loss ≈0.00079, adapter present. Schedule 00:43:45 CET; wall ≈13 h 21 min, ≈51.8 s/step. Packing landed on the same 928 steps as E7_s1; this is observed, not an asserted pin.
- Eval draw 0: n_expected=193, n_missing=0, n_ok=193, n_errors=0, wall 658.12 s.
- Orch `ALL done D011-81 E7_s2 complete` at 14:20:54 CET. At the 14:25:32 CET check, no d81/E7/d68 process remained and pid 452431 was gone. GPU2 was 868 MiB, 0% util. Foreign GPUs were not used. The E7_s1 and E6 rundirs were left untouched.
- A stale `~/c27_runs/train_slot.lock` remained from trainer pid 452431 (payload `{"arm": "E7", "pid": 452431, "seed": 2}`, mtime 00:41 CET). The trainer closes the lock fd on exit but does not unlink the file. Clearance is recorded in RUNLOG after this addendum is FF-pushed, and only after a repeat check that pid 452431 and the orchestrator are still gone and no C27 job is on GPU2.
- Comparators: E7_s1 `E7_s1_20261111_104432`, E6_s1 `E6_s1_20261110_202755`, E6_s2 `E6_s2_20261111_033917`, base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.

## Exact means (168, 166, 152, 158, 124 exact of 193; pooled values are case-level means)

- E7_s2: 0.8704663212435233 (168/193)
- E7_s1: 0.8601036269430051 (166/193)
- E6_s1: 0.7875647668393783 (152/193)
- E6_s2: 0.8186528497409327 (158/193)
- base: 0.6424870466321243 (124/193)
- E7_pooled: 0.8652849740932642 (case-level mean of s1 and s2; equal to 167/193)
- E6_pooled: 0.8031088082901554 (case-level mean of s1 and s2; equal to 155/193)

## Contrasts (SAP-A `contrast`, case-bootstrap CIs)

- **Primary (vs base):** E7_s2 − base = +0.22797927461139897. 95% CI [+0.16580310880829016, +0.29533678756476683]. p=9.99990000099999e-06 (one-sided “greater”). Discordant: E7_s2-only 51, base-only 7. n=193. A positive result here was expected given that both E6 seeds already beat base on this draw; do not claim that the E7 pin “replicated” from the primary alone.
- **Secondary (seed-2 n contrast; carries the D011-80 confounds):** E7_s2 − E6_s2 = +0.05181347150259067. 95% CI [+0.015544041450777202, +0.09326424870466321]. p=0.011129888701112988 (one-sided “greater”). Discordant: 13 / 3. This is not a pure one-factor n contrast: pool extension, slot re-derivation (70 of E6’s 16000 mix rows absent, including 15 synth evicted), and about 2× optimizer steps (928 vs 462) remain disclosed confounds.
- **Secondary (pooled n contrast; not independent of outcome-aware E7_s1):** case-level mean(E7_s1, E7_s2) − mean(E6_s1, E6_s2) = +0.06217616580310881. 95% CI [+0.025906735751295335, +0.09844559585492228]. p=0.0006699933000669994 (one-sided “greater”). Discordant: 26 / 9. The bootstrap resamples the 193 cases, not seed-case cells. Because E7_s2 − E6_s2 showed a gain in the same direction, this contrast is reported; it is descriptive of the two-seed mean and is upward-biased by selection of E7_s1. It is not a confirmation interval.
- **Descriptive only, two-sided:** E7_s2 − E7_s1 = +0.010362694300518135. 95% CI [−0.025906735751295335, +0.046632124352331605]. p=0.7904220957790422. Discordant: s2-only 8, s1-only 6. 90% CI [−0.02072538860103627, +0.04145077720207254] lies inside ±SESOI 0.05, so the seeds are practically equivalent at SESOI. Not a one-factor improvement claim. If draw 0 involves sampling, this gap also mixes training-seed variance with eval decoding variance.
- **D065 sensitivity** (27 excluded, n=166): E7_s2 − base +0.25903614457831325, 95% CI [+0.1927710843373494, +0.3253012048192771]. E7_s2 − E6_s2 +0.05421686746987952, 95% CI [+0.012048192771084338, +0.0963855421686747], p=0.017539824601753982. Pooled E7 − pooled E6 +0.060240963855421686, 95% CI [+0.02108433734939759, +0.09939759036144578]. E7_s2 − E7_s1 +0.012048192771084338, 95% CI [−0.024096385542168676, +0.04819277108433735], two-sided p=0.753, also equivalent at SESOI.

## Plain reading

On the registered primary contrast, E7 seed 2 is 22.8 percentage points above the base model on the same 193 DEV cases (168 vs 124 of 193). The 95% CI stays well positive (about +16.6 to +29.5 pp). That is a statistically clear gain vs base at 95%, but it was expected given E6 already beat base on this draw and does not, by itself, confirm a 32k effect.

The discriminating seed-2 n contrast, E7_s2 versus E6_s2, is +5.2 pp with a 95% CI that stays positive (about +1.6 to +9.3 pp, p≈0.011). That is in the same direction as E7_s1 − E6_s1 (+7.3 pp), so the registered reading rule allows the pooled n-contrast to be reported: +6.2 pp, 95% CI about +2.6 to +9.8 pp. Both of those contrasts still carry the D011-80 confounds (pool extension, slot re-derivation, ~2× steps) and the pooled contrast is not independent of the outcome-aware E7_s1, so neither is a clean 32k-only finding. The descriptive seed difference is +1.0 pp with a 95% CI that includes 0 and a 90% CI inside ±5 pp (equivalent at SESOI); s2 is consistent with s1.

This remains an **outcome-aware** replicate, with one training seed per arm, on the reused DEV 193 × draw 0 only, and with no multiplicity adjustment. CIs cover case sampling only. Two seeds do not estimate a full training-seed variance component. Nothing here authorizes TEST or informal R* selection. The next registered step under the 13:30 CET 10 Nov 2026 series is chosen separately, as a reviewed package, to address the still-open data-versus-steps confound.
