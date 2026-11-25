# D011-66 — G1-eval scratchpad format: no freeze record; lock the in-use stand-in (2026-11-08 17:03 CET)

Authority: D011-64 Research flag (confirm G1-eval status before any S3 GPU spend); Oliver's standing C27 continuation order (t145u, 2026-11-08 15:09 Europe/Prague); campaign default "simplest and safest" on forks (log it; do not ask unless a personal signature is mechanically required). Technical check, not an owner decision. No Decider consult: the conservative option is unique.

## Search (what was checked)

| Source | Finding |
|---|---|
| PLAN_FINAL_v4.md L931–937 (human-gate table) | **G1-eval** is an Oliver gate. Contents: "evaluator sha; canaries; scratchpad format". Blocks: DEV scoring [O4-r2-C2]. |
| PLAN_FINAL_v4.md L609 (§4.4 Traces) | The scratchpad format is "R-scratch-compact", an Apriori-pruned trace frozen at G1, hard cap 24,576 tokens. |
| spec/TASK_SPEC_G1a_v1.md L5 | G1a freeze explicitly **does not** include "the R-scratch-compact trace format (frozen at G1)"; that was tracked as G1a-eval, needed before DEV scoring, not before families. |
| decisions/2026-10-25_D002_pstack_agents_g1a.md (G1a-data row) | D-17 scripts and the R-scratch-compact format are **not** frozen at G1a (G1a-eval, before DEV scoring). |
| decisions/2026-10-30_D011-33_budget_scheduler.md | Recalls that G1-eval blocks DEV scoring. Does not freeze a format. |
| decisions/2026-11-08_D011-64_R0_drop_pipeline_audit.md | Same negative search; flagged this ruling before S3. |
| `git log --all --grep='G1-eval\|scratchpad\|R-scratch'` | Only 7a79582 (D011-64) mentions it, as unset. |
| src/c27/gen.py L131–160 | `scratch()` is labelled **"draft compact Apriori scratchpad (stand-in for R-scratch-compact, frozen at G1)"**. It lists surviving frequent itemsets `Lk` with supports. `to_chat` / `train_render.build_messages` emit `<think>\n{scratch(case)}\n</think>\n\n{gold}`. |
| TRAIN render / G3 / R0 | The stand-in is what G3 checked and what R0 was trained on (max_len 2537). DEV scoring already ran (D011-63). |

No file in `decisions/` or `spec/` records a later freeze of the scratchpad format. G1-eval as a named Oliver gate was not executed for this item.

## Decision (conservative)

1. **Cite the gap.** There is no G1-eval freeze record for the scratchpad format. D002 and TASK_SPEC_G1a said it was not frozen at G1a and was deferred. That follow-up freeze did not happen.
2. **Do not invent a new format.** Writing a "true" R-scratch-compact (candidate enumeration, per-row counting, etc.), re-rendering TRAIN, and retraining R0 would be a plan amendment, would break comparability with the finished R0 adapters, and would need Oliver's sign-off. That is the opposite of simplest-and-safest.
3. **Lock what is already in use.** The operational training scratchpad for the rest of the trimmed star (S3, S5, S6) is the already-used `c27.gen.scratch()` stand-in, via the already-frozen TRAIN render (`~/c27_data/train_render/d50/train_render.jsonl`). No render rewrite. No split change. No second concurrent fine-tune.
4. **This does not back-fill Oliver's G1-eval signature.** It does not claim the stand-in *is* R-scratch-compact. It records that the campaign already trained and scored DEV with this stand-in, and that changing it now is the action that would need an owner signature.
5. **Process finding (tell Oliver).** DEV scoring (D011-63) ran without a recorded G1-eval format freeze. Combined with D011-64: the stand-in is essentially the answer in another format, which is why R0 dropped about 48 pp and thought for a median of ~100 tokens. S3 (8k examples of the same render) is likely to show the same behaviour. That is a property of the registered training design, not a reason to idle the star or to change the format mid-campaign.
6. **S3 gate from D011-64:** this ruling discharges it. S3 may start only when its other registered gates allow (one fine-tune; do not take a GPU that has foreign work; contamination probe is the next GPU job and uses GPU2 first; no TEST; no HF writes).

## What was not decided

- Whether a future plan amendment should replace the stand-in with a fuller Apriori trace (owner / plan-amendment only).
- Cancelling S3 or the trimmed star because R0 was weak (D011-61: keep trimmed star; no arm cancelled; kill-criteria fallback is separate and was not triggered as a coded halt).
