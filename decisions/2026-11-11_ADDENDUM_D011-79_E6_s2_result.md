# Addendum: D011-79 E6_s2 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-11 ~10:29 CET from Hub `~/c27_ops/d79/D79_SCORES.json` (sha256 `a9d67082b1b7e678a5dc9329954068757168794496588d145b57e0f79b33649d`), copied unchanged to `audit/d050/trace/D79_SCORES.json`. This does not rewrite the D011-79 launch package. Oliver was already told the live Hub read; this is the official file.

This is an **outcome-aware** seed-2 replicate of the E6 16k pin (chosen after E6_s1 scored above base). One training seed per arm (two E6 seeds in total). DEV 193 × draw 0 only. No TEST.

## Run

- Run: `E6_s2_20261111_033917`. Launch pin co2 `1253e22`, orch pid 399034, trainer pid 399148, GPU2 only. Identical E6 16k/20% mix sha `24db6264…`, `--max_len 24576`, lr 2e-4, 2 epochs; only the training seed is 2.
- Train ended ok 10:15:29 CET, 462/462 steps, final loss ≈0.00147, adapter present. Schedule 03:40:35 CET; wall ≈6 h 35 min, ≈51.3 s/step. Packing landed on the same 462 steps as E6_s1; this is observed, not an asserted pin.
- Eval draw 0: n_expected=193, n_missing=0, n_ok=193, n_errors=0, wall 418.19 s.
- Orch `ALL done D011-79 E6_s2 complete` at 10:26:20 CET. At the 10:29:27 CET check, no d79/E6/d68 process remained. GPU2 was 868 MiB, 0% util. Foreign GPUs were not used. The E6_s1 rundir was left untouched.
- Comparator: E6_s1 `E6_s1_20261110_202755`, base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.

## Exact means (158, 152, 124 exact of 193; pooled is the case-level mean of s1 and s2)

- E6_s2: 0.8186528497409327 (158/193)
- E6_s1: 0.7875647668393783 (152/193)
- base: 0.6424870466321243 (124/193)
- E6_pooled: 0.8031088082901554 (case-level mean; equal to 155/193)

## Contrasts (SAP-A `contrast`, case-bootstrap CIs)

- **Primary (training-seed robustness on this DEV draw):** E6_s2 − base = +0.17616580310880828. 95% CI [+0.10880829015544041, +0.24352331606217617]. p=1.999980000199998e-05 (one-sided “greater”). Discordant: E6_s2-only 47, base-only 13. n=193.
- **Also registered, pooled:** case-level mean(E6_s1, E6_s2) − base = +0.16062176165803108. 95% CI [+0.09326424870466321, +0.22797927461139897]. p=1.999980000199998e-05 (one-sided “greater”). Discordant: 49 / 23. The bootstrap resamples the 193 cases, not seed-case cells. This contrast is not independent of E6_s1, which was selected outcome-aware. The registered reading rule is that the pooled contrast is never headlined if E6_s2 − base fails to replicate; here the primary did replicate, so both are reported.
- **Descriptive only, two-sided:** E6_s2 − E6_s1 = +0.031088082901554404. 95% CI [−0.010362694300518135, +0.07253886010362694]. p=0.26366736332636675. Discordant: s2-only 13, s1-only 7. Not significant; not a one-factor improvement claim.
- **D065 sensitivity** (27 excluded, n=166): E6_s2 − base +0.20481927710843373, 95% CI [+0.13253012048192772, +0.27710843373493976], p=9.99990000099999e-06. Pooled − base +0.1927710843373494, 95% CI [+0.12349397590361445, +0.26506024096385544]. E6_s2 − E6_s1 +0.024096385542168676, 95% CI [−0.018072289156626505, +0.06626506024096386], p=0.453 (two-sided).

## Plain reading

On the registered primary contrast, E6 seed 2 is 17.6 percentage points above the base model on the same 193 DEV cases (158 vs 124 of 193). The 95% CI stays well positive (about +10.9 to +24.4 pp), so this is a statistically clear gain at 95% on the one-sided “greater” test (p≈0.00002). It replicates the E6_s1-vs-base result (that contrast was +14.5 pp, CI [+7.3, +21.8]) on a fresh training seed with the identical mix pin. The pooled case-level mean of the two seeds is 16.1 points above base (95% CI about +9.3 to +22.8 pp), in the same direction. The descriptive seed difference is +3.1 pp with a 95% CI that includes 0 (about −1.0 to +7.3 pp, two-sided p≈0.26), so s2 is consistent with s1; do not treat the point gap as a second finding.

This remains an **outcome-aware** replicate (the seed-2 run was chosen after E6_s1 scored above base), with one training seed per arm, on the reused DEV 193 × draw 0 only, and with no multiplicity adjustment. CIs cover case sampling only. Two seeds do not estimate a full training-seed variance component, and this check does not address DEV reuse or winner's-curse effects. Nothing here authorizes TEST or informal R* selection. Because the primary vs-base result replicated, the next registered step under the 13:30 CET 10 Nov 2026 series is E7 (32k examples on the E6 recipe), as a separate reviewed package.
