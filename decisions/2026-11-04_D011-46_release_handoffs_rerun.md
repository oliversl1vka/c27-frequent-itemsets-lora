# D011-46: release hand-offs + guarded deterministic re-run of assign-split / test-sample (04 Nov 2026)

Ruling by Research under Oliver's standing order and [pt114u] (01:55 CET): adopt D011-45 Part B options 3 + 2 (option 1 not asked of
Oliver). Every vault hand-off moves to release assets with hash pins; one guarded deterministic re-run of assign-split and test-sample
must reproduce the recorded hashes exactly or refuse with no assets; the frozen split must not change. One Sonnet 5.5 high consult,
Composer build, full-chain rehearsal in the scratch repo with dummies, then the real chain without pausing; stop before the marker.

## Part A: design, probes, consult (about 01:58-02:20 CET)
- Design: vault-staging/d011_46/DESIGN.md. Consult disposition: vault-staging/d011_46/DISPOSITION.md.
- Records the re-run is checked against (all already on record): manifests/test_commitment.json b691cd08… (918 candidates, sorted-id hash
  83bab34d…, gate stat/crit, 18 counts); Hub train_pilot_assigned.json 0c6615fc… (used by run 13); Hub dev_assigned.json c811a26d…;
  assignment_public.json prefix f56aec75; manifests/test_sample_summary.json 44046af8… (cases_sha256 01a60d24…, n_reserve 183).
- Identity-derivation probe (about 02:00 CET; audit/d046/idprobe_result_20261104.txt): the check code reproduces 0c6615fc… and c811a26d… exactly from
  split lists (Hub, fake public file, no TEST information).
- Sampler determinism probe (about 01:58-02:08 CET; audit/d046/detprobe_result_20261104.txt): frozen sampler at 5518429 on 208 real DEV units with a dummy key gives
  identical case-file / reserve / summary hashes under PYTHONHASHSEED 0, 1, 4242 (Python 3.12.6; other versions absent on the Hub).
- Consult g2v5_sonnet_d046_cc_20261104 (served claude-sonnet-5-5, effort high; one call, lock consumed): APPROVE_WITH_CHANGES,
  9 MUST / 11 SHOULD; prompt, json, md in audit/consult/. All MUSTs applied (MUST 6 with one enumerated scratch-only token substitution);
  SHOULD 2, 3, 5 rejected with reasons.
- Residual (MUST 8): no original plaintext hash of test_cases.jsonl / test_reserve.txt exists; their identity rests on the pinned-input
  pure-function argument plus the exact summary match. New plaintext hashes are recorded by the re-run for every later step.

## Interruption note (02:45 CET)
The executor run was interrupted at about 02:45 CET, during rehearsal phase 1 (a box command was aborted at spawn time). A read-only
state audit was done before resuming, at about 02:47 CET:
- c27-vault main is 8152e86, unchanged. There have been no c27-vault Actions runs since 01:55 CET. Lifetime run counts are
  assign-split 1, test-sample 1, canary-plant 1, canary-verify 0, g2g3-test 0, g2-receipt 0. The only releases are
  bundle-5518429 and train-hashes-d43c.
- Rehearsal repo oliversl1vka/c27-d046-rehearsal (private, scratch): main 4d3d485, with no Actions runs yet. It holds only the
  releases bundle-sim and train-hashes-sim. The dummy secrets are set. The first dispatch failed with a 404 because the repo's
  default branch was research/day0 at the time. Fixed after the audit: default branch switched to main, and every workflow file
  removed and re-added in two scratch commits (final tree byte-identical to the phase-1 tree) so GitHub registered all 7.
- Consult g2v5_sonnet_d046_cc_20261104 has already been consumed (Part A). No new consult was made.
- No cursor-agent or Claude processes were running on the box or the Hub. One stuck git push on the Hub was cleared; it was ours and
  was waiting at a credential prompt.
- research/day0 is d089ae3 both locally and on the remote. The Hub once-only state dir ~/c27_ops/d46 does not exist yet.
Conclusion: no once-only action had started, so nothing was ambiguous. Work resumed at rehearsal phase 1, step 6 (the original
workflows in scratch).

## Interruption note 2 (about 03:35 CET) and resume audit (about 03:40 CET)
The executor was interrupted a second time at about 03:34 CET, during rehearsal phase 3 (g2g3-test in scratch). Read-only audit on
resume: c27-vault main 8152e86 unchanged; no c27-vault Actions runs since 2026-10-25 (assign-split 1, test-sample 1, canary-plant 1,
canary-verify 0, g2g3-test 0, g2-receipt 0); releases only bundle-5518429 and train-hashes-d43c; Hub once-only dir ~/c27_ops/d46
absent; no cursor-agent/Claude processes. No once-only action had started on the real vault, so nothing was ambiguous.

## Part B: full-chain scratch rehearsal (oliversl1vka/c27-d046-rehearsal, dummy keys/salts/seed, synthetic data) - PASS
Driver ~/archive/d46reh on the Hub (p1/p2/p3.sh, REC log rec.txt; copy in audit/d046/rehearsal_rec_20261104.txt).
- P1 (02:50-02:52 CET): original workflows run once each (assign 41756783704, sample 41756865977, plant 41756925294), artifacts
  deleted to simulate expiry.
- P2 (02:55-03:19 CET): D011-46 overlay via mkscratch (11 enumerated substitutions + one scratch persist-failure switch); release-probe,
  keycheck; assign mismatch refused (no release, attempt-2 refused); real assign re-run 41758377621 commitment == pin; Hub once-lock and
  workflow refuse 2nd assign; forged extra asset refused; dry run makes no release; sample with ORIGINAL assign id refused; summary
  mismatch refused; real sample 41758765278 summary == pin and plaintext cases/reserve == ORIGINAL run; 2nd sample refused; induced
  persist failure -> rerun_persist (failed jobs only) -> release; 2nd plant refused. Re-plant 41759857114.
- P3 (03:22-03:51 CET): S1 re-pin; verify refused before readiness; canary FAIL path verdict FAIL exit 40 and g2g3 refused on it;
  readiness refuses wrong flagged; canary-verify PASS 41760558509; 2nd verify refused (Hub + workflow); g2g3-test pretrain 41763202184;
  g2-receipt 41763302168 (receipt.json 899e6849…); shred refuses wrong pub pin (rc 33) and wrong c27 sha (rc 32), then shreds with
  sig verified against escrow pub; fetch_4b OK and refuses non-empty dir; plan_g2_gate pre-marker REFUSE "missing consensus pass"
  (expected); gate_partial OK; N5/N9 hand checks all true; forged user-created release refused; immutable-release probe: upload to a
  published release refused ("Cannot upload assets to an immutable release"; the REC line's "post_publish_upload_refused=false" is a
  driver grep slip, the API response shows true).
- Scratch-only resets (each deleted the failed scratch run; all failures were before any TEST decrypt, no release made):
  1-3 (02:58-03:14) BG_N_DUMMY rehearsal config, handoff.py release time created_at->published_at, rerun --failed carry-over handling
  (both handoff.py fixes are in the production build); 4 (03:32) test_g2g3_test.py C27_CHECKOUT path (in the production build);
  5 (03:39) scratch vault lacked dummy escrow c26_canon.json/dsld_purge_h16.json (mkscratch only substitutes files present in the
  mirror base; the real vault holds both); 6 (03:49) synthetic train bundle had hold_fam lines only for train-case families
  ("TEST family missing from hold map"); production g2g3_train_hashes.py writes one for every non-pilot non-train family, so this is
  a simulator gap: Composer added audit/d046/rehearsal/fix_hold_map.py + sim_build fix + test; scratch release train-hashes-sim2.
- Byte check: every file the rehearsal used from in/stage, in/hs, in/gate, in/tools equals the box copy (vault-staging/d011_46,
  audit/d046/hub_scripts, src/h1render, tools). Real vault 8152e86 vs scratch tree: canary_plant.py, g2g3_test.py, assign_split.py,
  test_sample.py, probe-guard.yml, README identical; differences are the D011-46 files, dummy escrow and pins only.
- Dummies shredded on the Hub (vault/oliver age keys, both salts, canary seed; cosign key+password shredded by the P3 shred step);
  the 6 dummy repo secrets deleted. Only public keys remain in the scratch dir.

## Part C: REAL chain (04:00 to 04:20 CET), STOPPED at g2g3-test
Vault main 8152e86 -> 40c8320 (D011-46 files, sha-verified) -> a1349c8 (re-pin). All runs on c27-ctl-oliver/c27-vault:
- release-probe 41764224544 success. Real vault releases are NOT immutable (immutable=false; a post-publish upload was accepted;
  probe release and tag deleted). DESIGN.md has no immutability requirement and --require-immutable is not wired (BUILD_NOTES dev 4).
  Hand-off integrity rests on the asset sha pins, the bot author/uploader, run id and published_at checks.
- canary-keycheck 41764343834 success.
- C27_FF_TOKEN preflight (spends nothing once-only): test-sample-dry 41764431034 with the original assign id; both checkouts
  succeeded, then DRY_FAIL at the hand-off fetch as expected (no release).
- assign-split re-run 41764504870 success: identity OK, release verified, test_commitment = b691cd08 (pin).
- test-sample-dry 41764813307 DRY_OK.
- test-sample re-run 41765002631 success: sample_summary.json = 44046af8 = manifests/test_sample_summary.json (byte-identical).
- canary-plant re-plant 41765282018 success: addendum 53a573c1 = D011-45 pin.
- Re-pin: c27 e2603f5 (plan_g2_pins canary.plant_run_id 41765282018, plan sha c60abfee; manifests/vault_handoff_d046.json).
  Vault pins: g2g3_pins 6807dba8, handoff_pins 75ec45fb. Tests 572 passed.
- Readiness READY (32 vault files byte-verified).
- **canary-verify 41766125218 (ONCE): CANARY PASS.**
- **g2g3-test 41766225101 (pretrain, c27 e2603f5, ts 41765002631, cv 41766125218, train-hashes-d43c): FAILURE** at "Decrypt test
  cases and train hashes": "age: no identity matched any of the recipients". No release was created and persist was skipped.

### Root cause (read-only)
train-hashes-d43c/train_hashes.age (cipher 1f56c0f8) was encrypted in D011-42 step 3b (audit/d042/d42_3b_chain.sh:132) only to
manifests/escrow_age_recipient.txt (sha b09eafd5). That is the D009 SE-1 Mac escrow key (= vault escrow/age_recipient.txt), whose
private half exists only on Oliver's Mac. The workflow decrypts with VAULT_AGE_KEY, which belongs to escrow/vault_recipient.txt
(d0603049). test_cases.age is encrypted to both recipients, so it decrypts. The rehearsal could not catch this, because its
simulated train bundle was built against the dummy vault key. This is a D011-42/43 defect, not a D011-46 one.

### Why STOP
dispatch_d046.sh exit 40 = "g2g3 failure: stop, no retry" (DESIGN §10 is fail-closed), and the fix changes the brief-pinned
train_hash_tag. Nothing was retried. Hub once-state: DONE_g2g3 = 41766225101. The CANARY PASS stands.

### Proposed fix (needs Oliver/Research approval)
1. On the Hub, re-encrypt the existing plaintext ~/c27_data/g2g3_bundle/d42_20261102_d43c/train_hashes.jsonl.gz (plain 270dcebc =
   manifest plain_sha256, re-checked) with pinned age v1.3.2 to BOTH escrow/age_recipient.txt and escrow/vault_recipient.txt.
   These are the same recipients test-sample uses.
2. Publish a new release train-hashes-d46: a new manifest with only cipher_sha256 changed, plus the same rehash.json (3804247114).
3. Clear only the Hub DONE_g2g3/DISPATCHED_g2g3 lock, with a record. The g2g3-test workflow refuses only a prior SUCCESS with the same
   title, so a second dispatch is allowed: g2g3 e2603f5 41765002631 41766125218 with TRAIN_TAG=train-hashes-d46.
4. Then g2-receipt -> verify -> shred -> 4b -> gate -> N5/N9 as planned.
