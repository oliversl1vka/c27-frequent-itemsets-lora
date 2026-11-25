# D011-36 — fixes for Sonnet rr13 (D011-35) before consensus
Decided by Research under Oliver's standing order, 2026-11-01 (relay 03:11 CET). Logged by the executor.

## Ruling
Implement every BEFORE_CONSENSUS change from Sonnet re-review g2v5_sonnet_rr13_cc_20261101, without a G2 rerun:
1. X-canary over-flags pinned by item index and canary-set sha (manifests/g2_xcanary_overflag_pin.json, sha 114bd75a…); missed leaks stay
   a hard 0; any new or missing over-flag fails. g2_xcanary_eval.py gains --pin; g2_consensus._xcanary_ok accepts n_disagree 0 or the
   exact pinned form. Built by Composer (composer-2.5), reviewed by the executor (one tightening: n_missed_leaks must be a real int).
2. XCANARY_RESULT.json regenerated with --out/--nonce/--pin for run_20261031_100055 on the Hub (sha 2893149e…); Hub dry run:
   check_provisional TRUE, _xcanary_ok TRUE; no consensus file written.
3. Explanations, per-bullet plan-G2 status, code sha table, d034b follow-ups, Opus package hygiene: audit/g2/run13/g2_consensus_package.md.
   Addenda appended to D011-34 (full manifest sha, effective units) and D011-32 (superseded failed-record list).
4. Found while preparing: h1render_prep.g2_guard called check_consensus(g2, det) without a code dir, so real mode could never pass
   (fail closed). Fixed to pass ver, fsha, det5_path; tests/h1render/test_d011_36_guard_consensus.py (pass + 3 refusals).
   src/pcad/render_pilot_v4.py and hub/run_pcad_v5.sh keep the old call (src/pcad off-limits; not on the H1 path) — disclosed.
5. Inactive-mode identity evidence: tests/h1render/test_d011_36_inactive_identity.py (vs 134f4cd; hashes in the package §4).
6. Blind-canary hub score on run 13: g2_canary.py flagged 9 (n_train_items 40, n_hold_items 35; addendum sha 53a573c1…, same plant run
   40182582903), identical to runs 7/8. The verdict is the vault's canary-verify (once-only), Oliver's dispatch.
7. Then ONE new Sonnet re-review (new id); Opus final only if it says consensus-ready. G2_CONSENSUS_PASS stays human-written.
