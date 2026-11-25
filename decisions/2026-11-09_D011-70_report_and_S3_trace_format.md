# D011-70: interim results report + S3 with trace_v1 (owner t149s1343)

Recorded 2026-11-09 ~12:00 CET. **Pre-registered before any S3 training.**

## 1. Authority (verbatim, as relayed)
Owner widget **t149s1343, 2026-11-09 11:50 CET (Europe/Prague)**:
"Write the results report now, then continue the plan with S3 using the step-by-step format."
- Part 1: interim report (docs/C27_interim_results_2026-11-09.md + Page).
- Part 2: run registered S3, but with the RT step-by-step (trace_v1) format instead of the original R0 scratch stand-in.
- Not authorized: token-matched control; TEST; cancelling R0 negatives; auto-expanding to S5/S6 format changes.

## 2. Report
- Markdown: docs/C27_interim_results_2026-11-09.md (Haiku REVISE items applied).
- Page: canvas_id 1b18a9c7-0d92-4259-a8a6-6763b45f26ba.
- Includes D-33 re-projection: ~15 d used of ~30; 1 GPU; still >30 d; D-4 remains escalated.

## 3. Registered S3 (unchanged except format)
From hub/train_real.py ARMS and D011-50/t119u:
- **n_examples = 8000**, lr 1e-4, synthetic_frac 0, **epochs = 2**, LoRA r32/α32, assistant-only loss, EFFECTIVE_BATCH_TOKENS 64000 (default packing).
- **Seed 1 only** (validate_arm_seed).
- **Two factors vs R0:** (1) format = trace_v1 instead of scratch; (2) scale = 8k vs 4k. Not a pure one-factor scale test. Same lr/epochs/LoRA otherwise.
- Eval: B*=32768, frozen 193 DEV, `--draw-index 0`, paired with R0_s1, RT_s1, base_d0.
- Last checkpoint only; fail-closed on training failure; no pick-best; GPU2 only.

## 4. Prospective deviation (owner-approved): think format = trace_v1
- Original star plan / D011-66 locked S3 to the frozen d50 render (`c27.gen.scratch()` stand-in).
- **Deviation:** S3 trains on a **derived** render: same 8000 cases selected by `select_examples(parent, 8000, parent_sha)`, user prompt and gold unchanged, `<think>` replaced by compact trace_v1 (" && " joiner), verified by trace_v1.verify + G3 + plan-G2.
- Manifest kind: `C27_TRAIN_RENDER_DERIVED_TRACE_V1` with `arm_note: S3`, parent_data_sha256, derived_from_gate_parent.
- train_real: arm S3 **requires** that derived kind + G3 PASS (same guard pattern as RT); other non-RT arms still refuse that kind unless listed.
- R0 negatives and RT/R0M results are preserved (new run dir only).

## 5. Estimands (DEV, descriptive; unchanged D011-63 extract + contrast)
- **Co-primary A (combined format+scale):** S3_s1 − R0_s1 (draw 0). One-sided H: S3 > R0. Tests the *combined* change; cannot support "more examples help" alone.
- **Co-primary B (scale, format held):** S3_s1 − RT_s1 (same trace_v1, 8k vs 4k). Isolates scale if RT's 4k is the first 4000 of the same sha-order (asserted at build). Identity: (S3−R0) = (RT−R0) + (S3−RT) with RT−R0 already observed.
- **Secondary:** S3_s1 − base_d0.
- Report exact-all means, 95% CIs, discordant counts, generation stats, step count, token totals.
- Sensitivity: D011-65 exclusion (primary keeps all 193). CIs are case-bootstrap only (one training seed).
- No new “promising” threshold that auto-licenses S5/S6 or TEST.

## 6. Stop / resume
- One fine-tune at a time; never touch GPU0/1; no Hub restart; no TEST; Day-22/249 held; HF sandbox.
- Training failure: stop, no retry. Eval/time block: rerun orchestrator (resumable).
- Chain bound 12 h; train wait 8 h.

## 7. Disclosed confounds
- S3 will have more optimizer steps than R0 (8k longer traces); not step-matched to R0 or RT.
- Example order differs (new data sha). GPU2 (R0_s1 was GPU1).
- Format change is post-R0 / post-RT evidence (prospective for S3 only; disclosed).

## 8. Sonnet d070 REVISE (applied before launch)
- Relabelled estimands (two-factor vs R0; S3−RT as scale). Overlap RT⊂S3 asserted. arm_data_kind_ok checks file sha and n_rows. G3 already PASS on 8000-row file (max-seq 24576).
