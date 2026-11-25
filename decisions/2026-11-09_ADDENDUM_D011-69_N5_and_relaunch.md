# Addendum (append-only), 2026-11-09 ~10:20 CET: D011-69 first launch attempt and N5 fix

- First orchestrator attempt (pid 283230) at 10:17:03 CET: launcher REFUSED with
  `files changed since receipt outside N5 allowlist: RUNLOG.md`. Exit before any training.
- No `R0M_s2_*` run directory was created. This is a launch-gate failure, not a training failure; the
  "no retry of failed training" rule does not apply. Fix then relaunch.
- N5 allowlist extended by exact path `RUNLOG.md$` (ops chronology log; not on train_real import surface).
  Sonnet d069_n5: CLEAR.
