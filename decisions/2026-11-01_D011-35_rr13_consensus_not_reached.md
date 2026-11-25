# D011-35 — Sonnet re-review of run 13: consensus NOT reached; Opus final not called
Decided by Research under Oliver's standing order, 2026-11-01 ~03:30 CET.

## Evidence
- Sonnet re-review id g2v5_sonnet_rr13_cc_20261101 (claude-sonnet-5-5, high, claude_consult.sh, one call, absolute prompt
  path, rc 0, 03:08-03:09 CET). Prompt audit/consult/g2v5_sonnet_rr13_prompt.md (62,302 B); output
  audit/consult/g2v5_sonnet_rr13_cc_20261101.{json,md}.
- VERDICT_RR13: AGREE_WITH_CHANGES; G2_CONSENSUS_READY: NO. Run 13 accepted as hub-side key/filter evidence (no re-run
  needed); canary assessment agreed on substance; D003 = plan profile; D011-34 fallback agreed (uci:339 only); early baseline
  eval: no (D011-29).

## Ruling
1. Sonnet does not agree to consensus, so per the 1 Nov brief step 3 the single Opus final (claude_opus_final.sh,
   g2v5_opus_final_*) is NOT called. Its one-shot authorisation stays unused.
2. No G2_CONSENSUS_PASS step is offered to Oliver yet. No P1/H1-render gate preparation beyond what exists; no GPU work.
3. Confirmed by code read (box, counts only): check_consensus would fail on run 13 for two independent reasons:
   a. no XCANARY_RESULT.json in the rundir — chain34's cmd_xcanary ran g2_xcanary_eval.py without --out/--nonce;
   b. _xcanary_ok requires n_disagree == 0, and g2_xcanary_eval counts the 5 clean|flagged as disagreements.
   This is Sonnet change 1 (MAJOR). Planned fix (needs a new review): treat leak misses as hard 0; pin the 5 expected
   over-flags by item index + items_sha256 (allowlist), fail on any new or missing over-flag; then produce XCANARY_RESULT.json
   with --out/--nonce on run 13's hold_keys (7be74d8d…) and dry-run check_consensus logic (without a consensus file).
4. Other BEFORE_CONSENSUS items (Sonnet 2-8): c26 hubonly_stale=96 definition (code: HOLD records in the stale D011-17 hubonly
   exclusion list that the final match + universe no longer exclude; the final list governs), plan-G2 bullet status table,
   unprepped=1 explanation, verify4 row-key count vs det5, nonce-stripped filter equality for seed-1, code sha table, d034b
   follow-ups, Opus package hygiene. LATER_GATE but before the human marker: vault blind canary + g2g3-test + signed receipt on
   hold_keys 7be74d8d94fce009 (Oliver dispatch). Consumers (H1-render, TRAIN render) bind bacc0267, drop uci:339, apply filter
   439f55d7.
5. Next consult: after the fixes, ONE new Sonnet re-review id is needed (the 1 Nov brief authorised exactly one), then the Opus
   final. Requires the parent/Oliver to authorise that further Sonnet id.

## For later (not usable now): what the human marker will be, once consensus exists
- File: ~/c27_data/g2/run_20261031_100055/G2_CONSENSUS_PASS (mode 600), two lines:
  line 1 = provisional nonce e3308f21643b8aa6; line 2 = sha256 of G2V5_DET_VERIFY_OK_PROVISIONAL
  (8b4974714cb8fd0c01272f97f046869eca396959ef17fb162435ba032f6c6e4f at 2026-11-01). It also needs a valid XCANARY_RESULT.json.
