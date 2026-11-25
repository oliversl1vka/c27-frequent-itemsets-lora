# Addendum (append-only), 2026-11-08 19:10 CET: D011-65 probe result and D011-67 RT launch

## D011-65 contamination probe: result (job owned by the other session; verified directly on Hub)
- Ended 19:00:59 CET, `probe rc=0`.
- Raw output: audit/d050/qa/d65_result/D65_CONTAM.json (sha256 8406a972…fd460, identical to Hub
  ~/c27_ops/d65/D65_CONTAM.json); 459 groups.
- flag_rule:
  - status OK; active branches [gap] (exact-match branch inactive);
  - g* = 0.19007, negative-control gap 0.0052;
  - 86 flagged: DEV 52 (open 46, fdc 6), pilot 34 (open 18, dsld 8, fdc 8).
- Disposition under the registered D011-65 rule: "Flagged sources stay in the primary analysis (exclusion sensitivity
  later)." Nothing is dropped, redrawn or reweighted. The rule was specified post-freeze, is not SAP-A pre-registered,
  over-flags by design and has no multiplicity correction. The flags are a disclosure and a later sensitivity input, not
  evidence of memorisation per group.

## D011-67 RT pilot: launch (exactly one run)
- The waiter saw probe status OK and GPU2 868 MiB, and logged LAUNCH at 19:01:18. Launcher output: PLAN_G2 PASS, pid 248232.
- Run dir: ~/c27_runs/real/RT_s1_20261108_190124. GPU2 (GPU-25d67594…), co2 ee99302 pinned.
- Early training: step 3 at 19:04:40, loss 0.304, grad_norm 0.309, lr 1e-4.
- R0-s1 had 44 steps; RT's step count will be reported (RT examples are longer).
- Confounds as before: GPU1→GPU2 (both L40S), example order, step count.
- Eval: audit/d050/trace/d67_rt_ft_eval.sh, a byte-identical copy of the D011-62 orchestrator except adapter = RT_s1,
  k = 1 → `--draw-index 0`, and its own log. It runs after training ends ok, via d67_rt_after_train.sh (bounded 8 h,
  single-job lock). Scoring is SAP-A (D011-63), paired with R0_s1 and base on draw 0, using D011-67 §4 readouts.
