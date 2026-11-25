# D011-37 — genuine Opus final, D011-29 amendment, canary-verify pre-registration, vault workflow drafts, deploy (2026-11-01 04:00 CET)
Decided by Research under Oliver's standing order (relay 04:00 CET). Logged by the executor.

## 1. Opus final
- g2v5_opus_final_20261101 (03:49 CET) was served by claude-sonnet-5-5 (box ~/.claude/settings.json availableModels Sonnet-only); it is
  NON-COUNTABLE. Oliver's 2026-10-30 authorisation (D011-28) was for one GENUINE Opus pass, which has not happened.
- claude_opus_final.sh gets a hard model check: after the call it parses modelUsage; unless the only model is claude-opus-5-5 and rc 0,
  the call is marked NON_COUNTABLE (sidecar <out>.NONCOUNTABLE, log line served=…, verdict=…) and the script exits non-zero (4).
  Backup: claude_opus_final.sh.d037bak. A separate once-only lock family g2v5_opus_final2_* is added for the one replacement call.
- settings.json is backed up, claude-opus-5-5 is added to availableModels for exactly ONE call under id g2v5_opus_final2_20261101,
  then the settings are restored to Sonnet-only and the restore is verified (sha of restored file = backup sha).
- If Opus is unavailable (error, quota or plan refusal): no retry, no substitution; record and report.

## 2. D011-29 amendment (binding from now)
D011-29 item 3 ("after G2 consensus and H1-render PASS the executor proceeds without asking to render, train and run the baseline
eval") is amended:
- G2_CONSENSUS_PASS (the hub-side marker) is HUB-SIDE consensus only. Its presence alone authorises NO GPU run, no training (incl.
  fine-tune launch), no baseline eval, no materialise-test and no TEST mode.
- Those require plan-G2 PASS: a successful vault g2g3-test run (mode pretrain, all must-be-zero counts 0) AND a CI-signed G2 receipt
  (g2-receipt, COSIGN_KEY, pinned workflow sha) whose signature verifies against vault/escrow/cosign.pub — plus H1-render PASS as before.
- Until a launch guard enforces the receipt (open item: train_real.py / base_eval.py require_gate must verify the receipt signature
  and its c27_sha / marker sha / xcanary sha fields), this written amendment is the barrier; the executor must not start GPU work on
  the marker alone.
- Plan-order note (disclosed): PLAN_FINAL_v4 schedules g2g3-test with materialise-test (rows 10.4–11.6). The pretrain mode drafted
  under item 3 runs on the test-sample artifact instead, so it can precede training; TEST-mode g2g3-test stays at its plan slot.

## 3. canary-verify pre-registration (written BEFORE dispatch)
- canary-verify (c27-ctl-oliver/c27-vault, once-only) with plant_run_id 40182582903 and flagged 9.
- PASS = the workflow prints "CANARY PASS" (flagged equals the planted expected count exactly).
- FAIL (any mismatch: over-count OR under-count) = G2 FAIL for run 13: no marker, no retry, no second plant without a new Research
  ruling, no detector or threshold tuning to fit the result, and any consensus (Sonnet/Opus) recorded for run 13 is void.
- A workflow error before the compare step (artifact expired, auth) is an outage, not a FAIL; it is reported and not retried without
  a ruling.
- The executor does not learn the planted count; only the PASS/FAIL line is recorded.

## 4. Scope record
audit/g2/run13/G2_SCOPE_RECORD_run13.md carries the scope sentence and the bound shas, incl. XCANARY_RESULT.json sha256
2893149eea42e3ed729f4bd5131ed4b0bb94de33f144dc1e5f00d17225292b69 (re-hashed at marker time). TRAIN-side purged DSLD stays OPEN
(det5 counts HOLD-side only); it is checked by g2g3-test check g (purged_dsld_labels_train).

## 5. Vault workflow drafts
g2g3-test.yml and g2-receipt.yml (+ vault-src/g2g3_test.py and its unit test) drafted under vault-staging/d011_37/ following the
vault conventions (dispatch-only, read-only permissions, oliversl1vka actor/ref guard). Not pushed to the vault; Oliver pushes.

## 6. Deploy
g2_consensus.py 9836d71c…, g2_xcanary_eval.py 6ca32f62…, g2_xcanary_overflag_pin.json 114bd75a… deployed to ~/c27_ops/g2 with backups
(*.d37bak) and sha checks, then a scratch end-to-end check_consensus (copied rundir, synthetic consensus file) + check_provisional.
