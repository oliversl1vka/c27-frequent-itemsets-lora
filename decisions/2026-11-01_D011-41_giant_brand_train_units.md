# D011-41 — Giant-family per-brand TRAIN units (plan §3.3, D007 BC-1, D008 S-5) — PRE-REGISTERED before any build or check
Research ruling under Oliver's standing order (parent brief 1 Nov 06:25 CET). Review: Sonnet 5.5 high, consult
g2v5_sonnet_d041_cc_20261101 (audit/consult/g2v5_sonnet_d041_cc_20261101_prompt.md/.json/.md): APPROVE_WITH_CHANGES; all 7
MUST-CHANGE items adopted below. Frozen split unchanged; units.jsonl, HOLD, run-13 marker/consensus/canary untouched. No GPU, no marker.

## 1. D011-29 item 1 amendment (Sonnet MUST 1)
D011-29 item 1 ("G2 keys exactly the units that are trained on (one G2 run, not two)") is amended for TRAIN-only units:
- G2 run 13 (~/c27_data/g2/run_20261031_100055) keyed every record of every trainside family from raw (11,503 families incl. the giant
  and all forced TRAIN): DSLD/FDC tx keys (capped+full) and GTIN keys vs HOLD; open raw reads + units.jsonl prepped tables.
  units_train.jsonl contains only records of those families minus exclusions → its DSLD/FDC records are a subset of the keyed set.
- A scoped check (G2_TRAIN_UNITS_CHECK.json) covers what run 13 did not: the prepped tables of forced open units, and a re-keying of
  the emitted unit content with the unchanged det5 key functions (union_txkeys/gtins/gkey/union_rowkeys/union_tablekeys imported from
  the run-13 g2_det5.py, whose sha256 is recorded), against run-13 hold_keys.bin / hold_tabs.bin.
- Artifact chain: UNITS_TRAIN_DET.json (binds units_train sha, builder/prep/brand-map code shas, split_families sha, run-13
  trainside_filter sha, brand-map sha; it does NOT bind the check) → G2_TRAIN_UNITS_CHECK.json (binds UNITS_TRAIN_DET sha,
  units_train sha, run-13 marker sha, hold_keys/hold_tabs shas, det5 code sha). Consumers require both.
- The check is PROVISIONAL until the vault canary-verify for run 13 returns PASS; a canary FAIL voids UNITS_TRAIN_DET and the check.
- The run-13 marker, consensus and canary artifacts are not modified.

## 2. Unit definition (frozen before the dry run; Sonnet MUST 6/7)
- Primary brand = brand[0] of the dsld_fdc_v raw_io record (sorted E_BRAND keys; the BC-1 definition). Brand map built by
  src/sampler/brand_map.py with raw_io.read_dsld/read_fdc; self-check: n_brands of the giant must equal the pre-registered 22,548.
- Giant record exclusions, in order: D-15 purged/touched DSLD ids (det3 c26_sets touched hashes); G2 run-13 drop_products;
  G2 exclusion config families. Records without a brand key (pre-registered: 19) → declared reason no_brand.
- Unit = (primary brand, source): family_id "<giant_id>#b<h16>#<source>", parent_family_id = giant id, cap_group "<giant_id>#b<h16>".
  Per-source units keep examples single-source, so per-source shares are defined.
- **≥5 records per unit: NEW CHOICE (D011-41), not in BC-1/S-5** — by analogy with the family ≥5 rule (a case needs 5–15 products of
  one source). Disclosed; brand/record counts before and after exclusion are reported. Then the same FE-1 feasible() as build_bundle;
  failing units → declared reason brand_fe1_infeasible.
- Product order inside a unit: HMAC-SHA256(key "c27-brand-unit-v1", unit_id \x1f record_id), ascending. Independent of HOLD content.
- Caps (BC-1): ≤12 TRAIN examples per cap_group (brand, across its source units); STOP if any cap_group > 1 % of final TRAIN
  examples (also reported pre-drop). No refill after producer drops. 5 / 12 / 1 % are frozen now and not changed after dry-run shares.
- Other forced-TRAIN families with no declared reason get a normal unit (D-15-touched DSLD family minus purged records → if <5 remain,
  declared reason touched_lt5_after_purge; the 2 wave-2 open giants with det prep and the 2,000-row cap).
- Declared no-unit reasons (recomputed by consumers from split_families/parquet, not trusted from the builder): lt5_records,
  fe1_infeasible (forced_reason), in_drop_open_families, giant_parent (covered by brand units), touched_lt5_after_purge. Any other
  TRAIN family without a unit → STOP train_family_undeclared_skip. Consumers also assert forced+assigned+PILOT = run-13 trainside.

## 3. Leakage rules (Sonnet MUST 3/4/5)
- Family key: producer/render case fk = family_key(parent_family_id) for units_train units (so the shared-fk STOP is not vacuous);
  caps, dedup and ordering use the unit id / cap_group.
- Brand chaining: brand_map reports (counts only) the number of giant unit primary brands equal to any brand/sub key of any HOLD record,
  and all-key overlap. Must be 0 → otherwise STOP and report (no silent remedy).
- Vault check g input = DSLD ids of records actually emitted in units/units_train after exclusion (producer train_ids d from the unit
  record_ids). Builder and check assert purged ∩ units_train records = 0. Check g's definition is not edited.
- Scoped-check remedies, pre-declared: an open forced unit whose prepped rows/tables hit hold_keys/hold_tabs is dropped
  deterministically (addendum drop list in the check file, same rule as run-13 drop_open_families). STOP (bug) for: a DSLD/FDC
  unit product with a tx/GTIN key in hold_keys, a record not on run-13 trainside or HOLD-side, a drop_products record, a purged
  record, a record in two units, a unit record not in its parent's parquet members.
- Positive control (counts only): in a scratch copy, plant (a) a HOLD product's tx list into a brand unit, (b) a duplicated record,
  (c) a purged id, (d) a HOLD units.jsonl table row into an open unit; each must fire. Planted copies are deleted after the count.
- C26 value-hash and the producer HOLD universe filters apply at case level as a second layer.

## 4. Open TRAIN and the surface mismatch (brief item 2)
The frozen split is not changed; no eligible open family moves to TRAIN. Open TRAIN = what forced/wave-2 families yield (≤2 units).
TEST is 300 DSLD / 300 FDC / 400 open; TRAIN will be DSLD/FDC-dominated (giant brands + assigned FDC) with ~0 open. This
train/test source-surface mismatch is a disclosed limitation (docs limitations draft) and H1 conclusions on open must carry it.

## 5. §3.6 drop share (brief item 3)
Option (a) (stricter rk on attribute rows) stays. Shares are recomputed after the brand units exist; any source >5 % → options
note to Oliver (a/b/c); no self-exemption.

## §6 Results (executor; counts only; Hub chain ~/c27_ops/d41, tree = local HEAD 6c7fc27, nice 19 / ionice idle, RAM ≥946 GiB free)
Build: Composer composer-2.5 + executor review fixes (brand_map record-id wrap; fail-closed missing products; giant counts before
any exclusion; partition identity; declared family h16 lists; check rewritten: reverse rid map, one det5.products pass,
prod_unkeyed STOP, det5 sha = marker code_sha256 check, marker required, real plant controls a–d; consumers: member counts over
all TRAIN families, units_train records feed the producer's raw TRAIN key sets (vault checks d–g), open units add no product
rids). Suite 640 passed / 1 skipped; vault unittest 27 OK; vault pins regenerated (g2g3_train_hashes, train_render).

Deviation (disclosed): the §2 self-check "n_brands = 22,548" — brand_dist.py (source of 22,548) counted the "<none>" bucket as a
brand. First chain try STOPped correctly at 22,547; self-check now = 22,547 brands + 1 none bucket (19 records). No other change.

1 brand_map (70 s): giant 616,904 records, 0 unresolved, 22,547 primary brands + 19 no-brand, h16 collisions 0,
   brand chaining (giant primary ∈ HOLD brand/sub keys) 0, any-key overlap 0.
2 build_train_units (138 s): giant records before exclusion DSLD 205,534 / FDC 411,370; excluded: purged 65, drop_products 1,920,
   no_brand 19 → 614,900 (DSLD 203,642 / FDC 411,258) in 22,809 (brand, source) groups; brand_lt5 13,009 groups / 23,617 records;
   brand FE-1 infeasible 779 / 5,117; emitted 9,021 brand units (DSLD 2,122 / FDC 6,899; records DSLD 200,301 / FDC 385,865).
   Partition identity holds; purged emitted 0; missing products 0. Forced: touched DSLD family 1 unit (24 records, 1 purged),
   wave-2 open giants 2 units (257 records); declared skips lt5_records 9,479, fe1_infeasible 581 (split-level).
   units_train.jsonl 9,024 units, 201 MB (~/c27_data/train_units/d41_20261101_d41a/units).
3 Scoped G2 check (consult-approved, PROVISIONAL pending run-13 canary-verify): plant controls a (HOLD product), b (duplicate
   record), c (purged id), d (HOLD open row) all fired (996 s); real check (591 s): 586,190 records keyed, all 13 must-zero
   counters 0, open addendum 0 → pass. Output G2_TRAIN_UNITS_CHECK.json beside units.
4 Producer dry run (NON-AUTHORITATIVE, 317 s): rc 0; families hashed 9,554; undeclared skips 0; raw_products_missing 0;
   canon A/B disagree 0; hold_check all 0; C26 value hits 0; n_case kept 80,396; TRAIN dropped vs HOLD rk 87,180 / sh 7,135 /
   ch 152 / near_dup 59.
5 Per-source × surface producer drop shares with brand units (NON-AUTHORITATIVE dry run, option (a) strict attribute rk kept;
   174,922 TRAIN candidate cases, 94,122 distinct dropped, 80,396 kept):
   | source | surface | candidates | dropped | case share | ≥3-item rows in HOLD |
   |---|---|---|---|---|---|
   | DSLD | attribute | 26,608 | 25,978 | 97.6 % | 877 / 4,427 = 19.8 % |
   | DSLD | transaction | 23,201 | 2,971 | 12.8 % | 0 / 18,007 |
   | FDC | attribute | 67,642 | 63,284 | 93.6 % | 1,280 / 16,666 = 7.7 % |
   | FDC | transaction | 57,391 | 2,281 | 4.0 % | 0 / 64,000 |
   | open | attribute | 80 | 12 | 15.0 % | 0 / 356 |
   By source: DSLD 58.1 %, FDC 52.4 %, open 15.0 % (case level) — all > 5 %. By kind: giant brand units 86,414 / 160,161;
   units.jsonl 8,083 / 14,641 (unchanged vs D011-40); forced 29 / 120. Kept by source: DSLD 20,860 (attr 630 / tx 20,230),
   FDC 59,468 (attr 4,358 / tx 55,110), open 68. Not exempted: options note for Oliver in
   decisions/2026-11-01_D011-41_options_note_attribute_rk.md. Open TRAIN = 68 kept cases (2 wave-2 units) vs 288 open TEST
   candidates — surface mismatch disclosed in docs/LIMITATIONS_DRAFT.md L1.
   Note: candidates are 40 draws/unit before train_render's ≤12-per-cap_group budget, so final TRAIN example counts are lower.
No GPU, no marker, no change to the frozen split, units.jsonl, HOLD or run-13 artifacts; pid 603016 and src/pcad untouched.
