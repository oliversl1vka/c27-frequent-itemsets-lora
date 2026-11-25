# D011-44 — countersign follow-through (4 Nov 2026)

Authority: Oliver, 4 Nov 2026 01:22 CET (Prague), owner message [pt114u], verbatim:
"I countersign D011-37 §2, D011-38 §3, D011-39 and D011-43 please follow through fully and autonomously working nonstop to get as much work done as we can without doing duplicite or incorrect work"
Recorded as SIGNED in decisions/2026-11-02_D011-43_step0b_consult_key_custody.md.
Research acceptance of the D011-39 post-review fixes (needed before step 4): D011-40 (F1–F5 accepted).

## Record of the 2 Nov post-login run (23:37:42–23:38:05 CET), out of order
- research/day0 push FAILED: `git init` made a non-bare repo, so `git fetch ... master:refs/heads/master` was refused
  ("refusing to fetch into branch checked out"). No DONE_push. The old post_login.sh did not stop on step failure, so
  the next steps ran: vault step 2 (c27-ctl-oliver/c27-vault main e77aa81 -> 8152e86), COSIGN_KEY / COSIGN_PASSWORD set
  (22:37:50Z / 22:37:51Z), release train-hashes-d43c published. Effect: the vault and release preceded the research/day0
  push. Nothing in those steps depends on the c27 remote (pins carry file shas; the gate sha 9878bc6 is pushed unchanged
  before any dispatch that checks it out), so no redo.
- Fix (this commit, audit/d043/hub_scripts/): push_day0.sh uses `git init --bare`; post_login.sh stops with
  STEP_FAILED on any failing step. The Hub copies in ~/c27_ops/d43 are byte-identical (sha256 a4aa0f74… / 7c1dc0d1…).

## Follow-through order (OLIVER_STEPS_ORDERED.md; fail-closed, once-only items not retried)
1. this record + commit; rebuild push bundle at HEAD
2. ff push research/day0 from the Hub (no force), verify by ls-remote
3. hash-verify vault escrow (c26_canon.json, dsld_purge_h16.json, cosign.pub) and release train-hashes-d43c assets
4. pre-canary readiness check -> PRE_CANARY_VERIFIED -> canary-verify once (dispatch.sh lock)
5. only on canary PASS: g2g3-test (pretrain), g2-receipt, signature verify vs escrow cosign.pub, then Hub key shred receipt
6. step 4b, plan_g2_gate read-only, N5 hand checks, N9 record
7. stop. G2_CONSENSUS_PASS is Oliver's (printf); never written by the executor.

## Results
(appended below as each step completes)

### Step 1 (01:23 CET) — DONE
Commit 1512ec7 (this record, SIGNED in D011-43, script fixes). Push bundle rebuilt at 1512ec7 (b64 sha256 7b891405…), Hub PUSH_SHA updated.

### Step 2 (01:25 CET) — DONE
push_day0.sh on the Hub (gh oliversl1vka): research/day0 92d9a10..1512ec7, fast-forward, no force. ls-remote = 1512ec7.
GitHub compare: 9878bc6, 0dc9b60 are ancestors (behind 0). DONE_push written; the bundle file removed by the script.

### Step 3 (01:28 CET) — DONE, all match
Vault main 8152e86 escrow vs Hub 3b escrow-out / pin: c26_canon.json 6fcf25fd… (2,774 tables), dsld_purge_h16.json d550be44…
(155 h16), cosign.pub 4babfe4b… = pin. Release train-hashes-d43c: train_hashes.age 1f56c0f8… = manifest cipher,
rehash.json 38042471… = manifest rehash, manifest 339bdbc9… = Hub file; manifest plain 270dcebc… = Hub train_hashes.jsonl.gz.
Vault pins regenerated at 1512ec7 = vault pins/g2g3_pins.json (3d927cc1…), no REPLACE_; plan_pins_sha256 4f6df897….

### Step 4 (01:31 CET) — STOPPED before dispatch (infrastructure blocker, NOT a canary FAIL)
Readiness: audit/d044/pre_canary_readiness_20261104.txt. The canary-plant run 40182582903 has no artifact: the vault repo's
Actions artifact retention is 1 day (maximum allowed 1), so canary_commit.json and canary_answer.age expired about 26 Oct.
canary-verify downloads that artifact before the compare step, so a dispatch now would fail before the compare. Its own guard
counts any completed run, so that failed run would use up the once-only dispatch with no verdict. So canary-verify was NOT
dispatched: PRE_CANARY_VERIFIED not written, CANARY_DISPATCHED absent, 0 canary-verify runs. Steps 5–6 not started (each
needs the canary-verify run id). No marker; consensus not void (no FAIL happened).
Note: every cross-run hand-off in the vault (canary-verdict -> g2g3-test -> g2-receipt -> shred_after_receipt download) also
falls under the 1-day artifact retention, so they must run within a day of each other once unblocked.
Needs a Research decision + Oliver (deviation from the pre-registered once-only plant; not done by the executor):
 (a) Re-plant: canary_plant.py is deterministic from CANARY_SEED, but canary-plant.yml is also once-only. Needs a vault
     workflow change (e.g. allow a re-plant whose canary_addendum.json sha equals the original 53a573c1…, proving the same
     answer commitment), a new plant_run_id re-pinned in manifests/plan_g2_pins.json, tools/make_vault_pins.py, tests and the
     vault pins, then canary-verify within 1 day.
 (b) Change canary-verify to take the commitment and answer from a non-expiring place. Not possible for the original
     answer: canary_answer.age is gone.
 (c) Raise the retention at the org or account level (maximum_allowed_days is 1). This stops the same problem for the later
     runs, but it does not bring back the expired plant artifact.
