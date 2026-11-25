# C27 held-out TEST result — 23 November 2026 (Europe/Prague)

**Addendum to** `docs/C27_final_results_2026-11-22.md` (§8 there summarises this file). **Decision id:** D011-90.
**Pre-registration:** `decisions/2026-11-22_D011-90_TEST_preregistration.md`, committed before any TEST output existed (8e2187e; Deviation 1 at 77ab871).
**Source of every number below:** `audit/d090/test_scores/TEST_SCORES.json` (sha256 `42a7e54a…05d3`), the aggregate file released by the vault `score-test` run **45133351033** (dispatched by Oliver 08:44:55 CET, success 08:46:25 CET; https://github.com/c27-ctl-oliver/c27-vault/actions/runs/45133351033), inputs c27 commit `e391dab` and sealed-outputs cipher sha256 `adc2c180…04d0`. Run metadata: `audit/d090/test_scores/SCORE_RUN.json`. Nothing was recomputed outside that job; gold labels never left vault CI. **One look:** this is the first and only TEST scoring; no setting, arm, threshold or analysis was changed after any TEST output existed.

## Headline (plain language)

**Yes. On the 735 held-out TEST cases, the fine-tuned E4 recipe clearly beats the untuned base model.** Base solves **64.8%** of cases exactly (476/735). E4 solves **82.7%** (seed 1, 608/735) and **84.2%** (seed 2, 619/735), **83.5%** pooled. The pooled gain is **+18.7 percentage points** (95% CI **+15.6 to +22.0** pp; one-sided paired sign-flip p ≤ 1.0×10⁻⁵ (floor of 100,000 sign-flips, 1/(B+1); the true p is smaller): the resampling floor; no sign-flip draw matched the observed difference. The p-value is case-level paired; the CI is clustered). The pre-registered rule (p < 0.05 **and** 95% CI lower bound > 0) **rejects H0: E4 pooled beats base on TEST.**

## Primary contrast (confirmatory, pre-registered)

| Contrast | n | Mean A | Mean B | Estimate | 95% CI (cluster bootstrap, 10,000) | 90% CI | p (one-sided, case-level paired sign-flip, B=100,000) | Cases A>B / B>A | Decision |
|---|---|---|---|---|---|---|---|---|---|
| E4 pooled − base | 735 | 0.835 | 0.648 | **+0.187** | [+0.156, +0.220] | [+0.161, +0.214] | ≤1.0×10⁻⁵ (floor) | 191 / 50 | **Reject H0 (E4 beats base)** |

E4 pooled is the per-case mean of the two seeds (0, 0.5 or 1). "Cases A>B / B>A" counts cases where the pooled score is above / below base; the other 494 cases are tied. p ≤ 1.0×10⁻⁵ is the floor 1/(B+1) of 100,000 sign-flips; the true p is smaller.

## Per-arm exact-all on TEST (B\*=32768, draw 0 per pre-registration §3, n=735 each)

| Arm | Exact-all | Correct | Missing raw | DEV (n=193; from `docs/C27_final_results_2026-11-22.md` §2) |
|---|---|---|---|---|
| base (fresh TEST inference) | **0.648** | 476 | 0 | 0.642 |
| E4_s1 (E4_s1_20261112_143748) | **0.827** | 608 | 0 | 0.870 |
| E4_s2 (E4_s2_20261116_060321) | **0.842** | 619 | 0 | 0.865 |
| E4 pooled | **0.835** | 613.5 equivalent | — | 0.868 |

E4 scores about 3 pp lower on TEST than on DEV. That is consistent with, but not demonstrated to be, winner's-curse optimism from picking E4 on DEV (DEV n=193; the gap is within its sampling error, and DEV and TEST are different case sets). Base is essentially unchanged.

## Secondary results (descriptive only; not multiplicity-adjusted)

| Contrast | Estimate | 95% CI | p | Cases A>B / B>A |
|---|---|---|---|---|
| E4_s1 − base (one-sided) | +0.180 | [+0.146, +0.215] | ≤1.0×10⁻⁵ (floor) | 174 / 42 |
| E4_s2 − base (one-sided) | +0.195 | [+0.162, +0.229] | ≤1.0×10⁻⁵ (floor) | 171 / 28 |
| E4_s2 − E4_s1 (two-sided) | +0.015 | [−0.007, +0.037] | 0.22 | 39 / 28 |

Both seeds beat base on their own (descriptive). The two seeds do not differ significantly; their 90% CI [−0.003, +0.034] lies descriptively within ±5 pp (the SESOI fixed in PLAN_FINAL, 13 Oct, `src/sapa/primary_analysis.py`). This comparison was not pre-registered as an equivalence test.

**Breakdowns (exact-all means; descriptive):**

| Group | n | base | E4_s1 | E4_s2 | E4 pooled |
|---|---|---|---|---|---|
| Source: dsld | 185 | 0.784 | 0.973 | 0.984 | 0.978 |
| Source: fdc | 294 | 0.643 | 0.949 | 0.956 | 0.952 |
| Source: open | 256 | 0.555 | 0.582 | 0.609 | 0.596 |
| Surface: attribute | 451 | 0.643 | 0.736 | 0.761 | 0.748 |
| Surface: transaction | 284 | 0.655 | 0.972 | 0.972 | 0.972 |
| Gold bin: zero | 30 | 0.833 | 1.000 | 1.000 | 1.000 |
| Gold bin: 1–10 | 315 | 0.832 | 0.933 | 0.956 | 0.944 |
| Gold bin: 11–30 | 262 | 0.603 | 0.798 | 0.847 | 0.823 |
| Gold bin: 31–60 | 128 | 0.242 | 0.586 | 0.516 | 0.551 |

These patterns are descriptive, have no CIs and are confounded with each other (source and surface are correlated), so they can't be separated. The largest gains appear in the dsld and fdc sources, the transaction surface and the larger gold bins. On the open-source tables, E4 is only about 4 pp above base (0.596 vs 0.555; no test was pre-registered for this cell). In the 31–60 gold bin (n=128) the seeds differ by 7 pp (0.586 vs 0.516), so the seeds agree overall but not in every cell.

## Confounds and deviations (disclosed)

1. **E4 was selected on DEV** (outcome-aware). DEV E4 pooled 0.868 was winner's-curse biased. The TEST value (0.835) is free of DEV-selection bias; it may still be inflated by residual leakage (item 6).
2. **E9 not evaluated on TEST.** E9 had the higher DEV point estimate (0.889) and was deliberately left out of TEST by the pre-registration. Whether E9 would also hold up on TEST is unknown.
3. **The base TEST inference is a new run** (vLLM batching non-determinism versus earlier DEV runs). No DEV base output was reused.
4. **Two seeds** do not estimate full seed variance. CIs cover case sampling only (cluster bootstrap over source × surface × gold bin, with at most 20 cells in practice). With so few clusters the CI could be anti-conservative or unstable. *Correction (23 Nov 2026):* the interval is a stratified case bootstrap (cases resampled within those cells, cell sizes kept), not a cluster bootstrap, and the 735 TEST cases come from 735 different families; the few-clusters caveat does not apply. Numbers unchanged.
5. **E4_s2's trainer** differs from E4_s1's by later hooks (D011-85).
6. **Leakage check scope:** TRAIN and TEST are family-disjoint by the salted split, and the vault g2g3-test check compared TEST against the train-hash bundle of that time. The later E-series mixes were drawn from the same TRAIN split but were not re-checked against TEST in this package. Any residual overlap would favour E4 over base.
7. **Deviation 1 (vault provenance):** the run record that produced the `test-sample` release (41765002631) was gone from GitHub's Actions history, so the first materialise-test run (45075285003) failed before decrypting anything. Vault PR #2 (merged by Oliver) checks those release assets by Oliver-merged pinned hashes (ciphertext, summary, plaintext, case-list hash, n=735) instead of by run id.
8. **gh colour fix:** the first Hub fetch failed before downloading anything (`HANDOFF_FAIL internal`), because the Hub shell forces coloured `gh` output and that broke JSON parsing. It was re-run with `NO_COLOR=1`, with the scripts unchanged.
9. **GPU wait (times CET, 23 Nov):** GPU2 was held by another user's job ([other user]). It was never touched; inference started automatically at 00:37:36 when GPU2 freed. Runs: base 00:38:10–05:04:59, E4_s1 to 05:29:01, E4_s2 to 05:51:23, ALL_ARMS_DONE 05:51:56. Every arm had 735/735 outputs, 0 errors, no resume and no rerun; weights and configs were hash-verified at start and end. A 02:03 watch alarm was false: a process filter hid paths containing the username. Nothing was restarted.
10. **Seal exit 9:** the seal completed encryption and every deletion, then flagged two checks:
    - `left=5`: a filter false positive (Python bytecode and git bundles).
    - The leak scan reported 87 files containing prompt fragments. A content-free diagnosis showed all 87 are DEV-era files (10–12 Nov) that predate any TEST text on the Hub; the shared text comes from the common source tables. No TEST-window log contained request text.
    - As a precaution, the three TEST-run vLLM serve logs were shredded (0 request-log markers). Details are in the RUNLOG (commit e391dab).
11. **Pre-registration departures from PLAN_FINAL_v4 §7.4,** listed in the pre-registration: the outputs ciphertext is committed to c27, raw outputs sat on Hub disk (mode 700) during the run, and "agents see no text" was enforced by policy, not technically. No RFC-3161 timestamp was made, and no G7 sample check was run.

## What this settles, and what it does not

- **Settles:** a LoRA fine-tune of Qwen3.5-9B with the E4 recipe (16k examples, 4 epochs) beats the untuned base on held-out TEST exact-all at B\*=32768, by about 19 pp, and both seeds agree. This holds subject to the unchecked-leakage caveat (confound 6).
- **Does not settle:**
  - whether E9 (32k) or any other arm would do better on TEST;
  - performance at other thinking budgets;
  - generalisation beyond these source families;
  - seed variance beyond two seeds.
- **Weak spot:** on open-source tables the gain is small.
- **Owner items still open:** H1-solve. Day-22 and the 249 items remain held.

**Fact-check:** Sonnet 5.5, one call, id `d090_test_addendum_sonnet_20261123` (`audit/consult/`), verdict **APPROVE_WITH_CHANGES**. All six required fixes were applied, plus these optional ones: banner wording, equivalence wording, breakdown caveat, 31–60 seed gap, ties, cluster caveat, time zone, and dropping the planning-sensitivity sentence.
