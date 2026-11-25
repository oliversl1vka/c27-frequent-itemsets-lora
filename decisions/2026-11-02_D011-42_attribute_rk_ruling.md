# D011-42 — Attribute-row keying ruling: option (a), strict ≥3-item rk filter (Oliver, 2026-11-02 09:17 CET)

**Decided by:** Oliver Slivka, via the D011-41 attribute-row options widget, 2026-11-02 09:17 CET (Europe/Prague):
"Go with (a), keep the strict filter." This is Oliver's own decision: under the plan the exemption for a > 5 % TRAIN
drop is his call, not Research's. Answers the options in
`decisions/2026-11-01_D011-41_options_note_attribute_rk.md` (D011-41 ruling 3).

## Ruling
1. **Option (a) is adopted.** The strict ≥3-item row-content key (rk) filter against HOLD stays on every TRAIN case
   surface, attribute rows included. No surface exemption, no common-row exemption list.
2. **Options (b)** (exempt attribute rows from rk, key on product identity) **and (c)** (common-row exemption list)
   **are not pursued.** No further dry run for them.
3. **The > 5 % drop is accepted by Oliver.** The plan's 5 % line is exceeded by every source and is accepted for the
   authoritative run with this ruling as the recorded exemption.

## Numbers (cited from existing artifacts only; nothing re-measured here)
Source: NON-AUTHORITATIVE D011-41 dry run (local HEAD 6c7fc27), `decisions/2026-11-01_D011-41_giant_brand_train_units.md`
§6 item 5, the options note, RUNLOG "2026-11-01 08:15 CET — D011-41", Hub `~/c27_ops/d41/4b_drop_an.out` and
`4a_producer.out`.

| | value |
|---|---|
| TRAIN candidate cases | 174,922 |
| distinct dropped | 94,122 |
| kept | **80,396** |
| drop share by source (case level) | DSLD 58.1 %, FDC 52.4 %, open 15.0 % — all > 5 % |
| attribute / transaction drop share | DSLD 97.6 % / 12.8 %; FDC 93.6 % / 4.0 % |
| kept by source | DSLD 20,860 (attribute 630 / transaction 20,230); FDC 59,468 (attribute 4,358 / transaction 55,110); open 68 |
| drop reasons (94,526 reasons) | rk 87,180, sh 7,135, ch 152, near_dup 59 |

The authoritative step 3b run will re-measure these on the pushed tree; its numbers, not these, go in the paper.

## Implementation
- Option (a) is already the producer's behaviour: `apply_hold_filter` in `src/g2/g2g3_train_hashes.py` drops on
  `set(rec["rk"]) & hold_rk` for every surface. There is no config flag; nothing in the producer changed.
- Pinned by `manifests/attribute_rk_policy_d011_42.json` (option "a", producer sha256 8de75116…6766078 = vault pin)
  and two tests in `tests/g2/test_g2g3_train_hashes.py` (an attribute case sharing only one rk with HOLD is dropped
  with reason rk; the manifest sha equals both the producer file and the vault pin).
- Found while staging 3b: `src/g2/g2g3_rehash.py` did not know about `units_train.jsonl`, so any 1 %-selected
  family key belonging to the giant (brand units carry the parent fk) would have shown up as mismatch_a and failed
  the rehash. Fixed: `--units-train/--units-train-check` (bound to the bundle header shas; refuses if the bundle
  has units_train and the rehash is not given it, or vice versa); 2 new tests. Vault pin for the rehash regenerated
  via `tools/make_vault_pins.py` (only that sha changed).

## Limitation
Reduced attribute-row coverage: TRAIN keeps ~5 % of attribute candidates (DSLD 630, FDC 4,358), so the attribute surface
is under-trained and biased toward rows with no generic col=value triple shared with HOLD. Recorded as L3 in
`docs/LIMITATIONS_DRAFT.md`.

## Unchanged
G2 stays PROVISIONAL (canary-verify outstanding). No marker written; G2_CONSENSUS_PASS stays human-written. No GPU, no
training. Step 3b is staged, not run: `audit/d042/README.md`.
