# Addendum: D011-76 E1_s1 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-10 ~15:54 CET from Hub `~/c27_ops/d76/D76_SCORES.json` (sha256 `7e6c69333100914a57f7197be9aaf0627182bf0ea181f72cfb8856ebba5403a2`), copied unchanged to `audit/d050/trace/D76_SCORES.json`. This does not rewrite the D011-76 launch package. Oliver was already told the watchdog read; this is the official file.

## Run

- Run: `E1_s1_20261110_134315`. Launch pin co2 `551e516`, orch pid 360675, trainer pid 360784, GPU2 only. S6 mix pins, `--max_len 24576`, lr 2e-4, 2 epochs.
- Train ended ok 15:21:23 CET, 115/115 steps, adapter present.
- Eval draw 0: n_expected=193, n_missing=0, n_ok=193, n_errors=0, wall 415.59 s, parse_ok_rate 0.9948.
- Orch `ALL done D011-76 E1 complete` at 15:31:56 CET. At the 15:53:22 CET check, no d76/E1/d68 process remained. GPU2 was 868 MiB, 0% util. Foreign GPUs were not used.
- Comparator: S6_s1 `S6_s1_20261110_105246`, base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.

## Exact means (109, 92, 124 exact of 193)

- E1_s1: 0.5647668393782384 (109/193)
- S6_s1: 0.47668393782383417 (92/193)
- base: 0.6424870466321243 (124/193)

## Contrasts (SAP-A `contrast`, alternative “greater”, case-bootstrap CIs)

- **Primary, one factor (lr 2e-4 vs 1e-4, S6 mix held):** E1 − S6 = +0.08808290155440414. 95% CI [+0.031088082901554404, +0.14507772020725387]. p=0.0033499665003349968. Discordant: E1-only 26, S6-only 9. n=193.
- **Secondary vs base:** E1 − base = −0.07772020725388601. 95% CI [−0.15544041450777202, 0.0]. p=0.968820311796882. Discordant: E1-only 30, base-only 45.
- **D065 sensitivity** (27 excluded, n=166): E1 − S6 +0.08433734939759036, 95% CI [+0.030120481927710843, +0.14457831325301204], p=0.004879951200487995. E1 − base −0.04216867469879518, 95% CI [−0.12650602409638553, +0.04216867469879518], p=0.8401.

## Plain reading

On the registered one-factor contrast, E1 (same S6 mix, lr 2e-4) is 8.8 percentage points above S6 (lr 1e-4) on the same 193 DEV cases. The 95% CI stays positive, so this is a statistically clear gain at 95% on the one-sided “greater” test (p≈0.0033). It remains a single seed pair; CIs cover case sampling only, not training-seed variance. The first-arm choice was outcome-aware.

E1 is still 7.8 points below the base model. The 95% CI runs from −15.5 pp up to exactly 0, so this does not show that E1 beat base, and it also does not show a clearly signed deficit once 0 sits on the interval edge. The D065 subset is similar (E1−S6 still clearly positive; E1−base CI includes both negative and positive values). Nothing here authorizes TEST, informal R* selection, or a token-matched reading.

The same eight synthetic mix rows exceed RT’s inferred max_len 4729 and were kept under 24576 (unchanged S6 disclosure). That limitation does not affect the E1−S6 contrast, which uses identical rows.
