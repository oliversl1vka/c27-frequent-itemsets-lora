# D011-64 — R0 DEV drop pipeline-defect audit: NO DEFECT (2026-11-08 ~16:45 CET)
Authority: D011-63 follow-up (pipeline audit before the contamination probe and S3); Oliver's standing C27 continuation authorisation (t145u).
Spec + findings: `audit/d050/qa/D011-64_R0_drop_pipeline_audit.md`. Evidence: `audit/d050/evidence/d64/`.

## Decision
- No pipeline defect. Adapters are distinct and loaded. The served merged model reproduces the training loss on its own TRAIN rows (0.0281 vs 0.0258 NLL/token). Prompts are byte-identical to the training template. The junction variant changes nothing. One parser serves both arms. Failures are content errors in a ~100-token trace.
- The R0 −48 pp DEV result (D011-63) stands as a **genuine** result. Original outputs and scores are unchanged. No fix, no corrected re-run.
- Next registered step: the contamination probe (one job on a free GPU).
- **Research flag before S3:** the training trace is the `c27.gen.scratch()` "draft stand-in for R-scratch-compact". No G1-eval scratchpad-format freeze record was found in `decisions/`/`spec/`. Confirm the G1-eval status before the S3 GPU spend; S3 uses the same render.

## Scope kept
DEV only (plus R0's own TRAIN rows for the in-distribution NLL/trace check); no TEST. GPU2 diagnostics only (merged R0-s1, port 8133, each vLLM stopped). GPU0/1 not touched. No Hub restart. FT eval orchestrator not restarted. No HF writes.
