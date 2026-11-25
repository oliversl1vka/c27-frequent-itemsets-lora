# Addendum: D011-77 E2_s1 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-10 ~20:09 CET from Hub `~/c27_ops/d77/D77_SCORES.json` (sha256 `350d580fbf803a2522f378e4241d32fcd978378c71733166cdaa79ce23f77fc8`), copied unchanged to `audit/d050/trace/D77_SCORES.json`. This does not rewrite the D011-77 launch package. Oliver was already told the watchdog read; this is the official file.

## Run

- Run: `E2_s1_20261110_160811`. Launch pin co2 `bb0e40b`, orch pid 368125, trainer pid 368236, GPU2 only. E2 8k/20% mix sha `4a070e1b…`, `--max_len 24576`, lr 2e-4, 2 epochs, E1 baseline.
- Train ended ok 19:26:57 CET, 233/233 steps, final loss ≈0.00248, adapter present. Schedule 16:09:02 CET; wall ≈3 h 18 min, ≈51 s/step.
- Eval draw 0: n_expected=193, n_missing=0, n_ok=193, n_errors=0, wall 1076.53 s.
- Orch `ALL done D011-77 E2 complete` at 19:50:00 CET. At the 20:09:41 CET check, no d77/E2/d68 process remained. GPU2 was 868 MiB, 0% util. Foreign GPUs were not used.
- Comparator: E1_s1 `E1_s1_20261110_134315`, base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.

## Exact means (131, 109, 124 exact of 193)

- E2_s1: 0.6787564766839378 (131/193)
- E1_s1: 0.5647668393782384 (109/193)
- base: 0.6424870466321243 (124/193)

## Contrasts (SAP-A `contrast`, alternative “greater”, case-bootstrap CIs)

- **Primary, nominally one factor (n=8000 vs 4000, E1 baseline held):** E2 − E1 = +0.11398963730569948. 95% CI [+0.06217616580310881, +0.16580310880829016]. p=5.999940000599994e-05. Discordant: E2-only 26, E1-only 4. n=193. This is not a pure n contrast: replacement slots were re-derived over 8000 indices, packing at fixed epochs used 233 vs 115 optimizer steps, and the length tail was longer (17 vs 8 rows >4729, including 1 kept real).
- **Secondary vs base:** E2 − base = +0.03626943005181347. 95% CI [−0.03626943005181347, +0.10880829015544041]. p=0.23119768802311977. Discordant: E2-only 37, base-only 30.
- **D065 sensitivity** (27 excluded, n=166): E2 − E1 +0.1144578313253012, 95% CI [+0.060240963855421686, +0.1686746987951807], p=0.00010999890001099989. E2 − base +0.07228915662650602, 95% CI [−0.006024096385542169, +0.15060240963855423], p=0.07107928920710793.

## Plain reading

On the registered primary contrast, E2 (8k examples, otherwise the E1 config) is 11.4 percentage points above E1 (4k) on the same 193 DEV cases. The 95% CI stays well positive (about +6.2 to +16.6 pp), so this is a statistically clear gain at 95% on the one-sided “greater” test (p≈0.00006). It remains a single seed pair; CIs cover case sampling only, not training-seed variance. The baseline revision to E1, and the choice of this data-size arm, were outcome-aware.

The point estimate now sits 3.6 points *above* the base model (131 vs 124 of 193). The 95% CI runs from −3.6 pp to +10.9 pp and includes 0, and the one-sided p-value is 0.23, so this does **not** show that E2 beat base. It also does not show a clearly signed deficit. The D065 subset is more favorable (E2−base +7.2 pp) but its 95% CI still dips just below 0 (about −0.6 to +15.1 pp). A “beats base” claim would need fresh confirmation data, not further reads of this same DEV draw. Nothing here authorizes TEST or informal R* selection.

The 17-row length tail (16 c27gen, 1 kept real above RT’s inferred max_len 4729; 0 above 24576) is a disclosed limitation of the E2−E1 contrast and was not used to drop or retune rows.
