# D011-47: g2g3-test 41766225101 = OUTAGE (train-bundle recipient defect); re-encrypt as train-hashes-d46; one re-dispatch
Ruling by Research under Oliver's standing order and countersign [pt114u] (01:22 CET Nov 4), issued 04:20 CET: Part C fix approved
subject to one Sonnet 5.5 high consult. Follows D011-46 Part C.

## 1. Outage report (written before any lock change)
- Run https://github.com/c27-ctl-oliver/c27-vault/actions/runs/41766225101: title "g2g3-test e2603f509f03c20325758b51874b9a1cb60513e7
  pretrain", head a1349c8 (vault main, unchanged since), attempt 1, created 2026-11-04 04:17:54 CET.
  Inputs: c27_sha e2603f5…, test_sample_run_id 41765002631, sample_c27_sha 5518429…, train_hash_tag train-hashes-d43c,
  canary_verify_run_id 41766125218, mode pretrain.
- Every step up to and including "Fetch train hash bundle and verify cipher" succeeded. "Decrypt test cases and train hashes" FAILED
  with "age: error: no identity matched any of the recipients". **"Run g2g3-test (counts only)" was SKIPPED**: no compare ran and no
  counts were produced. Handoff skipped, persist skipped, 0 artifacts, no release g2g3-test-41766225101 (404).
- Classification: OUTAGE before the compare step, caused by the D011-42/43 recipient defect. It is not a leak FAIL, so the no-retry
  FAIL rule does not apply. CANARY PASS 41766125218 stands.
- Evidence frozen verbatim in audit/d047/evidence_41766225101/ (run, jobs and artifacts JSON, the full 967-line log, the g2g3 run
  list, the Hub DONE/DISPATCHED files, the d43c release JSON). sha256 values are in audit/d047/evidence_41766225101.sha256; copies are
  also on the Hub in ~/c27_ops/d47/evidence. The run is not deleted and not re-run.

## 2. Root cause
train-hashes-d43c/train_hashes.age (cipher 1f56c0f8dc329c20…) was made in D011-42 step 3b (audit/d042/d42_3b_chain.sh:132) with
`age -r manifests/escrow_age_recipient.txt`, sha b09eafd5. That is the D009 SE-1 Mac-only key (= vault escrow/age_recipient.txt).
CI decrypts with VAULT_AGE_KEY, which belongs to escrow/vault_recipient.txt (d0603049).
Header audit, no keys needed:
- train_hashes.age: 1 X25519 stanza.
- test_cases.age and test_reserve.age: 2 stanzas.
- canary_answer.age: 1 stanza (vault key), decrypted successfully by canary-verify.

## 3. Consult g2v5_sonnet_d047_cc_20261104 (served claude-sonnet-5-5, effort high, ONE model call)
- The first invocation at 04:22 never reached the model: a relative prompt path broke the stdin redirect before claude ran (calls
  log rc=1 with an empty bytes_in). The lock was renamed *.noop_0422_relpath_no_model_call, then the single real call ran at 04:24.
- Verdict YES_WITH_MUST_FIX: (a) outage is correct, (b) re-encrypt is correct and sufficient, (c) one re-dispatch is correct.
- Prompt, json and md are in audit/consult/.
- Disposition is in §5 below.

## 4. Other artifacts (consult: no other defect)
Every artifact CI decrypts is encrypted to the vault key, and each decrypt except test_reserve.age succeeded today:
bundle-5518429 parts, test_candidates.vault.age, test_cases.age, canary_answer.age. test_reserve.age uses the same `-R age -R vault`
command as test_cases.age; it should decrypt but has not been proven by use. test_candidates.age and escrow/salts.age are Mac-only
by design and never decrypted in CI. train_hashes.age is the only defect.

## 5. MUST/SHOULD disposition (filled in as applied)
- MF1 applied: evidence frozen (see §1). The Hub DONE_g2g3 (39b0cd9c) and DISPATCHED_g2g3 (2b8ed752) were moved verbatim to
  ~/c27_ops/d47/g2g3_lock_archive_41766225101/ along with RECORD.txt (4b65d758), not deleted. Only the g2g3 state was touched.
- MF2 applied: the outage report (§1) and Oliver's go (the D011-47 ruling under [pt114u]) were committed and pushed at 318df17,
  before the lock was cleared.
- MF3 applied. Release train-hashes-d46:
  - id 433477641, author and uploader oliversl1vka, published 2026-11-04 04:27:24 CET, target main.
  - Assets: train_hashes.age 708072132, cipher 730c5192a4800b3c4e2f923b365a2682631355c8804147be67c24dba878d3d23 (228455879 B).
  - train_hashes_manifest.json 708072133, sha 42d0ccbc04ddb5a8eb9252735b093f503289995943a4c2c4784e83c58ef4e2d2: only cipher_sha256
    changed; plain_sha256 270dcebc… and rehash_sha256 3804247114… are unchanged.
  - rehash.json 708072135, sha 3804247114f1fb9f71e16b9dd0a943ce92abfda4a1c64a502e4b58c998cbdc0a, byte-identical to d43c.
  - Recipient files fetched from vault main a1349c8 and sha-checked: b09eafd5 (age_recipient) and d0603049 (vault_recipient).
  - After upload, all assets were downloaded the way CI does: all three shas, the CI-style cipher/rehash checks and the 2 stanzas
    re-checked OK. The release is not to be edited. Hub conf TRAIN_TAG=train-hashes-d46 (d46_conf.sh 68afbc9b); also used by
    fetch_4b.
- MF4 applied: train_hash_tag is not re-pinned in c27 plan_g2_pins.json or in the vault pins, so c27_sha e2603f5 and vault main
  a1349c8 stay unchanged. The binding is this record plus the run inputs.
- MF5 applied: the plaintext sha 270dcebc… was re-checked just before encrypting.
  - Encrypted with age v1.3.2 from the same tarball as CI (cbe24006), using `-R age_recipient.txt -R vault_recipient.txt`.
  - Exactly 2 X25519 stanzas and no other stanza types.
- MF6 checked:
  - g2-receipt binds an explicit g2g3 run id that must be a success with the right title; a failed run with the same title does not
    matter.
  - The shred, fetch_4b and gate scripts do not read DONE_g2g3. No script hard-codes d43c apart from the conf, now changed.
  - plan_g2_gate takes the train sha from the Hub plaintext file and the TRAIN data manifest (train_hashes_sha256), not from any
    release manifest.
- MF7 checked:
  - The inventory covers the deployed vault main workflows: vault main = a1349c8 = head of 41766225101, and the D011-46 files were
    sha-verified at push.
  - The Hub scripts (d46bin) do no decrypting.
  - At re-dispatch, vault main is still a1349c8, so the workflow bytes are identical to those of the outage run.
- SHOULD 1: train-hashes-d43c is superseded and kept (cipher 1f56c0f8…, release JSON is in the evidence folder).
- SHOULD 2: the runbook defect is noted here. Any future train-hash cipher must use both `-R` recipients (d42_3b_chain.sh:132 was
  Mac-only).
- SHOULD 3 applied: a train-side preflight on the Hub ran the pinned vault g2g3_test.py loader on the plaintext:
  precheck_pinned_code, load_canon, stream_train_bundle, verify_pins and load_rehash. No test data was used. OK in 19 s, 2.3 GB RSS.
- SHOULD 4: the tag format is not parsed anywhere; "d46" only means "made under D011-46/47".
- SHOULD 5: test_reserve.age has not been proven decryptable in CI (see §4). g2g3 does not decrypt it.
- SHOULD 6: g2g3-test only fetches the canary-verify hand-off read-only (handoff.py fetch), so the PASS stays reusable.

## 6. Re-dispatch (once)
- g2g3-test **41767345607** (https://github.com/c27-ctl-oliver/c27-vault/actions/runs/41767345607). Inputs: c27 e2603f5,
  test_sample_run_id 41765002631, canary_verify_run_id 41766125218, train-hashes-d46, pretrain. Vault main a1349c8.
- Run steps: decrypt succeeded (the d46 fix works). "Run g2g3-test (counts only)" ran and exited 1; handoff and persist were
  skipped, so no release exists.
- Diagnostic artifact g2g3-report-diag: g2g3_report.json sha f5258896a05c04d98bc2c602f9e408e5f46d2769f186c599270a11c1338a4aa1,
  copied to audit/d047/g2g3_report_41767345607_diag.json (counts and hashes only).
- **pass=false: G2 FAIL on real must-be-zero counts.**
  - **shared_row_keys = 1** and **purged_dsld_labels_train = 78**, both must_be_zero and both in plan_g2_pins required_zero_checks.
  - The other 14 required checks are 0.
  - Not required: shared_value_row_keys 5, struct_hash_collisions_cross_family 5, test_vocab_rows 425; c26_row_matches and
    c26_minhash_near_matches not_run (c26_row_level absent).
- Validity of the compare:
  - self_canary detected 7 of 7 planted (c26, c26v, exact, gtin, near_dup, renamed, utx).
  - canary plant 41765282018, verify 41766125218, verdict sha 2a9f24bc. pins 6807dba8, rehash 38042471, train_binding marker
    8b497471.
  - n_test 735, n_train_cases 80396, hold families 1496.
- Per D011-47 §2: **G2 FAIL means STOP, no marker, no retry.** Not run: g2-receipt, signature verify, cosign shred, step 4b,
  plan_g2_gate, N5/N9.
  - The Hub cosign key and password are NOT shredded; the shred is gated on a receipt.
  - G2_CONSENSUS_PASS must not be written. Hub g2g3 once-state DONE_g2g3 = 41767345607 (kept).
  - Stopped at 04:32 CET.
