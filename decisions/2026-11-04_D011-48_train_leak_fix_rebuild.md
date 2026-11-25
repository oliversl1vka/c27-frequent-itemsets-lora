# D011-48: g2g3-test 41767345607 G2 FAIL -> named causes RC-A/RC-B, TRAIN filter fix, authoritative rebuild, train-hashes-d48
Ruling by Research under Oliver's standing order and countersign [pt114u]. Follows D011-47 §6 (G2 FAIL, STOP, no marker, no retry).
Counts and hashes only. No vault-reported id was used to select, drop or tune anything; the fix is rule-level and key-independent.

## 1. Trigger
g2g3-test 41767345607 (vault main a1349c8, c27 e2603f5, train-hashes-d46, pretrain): pass=false on two required must-be-zero checks,
shared_row_keys 1 and purged_dsld_labels_train 78; the other 14 required checks 0; self_canary 7/7. Report sha f5258896.

## 2. Named causes (diag audit/d048/diag_rc.py, log audit/d046/real_logs/48_diag_rc.out)
- **RC-A "escrow purge written, never applied to TRAIN".** The DSLD purge list (155 labels, escrow dsld_purge_h16) was escrowed but
  the producer never filtered the units_train formula-clause records against it: 78 = units_train formula-clause DSLD labels
  (touched 73 of the 155; 82 never touched). Regular TRAIN 0, HOLD 0.
- **RC-B "keyed-sample HOLD filter".** apply_hold_filter compared TRAIN only with ONE HOLD draw under the public key, not with
  everything the vault's secret-key draw could produce. An alternate-key redraw gives 80,749 new row keys, 53 shared with TRAIN
  (attribute surface only); the vault's draw hit 1.

## 3. Fix (code at c27 6b52d6c, Composer composer-2.5 runs 1-3, reviewed)
- RC-A: producer applies the escrowed purge list to every TRAIN path, incl. units_train formula clauses; new hard checks
  purge_train_d = 0 and purge_hold_d = 0 in hold_check (fail-closed).
- RC-B: key-independent HOLD universe filter: a TRAIN case is dropped if any of its rows (>= 3 items) is contained in some HOLD row
  item set I(H) (rk_universe), if its token set is >= 80 % inside one HOLD family's Tok_F (tok_universe, integer 5c >= 4n), or if a
  value token is drawable from V(H) (vtok; M1 exact per-raw-name-group multiset rule incl. duplicate and norm-colliding names).
  Existing keyed drops (rk, sh, ch, near_dup) kept.
- Pins: mechanical re-pin of code_sha256 only for src/g2/g2g3_rehash.py (3b1b0fa9 -> f269c5c1), src/g2/g2g3_train_hashes.py
  (8de75116 -> f90016f4), src/h1render/train_render.py (b5335d22 -> ce01dcf0) + policy manifest producer_sha256; policy text,
  required_zero_checks (16), bundle_format, canon_version, canary, plan_pins_sha256 unchanged (D011-39/41/42/43 precedent).
  Vault main a1349c8 -> **f403ec1e** (pins/g2g3_pins.json 6807dba8 -> f2ae3601).

## 4. Preventive checks (new, permanent)
- PC-1 (RC-A): producer hold_check purge_train_d / purge_hold_d must be 0; rehash takes --dsld-purge and re-derives it.
- PC-2 (RC-B): key-independent universe filter in the producer; parity tests tests/g2/test_d048_parity.py (filter == vault rules).
- PC-3: Hub pre-flight audit/d048/d48_preflight.py runs the vault's own loaders and run_checks on the bundle against 8 alternate
  secret keys over every HOLD family before any release.
- PC-4: real-data containment sweep audit/d048/d48_sweep.py (consult M2).
- PC-5: real-data negative control: the same pre-flight on the failed d46 bundle must fail (consult S3).
- PC-6: tamper negctls on the real bundle (flip / delete one giant case): rehash must fail.
- Runbook: any train-hash cipher is encrypted to BOTH escrow recipients (D011-47) and verified by download.

## 5. Consult g2v5_sonnet_d048_cc_20261104 (claude-sonnet-5-5, effort high, ONE real call 06:18-06:21 CET)
Verdict **YES_WITH_MUST_FIX**. M1 V(H)/I(H)/Tok_F through the sampler's own row-dict path incl. duplicate names: applied (stricter
exact dup-name multiset rule). M2 real-data sweep, 0 violations: applied (see §7, incl. the RC-S sweep defect). M3 release only from
the final pinned tree, producer/rehash/preflight rerun on it: applied (authoritative chain on pushed 6b52d6c). SHOULD: S1 integer
thresholds applied; S2 rs->tk/tv consistency 0/0 on real data; S3 d46 negative control (§7); S4 per-surface surrogate counts (§7);
S5-S9 recorded in the consult .md and here (shared_value_row_keys 5 is info-only, not in required_zero_checks, same 5 the vault
reported; pins diff limited as in §3; the dsld_purge_sha256 header key is accepted by vault stream_train_bundle). S6: the vault
report gives no row hash, so the single rk hit cannot be traced (not selected on).

## 6. Counts (authoritative, bundle plain a020b304)
| source | d46 kept | d48 kept |
|---|---|---|
| DSLD | 20,860 | 17,289 |
| FDC | 59,468 | 55,533 |
| open | 68 | 68 |
| total | 80,396 | **72,890** |
Producer drops vs HOLD: rk 87,183, rk_universe 3,807, tok_universe 3,682, sh 7,137, ch 152, near_dup 58, vtok 0;
products_purged_dsld_units_train 78, regular 0; c26_canon_train_dropped 0.

## 7. Authoritative chain ~/c27_ops/d48/auth (tree = git archive 6b52d6c, tgz b5a0d557; CPU only)
- producer rc0 465 s; rehash rc0 427 s PASS (mismatch_a/b 0, raw 0, giant forced 66,478 = 66,478, units_train giant 9,021 = 9,021).
- tamper negctl: flip rc=1, delete rc=1 (both FAIL as required).
- pre-flight rc0 1,088 s: every producer-controlled must-be-zero = 0 (shared_row_keys 0, purged_dsld_labels_train 0, case/value/
  render/family/gtin/dsld/fdc labels/det5_tx/universe_tx 0, near_dup 0, c26_canon_matches_train 0); HOLD-side info 0/0/0; c26 row /
  minhash not_run (D011-39 limit); info shared_value_row_keys 5, struct collisions 2,439. S2 rs_tk/rs_tv inconsistent 0/0.
  S4 surrogates 312,946 (open/attr 138,504; dsld attr 29,396 / tx 35,457; fdc attr 48,733 / tx 60,856), 1,496 HOLD families,
  4 malformed draws skipped.
- **sweep v1 FAILED** (rc1, 13,808 'row' violations: dsld/attr 4,892, open/attr 8,916). Inspected, not retried blindly.
  Named cause **RC-S "vacuous empty row"**: row_in_universe([]) returns False although an empty set is contained in any I(H).
  Diag audit/d048/hub/d48_sweep_diag.py on the identical draws: every one of the 13,808 cases failed only on EMPTY rows (all-None
  sampled cells; 0 bad rows with 1-2 items, 0 with >= 3); tok 0 and vtok 0 on all 1,046,970 cases. The producer is not affected
  (its universe row path requires >= LEAK_MIN_ITEMS = 3, as does the vault's rk). Preventive check: sweep v2 (c27 10094b7, not a
  pinned file) treats empty rows as contained, keeps every other check, test added (foreign non-empty row still flagged).
  v1 evidence kept (FAILED_4_sweep_v1, 4_sweep_v1.json).
- sweep v2 rc0: 1,236 units (all 501 open units, dsld 335, fdc 400), 1,046,970 cases, 3,312 forced dup/collide draws, **0 violations**.
- escrow drill rc0: c26 canon 2,774 / tables 2,774, purge 155 (vault loaders).
- S3 d46 negative control rc=1 as required (1,138 s, 07:40:56-07:59:18 CET): the same pre-flight on the failed d46 bundle (plain 270dcebc,
  rehash 38042471, kept 20,860/59,468/68 = 80,396) FAILS: shared_row_keys 114, purged_dsld_labels_train 78, near_dup_cases 101; every
  other required check 0; info shared_value_row_keys 130, struct collisions 4,015. The gate the d48 bundle passes does catch d46.
- SHAS.json (chain end): train_hashes.jsonl.gz a020b304..355d, rehash.json 7a271d6c..f19b, escrow/dsld_purge_h16.json d550be44..06cd,
  escrow/c26_canon.json 6fcf25fd..3613 (= ~/c27_ops/d48/d48_conf.sh). Evidence copied to audit/d048/evidence/ (counts and hashes only).

## 8. Release train-hashes-d48 (audit/d048/hub_ops/d48_train.sh sha 50a8f44f, conf c84442e4)
- prep rc0: plain/rehash re-hashed = conf; recipients read from vault main f403ec1e (age_recipient b09eafd5, vault_recipient d0603049);
  age v1.3.2 (tgz cbe24006, same as CI); cipher has exactly 2 X25519 stanzas, 0 other; train-side preflight with the vault-main
  g2g3_test.py loaders + vault-main pins on c27 6b52d6c: precheck_pinned_code / load_canon / stream_train_bundle / verify_pins /
  load_rehash OK, n_case 72,890.
- publish rc0 08:00:54 CET: release id 433604044, author oliversl1vka, target main, not draft/prerelease. Assets (GitHub digest =
  local = download re-check): train_hashes.age **ac8dbdd88093b3c498e081718b50f44e49e92dcf2d0a12b61e072a370734af98** (210,214,673 B),
  train_hashes_manifest.json **11ae8e9af7bb91d323721ab7364d9ab6eb8add002c18b821ebb1ab1cd40bdbc7**, rehash.json
  **7a271d6cccb8a86df4b5521cd05ffab14dcc0480b5217d5b7352d724c986f19b**; manifest binds cipher/plain/rehash; CI-style check OK.
- supersede rc0: train-hashes-d46 notes now start "SUPERSEDED by train-hashes-d48 (D011-48)"; its assets are unchanged and kept
  (cipher 730c5192, manifest 42d0ccbc, rehash 38042471).
- Vault main unchanged at **f403ec1e9f2cfebe7f1aa410f2c2146f10cc2b35** (pins f2ae3601); g2g3-test.yml blob c0c1c5f2 identical to a1349c8.

## 9. Residual producer-vs-vault differences (disclosed)
- The vault draws TEST with its secret key; the Hub cannot reproduce that draw. Soundness rests on the key-independent universe
  argument (consult Q2/Q4); the 8 alternate keys are a smoke test. The d46 negctl shows keyed variance (near_dup 101 under the 8 keys
  vs 0 in the vault run; rk 114 vs 1).
- shared_value_row_keys 5 and struct_hash_collisions_cross_family 2,439 are info-only (not in the 16 required_zero_checks).
- c26_row_matches / c26_minhash_near_matches not_run (D011-39 accepted limit).
- The vault report carries no row hash, so the single d46 rk hit was never traced (S6); nothing was selected on vault ids.
- RC-S was a sweep-only defect (universe_case_violation is not used by the producer or the vault); disclosed, v1 failure kept.

## 10. Next (not done in D011-48): ONE g2g3-test dispatch on vault main f403ec1e
Inputs: c27_sha 6b52d6cd515149c7fd686820ca9e82d95175a4db, test_sample_run_id 41765002631, sample_c27_sha
55184291024e58017a0b67d7b638c8fe1609f01f, train_hash_tag train-hashes-d48, canary_verify_run_id 41766125218, mode pretrain.
Title "g2g3-test 6b52d6c… pretrain" has no prior success. Per D011-47 §2: FAIL = STOP, no marker, no retry; PASS -> g2-receipt.

