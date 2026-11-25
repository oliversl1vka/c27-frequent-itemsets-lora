# D011-56 — Watcher hang incident, tested monitoring fix, GPU2 release (2026-11-08 ~00:55 CET)
## Timeline (CET)
- 17:28:33 resume1 launched (D011-54). 17:30:46 box watcher (watch_d54.sh: 30 x [hubctl run; sleep 600]) started; first poll logged 17:30 "raw=386 run=1 errs=0".
- ~17:40 second poll entered `hubctl.py run` and never returned; no further lines ever written (terminal file shows exactly one line).
- 17:50–19:28:11 all 6 missing case-draws written; resume exited (SUMMARY 392/392). No one notified.
- 00:46 manual check found completion; 00:47 watcher killed (exit 143 after 26,176 s). Idle gap 19:28→00:46 ≈ 5 h 18 min.
## Root cause
1. No whole-operation deadline: watcher called hubctl without an outer `timeout`. hubctl.run has a 1 s per-recv timeout inside a time-bounded drain, but the terminal POST, websocket handshake/TLS, and the `finally` DELETE are outside that bound; one of them blocked indefinitely. Which one is NOT determinable post hoc (no stack captured; process killed) — stated, not guessed.
2. Silent failure: hubctl.run exited 0 even on its own TIMEOUT (test A: `sleep 20` with timeout 5 → rc 0), so callers cannot detect failure.
3. Design: in-session sleeping loop, no durable state file, no liveness heartbeat, no fallback/escalation; completion depended on the loop surviving.
## Fix (tested)
- hub/hubctl.py: exit 3 when its marker is not seen.
- ops/status/hub_status.py (Hub ~/c27_ops/status/hub_status.py): single-shot read-only status → ~/c27_ops/status/STATUS.json (P1 count/last write, eval workers, vLLM, GPU, p1_state). No scores.
- ops/status/c27_status_check.sh: single-shot box check, `timeout -k 10 150` outer deadline, no loop/sleep; atomic /workspace/c27_ops_box/status/LAST.json + history.jsonl; exit 0 ok / 2 fail.
Tests: normal → check_ok true, p1_state COMPLETE (after fixing a pgrep self-match that falsely reported RUNNING); injected remote hang (sleep 300, deadline 20) → rc 124 at 20 s, deadline_exceeded; Hub error (missing script) → check_ok false, exit 2; local `timeout 5 sleep 100` → rc 124 at 5 s.
Durable wake must come from the parent's server-side routine; nothing here polls.
## Resource
Our idle vLLM (pid 157949, :8131, GPU2) stopped by SIGTERM per precedent (RUNLOG 2026-10-29; d50_r0_s2); ownership + port verified first; GPU2 42.5 GiB → 868 MiB. Foreign processes untouched. Hub server untouched.
