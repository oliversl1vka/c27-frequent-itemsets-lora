# D011-72: Reopen training after D011-71 — finish registered plan; S5 with trace_v1

Recorded 2026-11-10 ~08:15 CET (Europe/Prague).

## 1. Authority (verbatim)

Owner messages **t159u** and **t160u**, **2026-11-10 08:06 CET**, supersede the Nov 9 training stop (D011-71 / t155s1378):

- t159u: "we have much more time and i didnt tell you to stop, the opposite we have 2 weeks and we can do a fine tune per day we have now tested that step by step is the best method, okay now lets keep it and go next doing the a b experiments with other parameters trying to figure out the best ones and beat the base model no?"
- t160u: "we have the plan and format upfront first lets finish those"

**Reading (bound by t160u):** finish the **existing registered trimmed-star plan** in its frozen order (this decision launches **S5 only**; S6 gets its own pre-spec/review when S5 is done), **retaining the already-chosen trace_v1 step-by-step format** for this arm. An original-scratch S5 vs R0 is not precluded by the registered matrix; it is not launched here because the owner asked to keep the format already in use. The owner's remark that step-by-step is “the best method” is **not** treated as a scientific finding. Do **not** invent a new optimization plan, a data-mix study, a second-seed detour, a token-matched control, or altered datasets.

## 2. D011-71 is historical, not cancelled

`decisions/2026-11-09_D011-71_stop_training_final_writeup.md` and `docs/C27_final_results_2026-11-09.md` (Page of the same date) remain the **closure snapshot** written when training was stopped on 9 Nov. They are **not** a completed registered plan. This amendment **reopens training**; it does not rewrite those documents' numbers or relabel prior negatives.

## 3. Verified registered plan (not assumed)

Frozen training order (PLAN_FINAL_v4 §4.6, model-blind at G0):

**R0-s1 → R0-s2 → R0-s3 → S3 → S5 → S6.**

Done: R0 × 3, S3_s1 (trace_v1, D011-70). **Last unfinished lawful slot = S5 seed 1.** S6 stays next after S5; it is not launched here.

Registered definitions (`hub/train_real.py` ARMS, matching plan §5 “Star recipe search”, one factor vs R0; epochs=2 by t119u):

| Arm | n_examples | lr | synthetic_frac | only factor vs R0 |
|---|---|---|---|---|
| R0 | 4000 | 1e-4 | 0 | reference |
| S3 | 8000 | 1e-4 | 0 | scale **+ trace_v1 format** (done; two factors vs R0, D011-70) |
| **S5** | **4000** | **2e-4** | **0** | **learning rate** |
| S6 | 4000 | 1e-4 | 0.20 | 20% synthetic replacing real, fixed 4k (not this run) |

S5 seed 1 only (no `--allow-extra-seed`). Default `batch_tokens` (64,000), same as RT/R0 — **not** R0M's 26,700. Same 4,000-row selection as RT / R0-s1.

## 4. Prospective format continuation (owner-approved by t159u/t160u)

S5 trains on the **existing** RT derived render, already G3 PASS, unchanged:

- Path: `~/c27_data/train_render/d67_trace_v1/train_render_trace_v1_R0s1sel.jsonl`
- sha256 `324b8d8e45ea99baf202035290355df2548785e897176e0c1c63087dca409f11` (manifest = G3 = file)
- kind `C27_TRAIN_RENDER_DERIVED_TRACE_V1`, n_rows=4000, `arm_note` is not S3, parent_data_sha256 present

No new dataset is built. `arm_data_kind_ok` is extended so S5 **must** use that kind (and must not use the S3 8k render or original scratch). **S6 is not enabled** in this guard.

This is the same class of owner-approved format deviation as D011-70 for S3, now applied to the next registered arm only.

## 5. Estimands (pre-specified; DEV only; B\*=32768 frozen)

Adapter seed 1 ↔ draw-index 0, frozen 193-case DEV draw. No TEST.

- **Primary (one-factor, format held):** S5_s1 − RT_s1. Same 4,000 cases, same trace_v1, same epochs/LoRA/batch; **only lr 2e-4 vs 1e-4.** Two-sided 95% cluster-bootstrap CI (SAP-A `contrast` code). This is an **owner-approved format-held contrast**, not the SAP-A registered star comparison (that compares a star arm with R0). It is a **descriptive single-seed** contrast; the CI covers case sampling only, not training-seed variance, so it cannot by itself be called “the lr effect.”
- **Secondary (combined format+lr):** S5_s1 − R0_s1 (same draw). Cannot support “lr alone.”
- **Secondary:** S5_s1 − base (draw 0).
- **D065 sensitivity (n=166):** all three contrasts, including vs base, on the same registered exclusion mask.
- **Registered kill (report, do not auto-retry):** star arm > 2 SE below R0 after first evaluation (plan §5: compare with the mean of R0's 3 seeds, SE² = SE²_case + (4/3)·σ²_train, σ_train := max(σ̂_train, 2 pp)). The scorer computes this with SE_case from the S5−R0_s1 95% CI half-width/1.96 and σ̂_train from R0 s1/s2/s3 exact-all on their own paired draws (0/1/2). Disclosed approximation: R0 seeds sit on different draws. The kill compares S5 (trace_v1) with R0 (original scratch), so it is **format+lr confounded**; a trip or non-trip is not attributable to lr. σ_train is printed as context, not a new threshold. Kill only flags; it never deletes outputs or triggers a retry.

No new “promising” threshold that auto-licenses S6 variants, extra seeds, token-matched controls, or TEST. S6 remains the next **registered** arm after S5 completes, unchanged.

**DEV adaptive-use disclosure:** the original plan said star DEV outputs would stay unscored until G4a so B\* could not be chosen with star results in view. **B\* is already frozen (D011-61).** Scoring R0/RT/R0M/S3 on this DEV draw is established practice (D011-63+). S5 is scored the same way. The choice to keep trace_v1 was itself made after those DEV scores, so results here are **not selection-clean**. Results remain **descriptive, DEV-only**.

## 6. Gates vs mechanically required personal signatures

**Routine plan continuation (this authority covers it):** record, review, push, and launch S5_s1 on GPU2.

**Process gate, not an Oliver signature:** one Sonnet formal review of this package (decision + `arm_data_kind_ok` + tests + orchestrator/scorer). **Launch only after that review passes** (CLEAR / APPROVE, or APPROVE_WITH_CHANGES with the changes applied). Haiku for routine draft-check only.

**Outstanding owner items that do *not* block S5 training:**

- **H1-solve** (15 DEV cases) — still outstanding. D011-38 §3 / D011-50 (t118u) superseded “no R0 before H1-solve and G4a.” Plan table: G4a “blocks TEST nothing yet.”
- **G4a** (SAP-A freeze / Oliver time) — B\* already frozen; does not block this training slot.
- Vault / TEST / score-test dispatches — still require Oliver’s own credentials; **TEST stays untouched.**
- Day-22 and 249 remain **held**.

## 7. Launch rules

- Existing Hub pipeline only (box + Hub; no Mac, no cloud agents, no new clone).
- GPU2 only, one fine-tune at a time; GPU0/1 foreign, untouched; never restart Hub; never retry a failed training.
- Orchestrator cloned from d70 (`st()` uses `${3:-}`); train → eval draw 0 at B\* → score.
- Rerun orchestrator only on eval/time blocks, not on training failure.
- Fast-forward push to `origin/research/day0` via the Hub Git route; no history rewrite.
- HF sandbox / offline only; no secret output.

## 8. Runtime (do not promise 3 h)

S5 uses the same 4,000-row trace render and default batch as RT, so optimizer steps should match RT (~104), not S3 (210). Observed RT walls (RUNLOG / D011-67/68 addenda): RT_s1 train 19:01:24→20:34:05 (~1 h 33 min), eval done 20:46:18 (~12 min); RT_s2 train 22:44:08→00:16:41 (~1 h 32 min), eval done 00:27:15 (~11 min). So roughly **1.5–1.75 h** to scores, not 3 h. lr may change step time only marginally; still unverified until it runs. S3 (~3 h train) is the wrong analogy. Allow an 8 h train bound and 12 h chain bound in the orchestrator. Report actual wall after the run.

## 9. Remaining registered queue (after this launch)

1. This slot: **S5_s1** (in progress once launched).
2. **S6_s1** — registered 20% synthetic replacing real at fixed 4k. A trace_v1 S6 render would be a **new derived dataset**, which is in tension with “no altered datasets”; raise that at D011-73 rather than assuming format continuation automatically covers it. Needs its own pre-spec, build checks, and formal review. Not started now.
3. Owner: **H1-solve**; G4a as applicable.
4. Later, only under already-registered rules: star selection / possible R\* confirmation seeds; **not** token-matched, **not** TEST, **not** Day-22/249.

Preserved: all existing datasets and R0/RT/R0M/S3 results.

## 10. Formal review and pinned bytes

- Haiku draft-check: `audit/consult/d072_s5_haiku_20261110.md` (NEEDS_EDITS; applied).
- Sonnet `d072_s5_sonnet_20261110` (claude-sonnet-5-5, high, one call): **APPROVE_WITH_CHANGES**, no blockers. Applied: scorer NameError fixed and keys checked against D70 output (`ci95.lo/hi`, `estimate`); estimand wording (owner-approved format-held, single-seed, case-sampling CI); kill rule format-confounded note; mkdir before lock; t160u ambiguity line; DEV not selection-clean; S6 tension flagged for D011-73.
- Deployed scripts are copied from the committed repo files; sha256:
  - `audit/d050/trace/d72_orchestrate.sh` `2d4457f1dbdcdd299f4e49ee4739146a4258a3841c4074a0da3b169bf46b6800`
  - `audit/d050/trace/d72_score.py` `773e0b37f86f31fe91c20ef111d1977ad4fa25f81c0ccfdaf5bb5b16f498762b`
- Tests: the 3 kind-guard tests pass. `test_run_spec_fields` and `test_dry_run_end_to_end` also fail at the pre-change HEAD (`REFUSE: train slot busy` from the box's peer-process check); environmental, not caused by this change.
- Pre-launch: no `S5_s1_*` run dir exists; launcher cap 44.0 GB is the value used by RT/S3.
