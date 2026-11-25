# D011-58 — base_eval: stop discarding per-item errors (2026-11-08 ~01:20 CET)
Bug (D011-54): run_eval kept exceptions in memory then replaced records with on-disk items, so errors vanished and summary showed n_errors 0.
Fix: ITEM_ERROR stdout line + append-only <out>/errors.jsonl (write guarded); summary adds n_expected, n_missing (authoritative), run_errors (this invocation); rc 3 if any missing. Raw item format, seeds, skip/resume, atomic writes unchanged; retries remain failure-only.
Tests: new test_item_errors_not_discarded FAILS on old code (rc 0 ≠ 3), PASSES on fix; suite 12/12 pass.
Formal review: Sonnet 5.5 (claude_sonnet.sh) verdict CLEAR, 3 low + 1 info; applied: guarded write, dedicated counter. Deferred (documented): naming of n_errors vs n_missing; capsys/main-rc test.
NOT deployed to Hub co2 (no eval is pending; P1 outputs untouched; deploy with sha check before the next eval). Callers must treat rc 3 as "needs resume".
