# D003 — P-stack and family-build decisions (2026-10-25)
Decided by Research under Oliver's 2026-10-25 standing order.

- R-2 (resubmission): bit-exact continuation of a resubmitted partial trace is not available on vLLM 0.32.0 + Qwen3.5-9B (bf16 or fp32 SSM state). Every reasoning-budget rung is generated from the original prompt as an independent greedy run; no nested-continuation reuse. Cost: more GPU-hours per rung (c(L) from P0: 0.715 GPU-h / 1M output tokens).
- P3-1: training throughput at 4096 is unaffected by vLLM on another GPU (1576 vs 1581 tok/s). Training on GPU0 while serving on GPU2 is allowed; long-context (>=16k) training steps should not overlap with heavy serving until re-measured (24,576 probe was 43% slower, n=1).
- FAM-2 (giant component, dsld_fdc_a): the largest component holds 506,513 of 670,238 records (75.6%); 7 components flagged giant. Per FAMILY_BUILD_SPEC_v0 giants go TRAIN-only. Fail-closed: no split is built until dsld_fdc_v is compared and the E_BRAND / E_GS1 chaining is reviewed (likely over-merging through shared brand/GS1 company prefixes). Conservative direction kept: over-merging never causes leakage, it only shrinks the eval pool.
- FAM-3: open_l and open_b were built from different acquisition sets (raw: 311 tables; raw_b: 666 data files). The comparison is restricted to the record_id intersection.
- OPS-1: at 01:28 a second open_b build was launched by mistake while the first was running; it was killed within one minute (ours). The original continues. Recovery check added to RUNLOG: always `pgrep -af <impl>.build` before launching.
