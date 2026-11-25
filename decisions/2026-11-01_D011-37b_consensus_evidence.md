# D011-37b — G2 hub-side consensus evidence (executor record; NOT a marker)
- Sonnet re-review g2v5_sonnet_rr13b_cc_20261101 (claude-sonnet-5-5, high): AGREE_WITH_CHANGES, G2_CONSENSUS_READY YES (hub-side).
- Opus final g2v5_opus_final2_20261101 (claude_opus_final.sh, --tools "", --effort high, one call 04:10:13-04:13:00 CET):
  modelUsage = {claude-opus-5-5} only, rc 0, wrapper verdict COUNTABLE (sidecar .COUNTABLE; no .NONCOUNTABLE); settings.json restored
  to Sonnet-only, sha equal to backup (6bf0d56ab7b040f6…). Verdict AGREE_WITH_CHANGES, G2_HUBSIDE_CONSENSUS YES.
- The earlier g2v5_opus_final_20261101 was served by Sonnet and is non-countable.
- Both reviewers agree that run 13 is a valid hub-side G2 v5 pass. G2_CONSENSUS_PASS is NOT written; Oliver writes it only after the
  BEFORE_MARKER items: launch-guard hard refusal (Opus #1, open), canary-verify PASS (pre-registered), push, scope record +
  countersignature, marker procedure with re-hash and post-write read-only check. e2e negatives (wrong nonce, missing/tampered
  XCANARY) added: all FALSE; baseline/restore TRUE (audit/g2/run13/e2e_neg_check_consensus_d011_37.json).
- A canary-verify FAIL voids this consensus (D011-37 §3). Plan-G2 PASS stays unreachable until the TRAIN/TEST hash producers and the
  vault workflows exist and are independently reviewed.
