# D011-30 — P1 rebuild accepted for prescan coverage; units binding; base_eval sampling choice to consult

Logged by the executor at 2026-10-30 13:28 CET. Ruling by Research under Oliver's standing order (relay 13:27 CET).

## D011-30.1 Prescan coverage (ruling)
The executor's reading is accepted. The prescan tests whether the readers read the raw files, and readers and raw inputs did not change
(the old-prep repro differs from frozen only in 19 NaN-bearing binned columns of 4 units; tables, columns and row counts are identical;
evidence/p1/p1_rebuild_20261030_120959.json). The s27c coverage applies; no prescan extension. Conditions:
- (a) Before run 13, prove with aggregates only that the det-only columns (7 columns in 3 tables) come from the prep change
  (dropped by the old prep, not newly read). If not, extend the prescan for those tables.
- (b) Run 13 keys the rebuilt units exactly, and the G2 marker binds sha256
  bacc02673e54caff4d3ee2bd179ee29cc641d8c9973ed931cc5d250f0914a47b.

### Result of (a) — executor, ops/p1_addedcols_proof.py, Hub, 2026-10-30 13:28 CET
The script re-reads the 3 tables with build_bundle's own reader dispatch and runs old and det prep per column, each column isolated in a
harness table. Results:
- 7 of 7 added columns are in the reader header and contain NaN tokens.
- Old prep drops all 7 in 5 of 5 runs (reason col_constant after binning). Det prep keeps all 7.
- Sanity: the harness keep-set equals the det unit columns for 3 of 3 tables, and reader row counts are consistent with the units.

Condition (a) holds: the columns are prep-caused, and there is no prescan extension.
(The tab_lt3_cols count in the raw output is a harness artifact: dropping the tested column leaves only the 2 dummy columns.)

### (b) Binding
- The runners refuse unless C27_G2_UNITS is set and its sha256 equals C27_G2_UNITS_SHA256 (783c33a).
- Run 13, the seed-1 det5 rerun and the verify4 seed-repeat use C27_G2_UNITS=~/c27_data/p1/units_det_20261030_124847/units.jsonl
  and C27_G2_UNITS_SHA256=bacc0267....
- The marker records input_paths/input_sha256 for units.jsonl.
- C27_UNITS_REBUILT=~/c27_data/p1/units_det_20261030_124847/UNITS_REBUILT_DET.json, outside the frozen bundle, is approved.
  The marker is script-generated and is not copied into the frozen bundle.

## D011-30.2 base_eval sampling vs D003 "greedy" (executor choice, pending consult ruling)
- D003 R-2 makes every ladder rung an independent run from the prompt (vLLM 0.32.0 resubmission is not bit-exact). That part is implemented.
- D003 also says "greedy". The plan sampling profile is temperature 0.6, top-p 0.95, top-k 20, with 3 base draws.
- The executor kept the plan profile with 3 draws (seeded per case|draw|phase|rung) rather than greedy, because the plan specifies draws
  and greedy draws would be identical.
- This choice goes to BOTH the Sonnet re-review and the Opus final consult packages for a ruling
  (audit/consult/g2v5_final_round_items.md). Until it is ruled, base_eval stays as built. Nothing runs before the gates anyway.
