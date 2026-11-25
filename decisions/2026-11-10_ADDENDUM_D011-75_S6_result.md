# Addendum: D011-75 S6_s1 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-10 ~13:27 CET from Hub `~/c27_ops/d75/D75_SCORES.json` (sha256 `6bc0d4f3b45d7f111006ad1cb7b2b3b1e38d7888aabd3f9c6639d1c3c1fda47e`), copied unchanged to `audit/d050/trace/D75_SCORES.json`. This does not rewrite the D011-75 launch package. An additional paired S6−S5 read of already-collected evals is in `audit/d050/trace/d76_s6_vs_s5.json`; it is not part of the official d75_score.py output and was not used to choose settings or select an arm.

## Run

- Run: `S6_s1_20261110_105246`. Launch pin co2 `66b9df1`, orch pid 348808, trainer pid 348914, GPU2 only. Parent `--data` + D074 pins, `--max_len 24576`, lr 1e-4, 2 epochs.
- Train ended ok 12:30:48 CET, 115/115 steps, adapter present. (115 vs RT/S5’s 104 is packing from slightly longer S6 sequences, not a setting change.)
- Eval draw 0 finished 12:50:41 CET; `summary.json`: n_expected=193, n_missing=0, n_ok=193, n_errors=0, wall 983.72 s, parse_ok_rate 0.9948.
- Orch `ALL done D011-75 S6 complete` at 12:51:04 CET. At the 13:25:38 CET check, no d75/S6/d68 process remained. GPU2 was 868 MiB, 0% util.
- Comparators: RT_s1 `RT_s1_20261108_190124`, R0_s1 `R0_s1_20261105_155551`, S5_s1 `S5_s1_20261110_082507` (additional read only), base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.
- Pins copied into the official scores file: parent `35117a0d…`, pool `f9b130b4…`, mix `516aea3d…`, train_real `f0dabf97…`, max_len 24576.

## Exact means (92, 75, 83, 33, 124 exact of 193)

- S6_s1: 0.47668393782383417 (92/193)
- RT_s1: 0.38860103626943004 (75/193)
- S5_s1: 0.43005181347150256 (83/193)
- R0_s1: 0.17098445595854922 (33/193)
- base: 0.6424870466321243 (124/193)

## Contrasts (SAP-A `contrast`, alternative “greater”, case-bootstrap CIs)

- **Primary, format held (20% c27gen replacement):** S6 − RT = +0.08808290155440414. 95% CI [+0.031088082901554404, +0.15025906735751296]. p=0.004689953100468995. Discordant: S6-only 28, RT-only 11. n=193.
- **Secondary, mix+lr (not one factor):** S6 − S5 = +0.046632124352331605. 95% CI [−0.0051813471502590676, +0.09844559585492228]. p=0.08025919740802592. Discordant: S6-only 21, S5-only 12. Computed from existing evals with the same contrast function; not in official D75_SCORES.
- **Secondary, mix+format:** S6 − R0 = +0.30569948186528495. 95% CI [+0.23834196891191708, +0.37305699481865284]. p=9.99990000099999e-06. Discordant: S6-only 61, R0-only 2.
- **Secondary vs base:** S6 − base = −0.16580310880829016. 95% CI [−0.24870466321243523, −0.08290155440414508]. p=0.99990000099999. Discordant: S6-only 26, base-only 58.
- **D065 sensitivity** (27 excluded, n=166): S6 − RT +0.08433734939759036, 95% CI [+0.024096385542168676, +0.14457831325301204], p=0.012869871301286986. S6 − S5 +0.030120481927710843, 95% CI [−0.024096385542168676, +0.08433734939759036], p=0.2295. S6 − R0 +0.3313 [0.265, 0.404]. S6 − base −0.1265 [−0.211, −0.036].
- **Plan §5 kill flag:** does not trip. S6 − mean(R0 s1–s3) = +0.3143 vs threshold −0.0828 (se=0.04140, sigma_train floor 0.02). R0 seed means: s1=0.1710, s2=0.1710, s3=0.1451 (draws 0/1/2 as a disclosed approximation). This flag is mix+format, not attributable to the mix alone.

## Token-length composition (disclosed before causal reading; pins unchanged)

Measured 2026-11-10 10:49 CET on Hub CPU with `train_real.example_seq_len`. No DEV cases were used to choose samples or settings.

- RT 4k: n=4000, max=4729, n>4729 = 0, n>24576 = 0.
- S6 mix: n=4000, max=6102, n>4729 = **8**, n>24576 = 0. All 8 rows above 4729 are c27gen; the 3200 kept real rows have max 4729. Synthetic mean 1481 vs kept-real 1114 vs RT 1105.
- Those 8 rows (0.2% of the mix) would have been dropped under RT’s inferred 4729 cap and were kept under S6’s explicit 24576 cap. S6−RT is therefore not a pure mix contrast: it also differs in content source and in a small token-length tail. This is a disclosed limitation, not a reason to drop rows or change the pin.

## Plain reading

On the registered format-held contrast, S6 (20% c27gen replacement, same lr 1e-4 and trace_v1 4k) is 8.8 percentage points above RT on the same 193 DEV cases. The 95% CI stays positive, so this is a statistically clear gain at 95% on the one-sided “greater” test (p≈0.0047). It remains a single seed pair; CIs cover case sampling only, not training-seed variance; and the eight longer synthetic rows plus the source change mean this should not be read as “the mix effect alone, token-matched.”

S6 is about 4.7 points above S5, but that contrast mixes mix and learning rate, and its 95% CI includes 0. S6 is far above original-format R0_s1, but that contrast mixes mix and format. S6 remains well below the base model (about 16.6 points; the 95% CI is entirely negative). The D065 subset does not change that picture. The kill flag does not trip. Nothing here authorizes TEST, a token-matched control, informal R* selection, or a new training job.
