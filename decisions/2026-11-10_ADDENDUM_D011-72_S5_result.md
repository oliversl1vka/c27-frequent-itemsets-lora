# Addendum: D011-72 S5_s1 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-10 ~10:50 CET from Hub `~/c27_ops/d72/D72_SCORES.json` (sha256 `7da98d9d11a385bf606e9ac6b0bc8f0df47d2f19479e0dcf7e4ce5d5640af0b5`). Copied to `audit/d050/trace/D72_SCORES.json`. This does not rewrite the D011-72 launch decision.

## Run

- Run: `S5_s1_20261110_082507`. Train ended ok 09:56:51 CET, 104 steps, adapter present.
- Eval draw 0 finished 10:16:58 CET; `summary.json`: n_expected=193, n_missing=0, n_ok=193, wall 979.65 s.
- Orch `ALL done D011-72 S5 complete` at 10:17:22 CET. No d72/S5 process remained at the 10:48:51 CET check. GPU2 then 868 MiB, 0% util.
- Comparators: RT_s1 `RT_s1_20261108_190124`, R0_s1 `R0_s1_20261105_155551`, base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.

## Exact means (83, 75, 33, 124 exact of 193)

- S5_s1: 0.43005181347150256 (83/193)
- RT_s1: 0.38860103626943004 (75/193)
- R0_s1: 0.17098445595854922 (33/193)
- base: 0.6424870466321243 (124/193)

## Contrasts (SAP-A `contrast`, alternative “greater”, case-bootstrap CIs)

- **Primary, format held (lr only):** S5 − RT = +0.04145077720207254. 95% CI [−0.0051813471502590676, +0.09326424870466321]. p=0.07643923560764393. Discordant: S5-only 16, RT-only 8. n=193.
- **Secondary, format+lr:** S5 − R0 = +0.25906735751295334. 95% CI [+0.20207253886010362, +0.3160621761658031]. p=9.99990000099999e-06. Discordant: S5-only 52, R0-only 2.
- **Secondary vs base:** S5 − base = −0.21243523316062177. 95% CI [−0.2849740932642487, −0.13989637305699482]. p=0.999990000099999.
- **D065 sensitivity** (27 excluded, n=166): S5 − RT +0.05421686746987952, 95% CI [0.0, +0.10843373493975904], p=0.046259537404625954. S5 − R0 +0.3012 [0.241, 0.367]. S5 − base −0.1566 [−0.235, −0.078].
- **Plan §5 kill flag:** does not trip. S5 − mean(R0 s1–s3) = +0.2677 vs threshold −0.0743 (se=0.03713, sigma_train floor 0.02). R0 seed means: s1=0.1710, s2=0.1710, s3=0.1451 (draws 0/1/2 as a disclosed approximation). This flag is format+lr, not attributable to lr alone.

## Plain reading

On the registered format-held contrast, S5 (lr 2e-4) is 4.1 percentage points above RT (lr 1e-4) on the same 193 DEV cases and the same trace_v1 4k data. The 95% CI includes zero (and a small negative), so this is not a statistically clear gain at 95% on a one-sided “greater” test (p≈0.076). The 90% CI is [0.0, 0.083]. CIs cover case sampling only, not training-seed variance, and this is a single seed pair; it cannot by itself be called “the lr effect.”

S5 is far above original-format R0_s1, but that contrast mixes format and lr. S5 remains well below the base model (about 21 points). The D065 subset does not change that picture; its S5−RT 95% CI still touches 0.0. Nothing here authorizes TEST, a token-matched control, or a change to the S6 pin.

## S6 token-length disclosure (before any S6 causal reading; not a setting change)

Measured 2026-11-10 10:49 CET on Hub CPU with `train_real.example_seq_len` (same tokenizer as training). No DEV cases were used. Pins were not changed.

- RT 4k: n=4000, max=4729 (1 row exactly 4729), n>4729 = 0, n>24576 = 0. This matches the inferred RT `max_len=4729` with 0 drops.
- S6 mix: n=4000, max=6102, n>4729 = **8**, n>24576 = 0. All 8 rows above 4729 are c27gen; the 3200 kept real rows have max 4729 and 0 above that cap. Synthetic mean 1481 vs kept-real 1114 vs RT 1105.
- `max_len` is only a length filter; packing still uses actual token lengths at 64k batch tokens. Those 8 synthetic rows would have been dropped under RT’s inferred 4729 cap and are kept under S6’s explicit 24576 cap (0.2% of the mix). This is a small composition difference, disclosed so S6−RT is not over-read as a pure mix contrast. It is not a reason to drop rows, retune seeds, or change the reviewed pin.
