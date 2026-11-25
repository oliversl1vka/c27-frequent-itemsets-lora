# Addendum (append-only), 2026-11-09 ~01:15 CET: D011-68 result (RT repeat + matched-step control; DEV, descriptive)

Authority: owner t148s1317 (2026-11-08 21:10 CET). Pre-registration: decisions/2026-11-08_D011-68_RT_repeat_and_matched_step_control.md
(incl. §6 revisions, applied before launch). Launch: decisions/2026-11-08_ADDENDUM_D011-68_launch.md. Nothing below changes the
pre-registration; readings are applied exactly in its §6 order.

## Evidence (copied byte-identical from Hub ~/c27_ops/d68/, sha256 verified on both sides)
Directory: audit/d050/trace/d68_evidence/ (SHA256SUMS alongside)
- D68_SCORES.json (kind C27_D068_SCORES, written by d68_score.py) 2c27dec66672b2b07a790001d466f088dd46625afe39e19b2aaee2da29636bef
- RUNS.json (orchestrator run-dir pin) bd17f7bb0ed014c4f62c8c4ea153f1a121edaacadac33fd7a427a16e05aba455
- STATE.json (ALL done 2026-11-09T00:28:06+01:00, pid 256160) 764f06d8215a0fa1cbc5c8be65adfcfeff699e243c0c161062d3730af0928207
- orchestrate.log 9faec58cf96d8f63e00e5bd469b8d8d888fe267b28dd74f2c04a211b25d40777
- FT_EVAL_D68.log 3840f084ea444860f4c0ab290632e0f37259d9a03cb46bdd88e8b3c4b7109e52
- Trace adherence: inside D68_SCORES.json generation_stats.RT_s2.trace_adherence (no separate file).
- Hub raw (not copied): ~/c27_runs/ft_eval/{R0M_s1_20261108_212419,RT_s2_20261108_224408}_B32768/raw; RT_s2 think text
  ~/c27_runs/ft_eval/think/RT_s2_20261108_224408/.

## Chain
- R0M_s1_20261108_212419: 104 steps, done 22:22:51; eval draw 0 done 22:44:02. RT_s2_20261108_224408: started 22:44:08,
  104 steps, done 00:16:41; eval draw 1 (think capture) done 00:27:15; scoring done 00:28:06 CET. No failures, no resume,
  no retry. Missing raw records: 0 for every arm and both base draws. One run per arm/seed; pins match RUNS.json.

## Results (exact-all mean at B*=32768, 193 frozen DEV cases)
| arm | draw | exact-all | median think tok | reasoning trunc | answer cap | parse ok |
|---|---|---|---|---|---|---|
| RT_s1 | 0 | 0.3886 | 472 | 0.0% | 0.5% | 0.990 |
| R0M_s1 | 0 | 0.2642 | 141 | 1.6% | 2.6% | 0.974 |
| R0_s1 | 0 | 0.1710 | 94 | 1.6% | 1.0% | 0.984 |
| RT_s2 | 1 | 0.4145 | 482 | 0.0% | 0.0% | 1.000 |
| R0_s2 | 1 | 0.1710 | 100 | 0.0% | 1.0% | 0.990 |
| base | 0 / 1 | 0.6425 / 0.6425 | | | | |

Contrasts (estimate, 95% cluster-bootstrap CI, one-sided sign-flip p, discordant a-only vs b-only):
- **P1 RT_s1 − R0M_s1: +0.124 [0.073, 0.181], p≈5e-5, 29 vs 5.**
- Secondary R0M_s1 − R0_s1 (104 vs 44 steps alone): +0.093 [0.057, 0.135], p≈1e-5, 19 vs 1.
- **P2 RT_s2 − R0_s2: +0.244 [0.187, 0.306], p≈1e-5, 48 vs 1.**
- RT_s1 − R0_s1 (reproduces D011-67): +0.218 [0.166, 0.275].
- RT_s2 − base(d1): −0.228 [−0.290, −0.166], 14 vs 58. R0M_s1 − base(d0): −0.378 [−0.440, −0.316].
- Pooled RT(s1,s2) vs R0(s1,s2), mean of pairs: 0.402 vs 0.171, +0.231 [0.184, 0.280].

## Pre-registered reading (§6 order, re-applied independently from the JSON; matches the scorer)
1. Guard "uninterpretable as step-only": R0M_s1 − R0_s1 CI upper 0.135 is not < 0 → R0M not degraded → guard not triggered.
2. "Step count explains gain": needs estimate ≤ 0.109 AND CI upper < 0.218 → estimate 0.124 > 0.109 → no.
3. "Does not explain": needs CI lower > 0 AND estimate ≥ 0.109 → 0.073 > 0 and 0.124 ≥ 0.109 → **YES**.
- **P1 reading: step_count_does_not_explain_gain.**
- **P2 reading: RT gain replicates** (two-sided 95% CI lower bound 0.187 > 0).

Plain reading and limits (disclosed, not re-readings):
- "Does not explain" means step count does not explain ALL of the gain. Steps alone are worth +0.093, i.e. about 43% of
  RT1's +0.218; the residual RT-specific part is +0.124. The P1 estimate is only 0.015 above the 0.109 threshold, and its
  CI lower bound (0.073) is below it.
- Thresholds 0.109 / 0.218 were set after seeing RT1 (disclosed in §6).
- Matched steps ≠ matched tokens/compute: R0M sees 2.79M supervised tokens (= R0), RT 6.69M (2.4×). Token/compute share
  of the residual is NOT isolated (no token-matched control was approved or run).
- Seed-noise reference R0_s1 vs R0_s2 (different seed AND draw): 0.1710 vs 0.1710, diff 0.000. It is the only run-to-run
  reference; case bootstrap does not capture training-seed noise. P1 and the step effect each rest on ONE seed (s1).
  RT_s2 vs R0_s2 also differ in steps (104 vs 44); the step effect is estimated only at s1.
- RT is still far below base (0.642): RT_s1 −0.254, RT_s2 −0.228. Neither reading licenses S3 or H1.
- R0 negative evidence (D011-63/64) and the D011-67 results are preserved unchanged; D011-65's 86 flags stay in the primary.

## Pre-specified sensitivity (CPU only, already computed by the scorer; nothing new run)
D011-65 exclusion (27 flagged DEV cases removed, n=166): P1 +0.139 [0.078, 0.199]; R0M−R0 +0.108 [0.066, 0.157];
P2 +0.265 [0.199, 0.331]; RT_s2 − base −0.193. Same direction and same readings as the primary.

## Trace compliance (RT_s2, trace_v1.adherence; denominator all 193)
Valid readout: text present 193/193, missing 0. grammar_ok 0.860 (166/193); total_consistent 0.891 (172/193).
RT_s1 text was not stored (not replayed), so compliance exists for one seed only.

## Review
The pre-registration requires no extra formal review of results: the scorer was reviewed CLEAR (d068-d on 42551c8)
before launch, and the reading is mechanical. No Sonnet call made.

## State after D011-68
Complete. GPUs: no C27 job (GPU2 idle at 868 MiB). No further training, S3, replicas, seeds, token-matched control or
TEST access without new owner approval.
