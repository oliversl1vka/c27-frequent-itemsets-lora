# Addendum (append-only), 2026-11-08 ~20:55 CET: D011-67 RT pilot result (single pre-registered run; DEV, descriptive)

Evidence:
- audit/d050/trace/D67_RT_SCORES.json (produced by d67_rt_score.py, which uses the unchanged D011-63
  dev_dryrun.extract + primary_analysis.contrast);
- RT_s1_B32768_summary.json.
- Hub raw: ~/c27_runs/ft_eval/RT_s1_20261108_190124_B32768/raw (193 files, draw 0).

Training: ended ok at 20:34:05 CET; 104 steps, 2 epochs (R0-s1: 44 steps); final loss 0.0061; adapter saved.
Eval: 193/193, 0 missing, 0 run errors. Case digest 0b321b3e… is identical to D011-63.

| draw 0, B*=32768 | exact-all | median think tok | reasoning truncated | answer cap hit | parse ok |
|---|---|---|---|---|---|
| RT_s1 | 0.389 (75/193) | 472 | 0/193 | 1/193 (0.52%) | 0.990 |
| R0_s1 | 0.171 | 94 | 1.6% | 1.0% | 0.984 |
| base  | 0.642 | 11,226 | 8.8% | 3.6% | 0.948 |

- RT − R0_s1: +0.218, 95% CI [0.166, 0.275], sign-flip p ≈ 1e-5. Discordant pairs: 43 RT-only vs 1 R0-only.
- RT − base: −0.254, 95% CI [−0.326, −0.181]. Discordant pairs: 21 RT-only vs 70 base-only. RT remains well below base.
- R0_s1 means reproduce D011-63 exactly. The R0 negative result stands, unrelabelled.
- Registered D011-65 exclusion sensitivity (52 flagged DEV groups → 27 cases removed, n=166; the primary analysis keeps
  all 193):
  - RT − R0_s1 +0.247 [0.187, 0.307];
  - RT − base −0.211 [−0.289, −0.133].
  - Same direction as the primary.

Pre-registered criterion (§4: RT exact-all > R0_s1 AND truncation ≤ 5%): **MET** (0.389 > 0.171; reasoning truncation 0%,
answer-cap 0.52%).
- Meaning (as registered): this only licenses a PROPOSAL to the owner for a replicated RT arm. It does not change S3,
  claim H1, or show that steps cause reasoning.
- The RT gain is relative to a fine-tune that itself degraded the base model by about 47 points.

Reconciliation: summary `natural_finish_rate` 1.0 = the reasoning phase ended on a stop token in every case (no reasoning
truncation). `cap_hit_rate` 0.0052 = the separate answer phase hit its 4096-token cap in 1 case. Both are true; they
measure different phases.

Trace-format compliance (pre-declared readout 2): **NOT MEASURABLE** from stored evidence. base_eval persists token
counts and the answer, not the reasoning text (by design). This is reported as a gap. Measuring it would need a code
change and a new GPU generation run, which is outside the approved pilot.

Limitations:
- single seed, single draw, DEV only;
- confounds: GPU1→GPU2, example order, 104 vs 44 steps (more optimizer steps, a different LR-schedule length);
- trace text is gold-derived;
- bootstrap CIs use extract's cells and differ slightly from the stored D011-63 CIs (point estimates identical);
- the contamination flags over-flag by design.
