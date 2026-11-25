# Addendum (append-only), 2026-11-09 ~11:46 CET: D011-69 R0M_s2 result

## Run
- Train: R0M_s2_20261109_102000 on GPU2; launched 10:20:00 CET; ended ok 11:16:36; **104 steps**, warm-up 4,
  effective_batch_tokens 26700. Orch pid 283760 / train pid 283871; co2 **74e769d**.
- Eval: draw-index 1, B*=32768; 193/193, 0 missing, 0 run errors. Summary + raw on Hub.
- Score: ~/c27_ops/d69/D69_SCORES.json (box copy audit/d050/trace/D69_SCORES.json). ALL done 11:43:32 CET.
- Case digest 0b321b3e… matches D011-63/67/68. First launch attempt (10:17) was N5 refuse before any run dir
  (documented in prior addendum); not a training retry.

## Exact-all (draw-paired)

| arm | exact-all |
|---|---|
| RT_s2 | 0.415 |
| R0M_s2 | 0.249 |
| R0_s2 | 0.171 |
| base (d1) | 0.642 |
| RT_s1 | 0.389 |
| R0M_s1 | 0.264 |
| R0_s1 | 0.171 |

## Primary (P1s2): RT_s2 − R0M_s2
- estimate **+0.166**, 95% CI **[0.109, 0.228]**, sign-flip p ≈ 1e-5.
- Discordant: 36 RT-only vs 4 R0M-only.
- **Pre-specified reading: `step_count_does_not_explain_gain`** (CI lower > 0 and estimate ≥ 0.109; R0M did not degrade
  vs R0 — secondary below is positive).

## Secondaries
- R0M_s2 − R0_s2: **+0.078**, 95% CI **[0.031, 0.124]** (104 vs 44 steps alone helps some, far less than RT).
- R0M_s2 − base: **−0.394**, 95% CI [−0.456, −0.326].
- RT_s2 − R0_s2: **+0.244**, 95% CI [0.187, 0.306] (replication of D011-68 P2, unchanged).
- **Pooled RT−R0M (secondary):** mean **+0.145**, 95% CI **[0.101, 0.194]** → reading
  `step_count_does_not_explain_gain`.
- **Pooled R0M−R0:** mean **+0.085**, 95% CI [0.052, 0.119].
- **D065 exclusion sensitivity** (27 DEV cases removed, n=166; primary keeps 193):
  - RT_s2 − R0M_s2: +0.175 [0.108, 0.241] (same direction);
  - R0M_s2 − R0_s2: +0.090 [0.036, 0.145] (same direction).

## Generation (descriptive)
- R0M_s2 median think 135 tok; reasoning trunc 3.6%; answer-cap 3.6%; parse 96.4%.
- RT_s2 median 482; trunc 0%; parse 100%. R0_s2 median 100; trunc 0%.

## Deviations
1. First launch attempt N5-refused on RUNLOG.md (fixed; no training run created) — see prior addendum.
2. Eval wall time ~25 min (long remaining cases at 32k); no failures.
3. No other deviations from the pre-registered design.

## Preservation
R0 negatives, RT1/RT2, D011-68 P1 stand. S3 and token-matched control remain unauthorized.
