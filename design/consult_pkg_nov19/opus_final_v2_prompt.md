C27 G2 v5 FINAL VERIFICATION PASS (D011-15 (d)). You are the independent final verifier. Read-only: no git, no network, no env or
credential reads, never print record ids. Repo at the given workspace. Scope: src/g2/g2_det5.py, g2_verify4.py, g2_selftest5.py,
g2_canary.py, canon_memo.py, hub/run_g2v5.sh, design/G2_v5_design_brief.md, decisions/2026-10-25_D011_g2_canary_hunt_gates.md (D011-12..16), decisions/2026-10-27_D011-19*/D011-20*/D011-21*.md, tests/g2/,
audit/g2/hunt*_findings_grok46.json, RUNLOG.md, plus the aggregate run-6 Hub result counts in audit/g2/g2v5_run6_result.json.
1. Is every det3 and det4 key still emitted (strict superset)? Any path where a TRAIN copy of a HOLD record escapes (row, table,
   column, ingredient text, GTIN, unreadable/timeout, units-short)?
2. Which C25/C26 mistakes could this design repeat (C26: leakage introduced although C25 leakage was known; checks that agreed with
   themselves because they shared code or normalisation; fail-open defaults; a 'pass' marker written without independent readback)?
3. Do verify4 and det5 share code in a way that makes verify non-independent? Is that disclosed and acceptable?
4. Liveness: can the run hang or silently mark PASS after a timeout/OOM?
Answer with: VERDICT PASS|FAIL, then findings (severity blocker/major/minor/info, file:line, testable check). Aggregates only.
5. Check the changes in the addendum below (C27-G2-11/14/15, D011-19 phase 2, D011-21 grace) for any fail-open path or key difference, and answer A1-A4.

# Addendum for the Nov-19 consults: changes since the D011-15 design brief (aggregates only)

Written by Research 2026-10-27 (CET). Sonnet 5.5 high and Opus 5.5 high were PENDING_QUOTA for every try (CLI usage limit, resets 2026-11-19).
All builds below were done by Composer 2.5 via the Cursor CLI on the box. G2-v5 stays PROVISIONAL until both consults agree.

## Named causes and fixes (each fail-closed; frozen split unchanged; no wall raised except the D011-19 phase-2 cap for one record class)
- C27-G2-8: 97 HOLD records reported as C26-excluded were Hub-only stale entries, so the counter was renamed info_hold_c26_hubonly_stale (run 3: 97 -> STOP 0).
- C27-G2-10: an earlier round chunked only the keying of an already materialised table (no memory gain); abandoned.
- C27-G2-11 (fail-open risk): reader `except Exception` blocks swallowed MemoryError and the SIGALRM TimeoutError. Fixed: these are re-raised and the record is counted as unread (STOP). Run 3 had no record past its limit, so its counts were unaffected.
- C27-G2-12/13: monolithic streaming-reader rounds stalled; the sqlite sink was too slow for the 2700 s wall. The streaming approach was abandoned (D011-19).
- D011-19 option (ii): records whose zip has a member over 1 GiB (from central-directory metadata) run alone in a phase 2 after phase 1,
  with a 4 h per-record wall and RLIMIT_AS 256 GiB. The reader, key, filter, STOP and verdict code are unchanged. A timeout or OOM still raises the STOP.
  Files: src/g2/g2_det5.py, src/g2/g2_verify4.py (_RECORD_LIMIT_BIG_S, _AS_LIMIT_BIG, _TASK_TIMEOUT_BIG_S); tests/g2/test_oversize_phase.py.
- C27-G2-14 (D011-20/20a): the oversize record took more than 4 h because each cell was canonicalised again and again. Fix: src/g2/canon_memo.py, an exact
  memo (str-only cache, cleared at 2M entries). Equivalence test: byte-identical keys on the oracle tables plus a 50 MB synthetic table
  (tests/g2/test_g214_*). The standalone record ran in 7142 s against a 2.5 h gate.
- C27-G2-15 (D011-21): a false timeout in the collector. With maxtasksperchild=1, a worker exits after sending a large result; the 5 s poll
  timed out mid-transfer and the dead-pid check fired. Fix: a bounded 300 s result grace that applies only when the worker pid is gone. The result is accepted
  only if the worker's own elapsed time is within the record wall; otherwise, or if no result arrives, it is a timeout. The live-worker task_timeout path is unchanged.
  Tests: tests/g2/test_g215_collector_grace.py. The selftest check "dead pid times out" is now bounded by grace+30 s and still requires a timeout.

## Consult-specific questions added
A1. Is the D011-19 phase-2 cap (one record class, unchanged code) an acceptable resource change, or a hidden wall raise?
A2. Is canon_memo exactly equivalent (key identity, eu flag, non-str values bypass)? Any input where memoisation changes a key?
A3. Can the D011-21 grace accept a result that should have been a timeout, or delay a STOP indefinitely? (Consider wall_deadline,
    werk_el index per module: det5 item[3], verify4 item[8].)
A4. Run 6 aggregates below: anything inconsistent?

## Run history (aggregates)
- Runs 2-5: FAIL (see audit/g2/g2v5_run{2,3,4,5}_result.json). Run 5's only STOP was the C27-G2-15 false timeout.
- Run 6 (run_20261027_164156; launched 16:41:56 CET): see audit/g2/g2v5_run6_result.json.
