# Addendum: D011-78 E6_s1 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-11 ~03:29 CET from Hub `~/c27_ops/d78/D78_SCORES.json` (sha256 `b8cdea35e5244c47bbf1d3d335e957ceaaf77a6e8f9310c40c0cb4e4d7855d2e`), copied unchanged to `audit/d050/trace/D78_SCORES.json`. This does not rewrite the D011-78 launch package. Oliver was already told the watchdog read; this is the official file.

## Run

- Run: `E6_s1_20261110_202755`. Launch pin co2 `26d4be4`, orch pid 379550, trainer pid 379657, GPU2 only. E6 16k/20% mix sha `24db6264…`, `--max_len 24576`, lr 2e-4, 2 epochs, E2 baseline.
- Train ended ok 03:04:55 CET on 11 Nov 2026, 462/462 steps, final loss ≈0.00130, adapter present. Schedule 20:29:14 CET on 10 Nov; wall ≈6 h 36 min, ≈51.3 s/step.
- Eval draw 0: n_expected=193, n_missing=0, n_ok=193, n_errors=0, wall 421.5 s.
- Orch `ALL done D011-78 E6 complete` at 03:16:56 CET. At the 03:28:33 CET check, no d78/E6/d68 process remained. GPU2 was 868 MiB, 0% util. Foreign GPUs were not used.
- Comparator: E2_s1 `E2_s1_20261110_160811`, base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.

## Exact means (152, 131, 124 exact of 193)

- E6_s1: 0.7875647668393783 (152/193)
- E2_s1: 0.6787564766839378 (131/193)
- base: 0.6424870466321243 (124/193)

## Contrasts (SAP-A `contrast`, alternative “greater”, case-bootstrap CIs)

- **Primary, nominally one factor (n=16000 vs 8000, E2 baseline held):** E6 − E2 = +0.10880829015544041. 95% CI [+0.05699481865284974, +0.16580310880829016]. p=0.00027999720002799973. Discordant: E6-only 28, E2-only 7. n=193. This is not a pure n contrast: replacement slots were re-derived over 16000 indices so the 8k mix is not a position-wise prefix of the 16k mix (all 1600 E2 synth rows move index; as a set, 0 of E2's 6400 real rows are absent), packing at fixed epochs used 462 vs 233 optimizer steps, and the length tail was longer (32 vs 17 rows >4729: 29 c27gen, 3 kept real; 0 exceed 24576).
- **Secondary vs base:** E6 − base = +0.14507772020725387. 95% CI [+0.07253886010362694, +0.21761658031088082]. p=0.0003099969000309997. Discordant: E6-only 46, base-only 18.
- **D065 sensitivity** (27 excluded, n=166): E6 − E2 +0.10843373493975904, 95% CI [+0.05421686746987952, +0.16265060240963855], p=0.00047999520004799953. E6 − base +0.18072289156626506, 95% CI [+0.10240963855421686, +0.25903614457831325], p=1.999980000199998e-05.

## Plain reading

On the registered primary contrast, E6 (16k examples, otherwise the E2 config) is 10.9 percentage points above E2 (8k) on the same 193 DEV cases. The 95% CI stays well positive (about +5.7 to +16.6 pp), so this is a statistically clear gain at 95% on the one-sided “greater” test (p≈0.00028). It remains a single seed pair; CIs cover case sampling only, not training-seed variance. The baseline revision to E2, and the choice of this data-size arm, were outcome-aware (pplx-decider-v1.2 Q1 E6_16k p=0.979 was advisory). Read the contrast with the disclosed slot, step-count, and length-tail limitations; do not treat it as a pure n contrast.

The point estimate now sits 14.5 points *above* the base model (152 vs 124 of 193). The 95% CI is entirely positive (about +7.3 to +21.8 pp) and the one-sided p-value is ≈0.00031, so this is the first clear 95% gain versus base in this exploratory series. The D065 subset is in the same direction and larger (E6−base +18.1 pp, CI about +10.2 to +25.9 pp). This is still a single training seed on the reused DEV 193 × draw 0, with no multiplicity adjustment, and CIs do not cover seed variance. A “beats base” claim that is meant to be robust still needs a fresh seed confirmation; it is not authorized by further reads of this same DEV draw, and nothing here authorizes TEST or informal R* selection. The next registered step under the 13:30 10 Nov 2026 series is a seed-2 replicate of this same E6 pin (D011-79).

The 32-row length tail (29 c27gen, 3 kept real above RT’s inferred max_len 4729; 0 above 24576) is a disclosed limitation of the E6−E2 contrast and was not used to drop or retune rows.
