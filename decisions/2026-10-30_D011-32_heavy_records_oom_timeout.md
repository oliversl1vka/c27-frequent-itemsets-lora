# D011-32 — heavy prescan blockers: taxi OOM, cba6 timeout (Research under Oliver's standing order, 2026-10-30 15:20 CET)

Ruling (verbatim intent):
0. Let the running verify4 prescan phase finish and record it; let the D011-31 chain write its STOP. Kill nothing.
1. From aggregates only: side of 1e6117aa1802 (taxi) and cba6cf72b7a5, and how runs 9-11 handled them. Run 13 must cover them exactly as the prescan rule requires.
2. Taxi OOM: run oversize records alone (big pool 1) with a higher det5/verify4 RLIMIT_AS for oversize records only (~384 GiB); the
   25% host floor (246 GiB available) stays enforced by the watchdog; nothing else of ours runs concurrently. If a cheap
   streaming/leaner reader path is obvious, take it instead (Composer + tests, both engines kept independent).
3. cba6 timeout: short profile only. Fix a clear hotspot; otherwise oversize records run alone get an 8 h per-record wall
   (logged as a limit change); every other record keeps 14,400 s. Determinism requirements unchanged.
4. Re-prescan both engines on just these records (+ b119 if the wall logic changed) via the chain, config pointed at the new prescan.
5. Fallback only if still infeasible after one fixed attempt: TRAIN record dropped from training; HOLD record excluded from the
   held-out set entirely with its count disclosed — only with the one Sonnet consult agreeing (folded into the existing re-review package).

## Step 1 result (aggregates only)
- Both records are HOLD (side H) in the s27c prescan; b119fbb6c9e9 and 9b8f43f7eb96 are also H; 25af8f577fc6 and c720f203fc6a are T.
- Runs 9, 10, 11 (old live code, pre-s27c): both were PROCESSED in det5 (not deferred), status ok, one reader group each:
  w2 exc:Error, tbl exc:ValueError, fb ok (sole key source), tol skipped. keys_h taxi dc2873b39cec846b, cba6 e6016af42a492ade
  (identical across runs 9/10/11). cba6 took 1,091.9 s in run 11 ("slow" line, 175,240 rows); taxi was not slow-logged.
  Neither was oversize under the old rule (run 11 phase 2 had only b119fbb6c9e9).
- verify4 never ran on them in runs 9-11 (each runner stopped after det5 exit 1: "G2V5_FAIL no filter").
- So the s27c reader fixes (w2/tbl now applicable, D011-27 "fb-only is never the sole HOLD key source") are what turned these
  into heavy records; run 13 must key them via the s27c readers in both engines, as the prescan requires.

## Step 3 result — cba6 profile (short, 900 s, py-spy 20 Hz, det5 stage code, run alone besides the verify4 prescan)
- 18,051 samples; 99.5% in read_open -> _read_path_readers -> _on_hr -> _ingest_hr (keying of read tables), not in file parsing.
- Self time is spread over per-cell normalisation: re.sub 6.5%, canon_memo.g 6.3%, cnorm5 lines ~13%, _num lines ~11%,
  det4 cnorm/_num ~8%; inclusive: union_tablekeys 34.9%, _key_rows_chunked 47%, _tablekeys_v5 16.6%, v4 tablekeys 13%.
- No single clear hotspot (largest self frame 6.5%): the cost is per-cell canonicalisation repeated for the v4, v5 and eu key
  variants over more tables now that w2/tbl are applicable. Optimising it would touch key semantics -> not "clear hotspot".
- => Limit change (logged): oversize records, run alone (phase-2 pool 1, both engines), get an 8 h per-record wall
  (_RECORD_LIMIT_BIG_S 4 h -> 8 h); every non-oversize record keeps its limits (phase 1: 2,700 s record limit, unchanged), and the
  chain's prescan wall check for these oversize records becomes < 28,800 s. b119fbb6c9e9 re-prescanned too (wall logic changed).
- Step 2 (taxi): no cheap streaming path — both engines materialise whole tables as row lists before keying; streaming would be
  a reader refactor in both engines. => _AS_LIMIT_BIG 256 -> 384 GiB, oversize-only, phase-2 pool 1, nothing of ours concurrent.
Evidence: evidence/g2/prof_cba6_det5_20261030_1522.txt (function/line aggregates only).

## Steps 2-4 implementation
- Engines (Composer 2.5 build, reviewed; the Composer process was terminated at ~300 s, rc 143, after writing the diff and the
  test file; I reviewed the diff and ran the tests): both g2_det5 and g2_verify4 independently: _RECORD_LIMIT_BIG_S 8 h,
  _AS_LIMIT_BIG 384 GiB, phase-2 pool 1 (PHASE2_WORKERS / _V_PHASE2_POOL), phase-2 collection cap
  _phase2_wall_cap_s(n) = max(8 h, n x (task timeout + 300 s grace)) via a new wall_cap_s kwarg (phase 1 unchanged);
  g2_prescan big pool 1. No keying/reading/ordering change. tests/g2/test_d011_32_limits.py.
- Chain (same script, new config ops/chain32_config.json, state ~/c27_ops/chain32): pre_wait for the old s27c prescan
  (PRESCAN_DONE + no process) and the old D011-31 chain (STOP.json + process gone); then it launches hub/prescan_heavy32.sh
  (taxi, cba6, b119; det5 then verify4; one record at a time; watchdog kills it below 255 GiB available); strict check with
  wall < 28,800 s (all three are oversize); deploy (engines from ~/c27_ops/g2_stage32); then SERIAL mode: run 13 -> x-canary
  -> seed-1 det5 rerun -> verify4 seed-repeat, each alone (D011-32 "nothing else of ours concurrently"; this replaces D011-31's
  run13 || seed1 concurrency because two oversize phases at 384 GiB each could breach the 25% floor), each with a 255 GiB watchdog.

## Superseded status (D011-36, 2026-11-01)
The failed-record list above is historical. Final state: only 1e6117aa1802 (taxi, uci:339) failed and is excluded under D011-34.
cba6cf72b7a5 and b119fbb6c9e9 passed both engines in the s33 prescan (status ok, rc_short 0, reader_fail 0, zip_tabular_unread 0; nsum
7,062,607 and 13,399,996, equal across engines) and are keyed in run 13. See audit/g2/run13/g2_consensus_package.md §3d.
