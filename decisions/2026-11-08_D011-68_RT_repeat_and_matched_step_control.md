# D011-68: repeated RT pilot and matched-step control (pre-registered BEFORE any D011-68 training or eval output)

Recorded 2026-11-08 ~21:35 CET.

## 1. Authority (verbatim, as relayed by the parent agent)
Owner widget answer **t148s1317, 2026-11-08 21:10 CET (Prague)**:
"Approve the repeated pilot and matched-step control; build and validate the comparison, then run it."
- Scope: the repeated RT pilot and a matched-step control, built, validated and run; then paired frozen-DEV eval at
  B*=32768 and pre-specified scoring.
- Not in scope: S3, further replicas or seeds, token-matched or other controls, TEST, changes to R0/RT1 results.

## 2. Facts that motivate the control (measured, d68_step_match.py with train_real's own functions)
| | per-step sup-token target | optimizer steps (2 ep) | supervised tokens / epoch |
|---|---|---|---|
| R0 (s1, s2) | 64,000 | 44 | 1,394,196 |
| RT (s1, s2) | 64,000 | 104 | 3,346,892 |
| **R0M** (control) | **26,700** | **104** | 1,394,196 |
- Target 26,700 lies in the exact-match ranges for both seeds: s1 [26,450, 26,900], s2 [26,450, 26,850].
- Optimizer steps, epochs, warm-up (3%), cosine/LR schedule length, example selection, epoch-1 order (seed 1) and the
  data are identical to R0-s1. Only the batch boundaries (smaller batches) differ.
- **Matching optimizer steps is NOT matching tokens or compute.** R0M sees the same 2.79M supervised tokens as R0 (RT sees
  6.69M, 2.4×). Its per-step batch is about 42% of R0's, so it has noisier gradients and a larger update per token at the
  same lr.
- A token- or compute-matched control would need about 4.8 epochs of R0 data, which adds a repetition confound. It is
  not run (not approved). Perfect isolation is therefore not claimed: R0M isolates step count / schedule length only.

## 3. Runs (all GPU2 L40S, one fine-tune at a time, same frozen TRAIN families/selection; no pick-best)
1. **R0M_s1**: arm R0M, seed 1, data = the R0 parent render (35117a0d…). Paired with RT_s1, R0_s1 and base on DEV draw 0.
2. **RT_s2**: arm RT, seed 2, data = the trace_v1 render (324b8d8e…, the same 4000 cases).
   - Paired with the existing R0_s2 and base on DEV draw 1 (adapter k ↔ draw k−1 convention).
   - Its eval also saves the reasoning text (`--save-think-dir`; opt-in, scoring unaffected).
- Order: R0M_s1 train → R0M_s1 eval → RT_s2 train → RT_s2 eval. One run each, last checkpoint only. Any failure stops
  the chain closed; no automatic retry; reruns need a new record.
- Disclosed confounds:
  - R0_s1 trained on GPU1 (now off-limits). R0_s2, RT_s1, R0M_s1 and RT_s2 are on GPU2.
  - RT vs R0 order differs per file sha.
  - RT_s2 vs R0_s2 also differ in steps (104 vs 44). The step effect is estimated only via R0M at seed 1.

## 4. Estimands (DEV, descriptive; D011-63 extract + primary_analysis.contrast, unchanged)
- **P1 (step confound):** RT_s1 − R0M_s1, draw 0. Secondary: R0M_s1 − R0_s1, the effect of 104 vs 44 steps alone.
- **P2 (replication):** RT_s2 − R0_s2, draw 1.
- Each reported with: mean exact-all, estimate, 95% cluster-bootstrap CI, one-sided sign-flip p, discordant counts.
- Sensitivity:
  - registered D011-65 exclusion (flagged DEV cases removed; the primary keeps all 193);
  - pooled RT(s1,s2) vs R0(s1,s2) as the mean of the two pairs.
- Pre-declared readings:
  - "Step count explains the RT gain": P1 95% CI includes 0, or P1 estimate ≤ 0.109 (half of RT1's +0.218).
  - "RT gain replicates": P2 95% CI lower bound > 0.
  - Neither reading licenses S3 or H1. RT is still compared against base (RT1: −0.254).
- Generation stats per run: median think tokens, reasoning-truncation rate, answer-cap rate, parse rate.
- **Trace compliance (RT_s2 only):** from the saved text, using trace_v1.adherence:
  - grammar_ok: header first, every line a trace_v1 line type, Total last;
  - total_consistent: Total N equals the number of itemsets in the parsed answer.
  - Reported as rates. RT_s1 text was not stored and is not replayed (no unapproved replay).

## 5. Preservation
- R0 negatives, RT1 results and all D011-67 confounds stand as recorded.
- New runs write new dirs only.

## 6. Revisions after Sonnet d068 review (REVISE), applied BEFORE launch; no D011-68 outputs existed
- P1 readings are now three-way plus a guard:
  - "uninterpretable as step-only" if the R0M_s1 − R0_s1 95% CI upper bound < 0 (R0M degraded);
  - otherwise "step count explains gain" if the estimate ≤ 0.109 AND the CI upper bound < 0.218;
  - "does not explain" if the CI lower bound > 0 AND the estimate ≥ 0.109;
  - otherwise "inconclusive" (expected to be likely at n=193 with one seed).
  - The thresholds 0.109 and 0.218 derive from the RT1 result, i.e. they were chosen AFTER seeing RT1 (disclosed).
- P2 uses the lower bound of the two-sided 95% CI (conservative relative to the one-sided p).
- Training-seed noise is not captured by the case bootstrap. The only reference is R0_s1 vs R0_s2 (different seed AND
  draw), reported next to P1. Each arm has one training seed: a stated limitation.
- Loss normalization was checked: per-batch actual supervised-token count (`l / ntok`). R0M's per-step update scale
  therefore equals R0's (noisier gradients); there is no silent lr change.
- Adherence: validated on all 4000 gold renders before launch. Denominator = all 193 cases; missing text = non-adherent,
  and the readout is flagged invalid if any text is missing (e.g. after an eval resume).
- Scorer: asserts 193 cases, zero missing raw records, exactly one run dir per arm/seed, and run dirs equal to the
  orchestrator pin (RUNS.json). Atomic output.
- Capture: write errors are caught and logged; the eval record is never affected.
- Orchestrator: refuses on uncommitted tracked changes in co2 and on more than one run dir per arm/seed.
- Eval failures are resumable (deterministic per-case seeds; completed cases skipped). Training failures are never
  retried. This is the precise meaning of "no automatic retry".
- Not changed (low, disclosed): the merge step trusts an existing merged config.json, the same D011-62 code path used for
  R0/RT1. GPU2-only is enforced by UUID pin plus a memory threshold.
