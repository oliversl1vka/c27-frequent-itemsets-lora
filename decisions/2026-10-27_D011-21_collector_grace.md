# D011-21 — C27-G2-15 collector false timeout: bounded result grace

Status: ADOPTED (Research ruling under Oliver's autonomy order, 2026-10-27 16:01 CET). It stays provisional until the Sonnet/Opus consensus (PENDING_QUOTA).

Cause (C27-G2-15): with maxtasksperchild=1 the worker exits after sending its result. _collect_async's 5 s ar.get poll can time out
while the parent is still receiving/unpickling a large result, and _pid_alive(pid)==False then fires on_timeout(). In run 5 this hit
H record d3acda413810 (its success callback did fire), giving a false STOP_hold_open_unread=1 (fail-closed).

Ruling:
- If the worker pid is gone, wait a bounded 300 s grace for its result.
- A result that arrives in the grace window is accepted ONLY if its own reported elapsed (item[3]) is within the record's wall
  (phase 1: _RECORD_LIMIT_S; phase 2: _RECORD_LIMIT_BIG_S). Otherwise it is still a timeout.
- No result within the grace means timeout (fail closed).
- The grace never extends a live worker's wall: the elapsed > task_timeout branch is unchanged and has no grace.
- Applies to g2_det5 and g2_verify4 collectors. No other changes; frozen split and walls unchanged. D011-12 monotone strictness is kept.
Tests: race (exited worker, large result in flight), late result over the wall means timeout, no result means timeout, plus the existing guard tests;
Hub selftest5 and the x-canary preflight before run 6.
