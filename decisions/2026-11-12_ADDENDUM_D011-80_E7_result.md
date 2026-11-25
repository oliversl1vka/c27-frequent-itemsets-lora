# Addendum: D011-80 E7_s1 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-12 ~00:32 CET from Hub `~/c27_ops/d80/D80_SCORES.json` (sha256 `32fcf0dc06b5e96a16f0fa1faa0a3de88e39bd12d02b406cb59c239db47cf5f8`), copied unchanged to `audit/d050/trace/D80_SCORES.json`. This does not rewrite the D011-80 launch package. Oliver was already told the live Hub read; this is the official file.

This arm was **outcome-aware** (chosen after E6_s2 replicated the vs-base result). It is **not a pure one-factor n contrast**: packing at fixed epochs produced 928 optimizer steps versus E6's 462 (about 2×; a disclosed confound, not asserted), the synthetic pool was extended 4000→8000, and replacement slots were re-derived over 32000 indices, so the E6 mix is not a set subset of E7 (70 of E6's 16000 mix rows are absent: 55 kept real and 15 synth; 15 of E6's 3200 synth rows were evicted by new pool rows). One training seed only (seed 1). DEV 193 × draw 0 only. No TEST. CIs cover case sampling only, not training-seed variance.

## Run

- Run: `E7_s1_20261111_104432`. Launch pin co2 `a38c6c89e3ed88cda284a4b1a9595760aabd9985`, orch pid 416809, trainer pid 416934, GPU2 only. E7 32k/20% mix sha `37d6381c…`, pool sha `0a1628ea…`, `--max_len 24576`, lr 2e-4, 2 epochs, seed 1.
- Train ended ok 00:05:49 CET on 12 Nov 2026, 928/928 steps, final loss ≈0.00169, adapter present. Schedule 10:46:50 CET on 11 Nov; wall ≈13 h 19 min, ≈51.7 s/step. Observed step count is 928 (the pre-launch estimate was ~924); this is observed, not an asserted pin.
- Eval draw 0: n_expected=193, n_missing=0, n_ok=193, n_errors=0, wall 1080.2 s.
- Orch `ALL done D011-80 E7 complete` at 00:29:01 CET. At the 00:30:55 CET check, no d80/E7/d68 process remained. GPU2 was 868 MiB, 0% util. Foreign GPUs were not used. The E6_s1 and E6_s2 rundirs were left untouched.
- Comparators: E6_s1 `E6_s1_20261110_202755`, E6_s2 `E6_s2_20261111_033917`, base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.

## Exact means (166, 152, 158, 124 exact of 193; E6_pooled is the case-level mean of s1 and s2)

- E7_s1: 0.8601036269430051 (166/193)
- E6_s1: 0.7875647668393783 (152/193)
- E6_s2: 0.8186528497409327 (158/193)
- base: 0.6424870466321243 (124/193)
- E6_pooled: 0.8031088082901554 (case-level mean; equal to 155/193)

## Contrasts (SAP-A `contrast`, case-bootstrap CIs)

- **Primary (registered n=32000 vs 16000 on the E6 baseline, seed 1):** E7_s1 − E6_s1 = +0.07253886010362694. 95% CI [+0.02072538860103627, +0.12435233160621761]. p=0.007829921700782993 (one-sided “greater”). Discordant: E7-only 22, E6_s1-only 8. n=193.
- **Secondary (non-confirmatory):** E7_s1 − base = +0.21761658031088082. 95% CI [+0.15025906735751296, +0.2849740932642487]. p=9.99990000099999e-06 (one-sided “greater”). Discordant: E7-only 52, base-only 10.
- **Additional (non-confirmatory):** E7_s1 − E6_s2 = +0.04145077720207254. 95% CI [+0.0, +0.08290155440414508]. p=0.04732952670473295 (one-sided “greater”). Discordant: 13 / 5. The 95% CI includes 0.
- **Additional (non-confirmatory):** E7_s1 − E6_pooled = +0.05699481865284974. 95% CI [+0.012953367875647668, +0.10103626943005181]. p=0.007409925900740993 (one-sided “greater”). Discordant: 25 / 9.
- **D065 sensitivity** (27 excluded, n=166): E7_s1 − E6_s1 +0.06626506024096386, 95% CI [+0.012048192771084338, +0.12048192771084337], p=0.017949820501794982. E7_s1 − base +0.2469879518072289, 95% CI [+0.18072289156626506, +0.3192771084337349]. E7_s1 − E6_s2 +0.04216867469879518, 95% CI [+0.0, +0.08433734939759036], p=0.059389406105938944. E7_s1 − E6_pooled +0.05421686746987952, 95% CI [+0.012048192771084338, +0.0963855421686747].

## Plain reading

On the registered primary contrast, E7 seed 1 is 7.3 percentage points above E6 seed 1 on the same 193 DEV cases (166 vs 152 of 193). The 95% CI stays positive (about +2.1 to +12.4 pp), so this is a statistically clear gain at 95% on the one-sided “greater” test (p≈0.0078). That gap is larger than the observed E6 seed-to-seed spread (+3.1 pp, CI including 0), but this is still **not a pure one-factor n effect**: E7 ran 928 steps against E6's 462 (about 2× optimizer steps, a disclosed confound), the pool was extended, and 70 of E6's mix rows are absent from E7. Do not treat the point estimate as a clean 32k-only improvement.

The secondary vs-base contrast is +21.8 pp (95% CI about +15.0 to +28.5 pp). It is a large, clearly positive gap on this draw, but it is non-confirmatory, one training seed, and inherits the same disclosed confounds. The additional E7 vs E6_s2 contrast is +4.1 pp with a 95% CI that includes 0 (about +0.0 to +8.3 pp); do not call that a 32k effect. E7 vs the case-level E6 s1+s2 pool is +5.7 pp (95% CI about +1.3 to +10.1 pp), also non-confirmatory.

This remains an **outcome-aware** arm (32k was started after E6_s2 replicated vs base), with one training seed, on the reused DEV 193 × draw 0 only, and with no multiplicity adjustment. CIs cover case sampling only. A gain on this single seed supports 32k on seed 1 on this DEV draw, not a general 32k effect. Nothing here authorizes TEST or informal R* selection. The next registered step under the 13:30 CET 10 Nov 2026 series is an E7 seed-2 replicate of the identical 32k pin, as a separate reviewed package.
