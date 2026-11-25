# D011-73: S6 prerequisites (registered mix + trace_v1 intent) — synthetic source gap

Recorded 2026-11-10 ~09:15 CET. **No GPU launch. Does not touch the running S5 job.**

## 1. Authority
Owner **t159u / t160u** (2026-11-10 08:06 CET): finish the existing registered plan in order, keep the already-chosen trace_v1 format. D011-72 launched S5_s1 only and deferred S6 to its own pre-spec.

This document specifies S6 and records what is already registered versus what is missing. It does **not** invent a new mix, a token-matched control, extra seeds, or a new dataset policy. It does **not** treat the provisional `c27gen_pilot_train.jsonl` as the S6 TRAIN source.

## 2. Registered definition (plan text, not assumed)

PLAN_FINAL_v4:

- §4.6: “Training order (frozen at G0, model-blind): R0-s1 → R0-s2 → R0-s3 → S3 → S5 → S6.”
- §4.5: “Training samples are nested: S2 ⊂ R0 ⊂ S3, and **S6 = R0 with a fixed 20% swapped out for synthetic data** [O2-r2-C4].”
- §5 table: “S6 | 20% synthetic, **replacing** real examples at a fixed 4k.”
- Δ20 / sources table: “TEST-STRESS is generated with `c27gen-b`, and **S6 uses `c27gen`**.”

`hub/train_real.py` ARMS (unchanged):

`S6 = {n_examples: 4000, lr: 1e-4, synthetic_frac: 0.20, epochs: 2}`

Implementation already in `prepare_dataset` / `apply_s6_synthetic`:

- Select 4000 real rows from the **data file** with `select_examples(..., parent_sha)`.
- `n_rep = round(4000 * 0.20) = 800`.
- Choose 800 replacement slots with `_s6_replace_indices` (`c27-s6-slot:{data_sha}:{i}`).
- Fill them from `select_examples(synthetic_rows, 800, data_sha + ":synthetic")`.
- Requires env **`C27_SYNTHETIC_DATA`**; otherwise the trainer refuses. `launch_train_real.sh` does **not** currently export this variable.

One-factor vs R0 (registered): the 20% synthetic replacement only. Same n, lr, epochs as R0. Seed 1 only for the first S6 run — same first-pass rule as other S-arms in `validate_arm_seed` (seed must be 1 unless `--allow-extra-seed`); not a new seed policy.

## 3. Format continuation (intent, not yet built)

Same class as D011-70 (S3) and D011-72 (S5): keep trace_v1 on the **registered** S6 mix. The **SAP-A registered** contrast is S6 vs R0 in the original format; S6_s1 − RT_s1 as primary is the D011-70/72 owner-approved format-held precedent, not a new registration. The one factor in that contrast is the **mix** (800 fewer real rows and 800 synthetic rows), not “synthetic added.” RT_s1 is already trained and evaluated (D011-67). A future derived render would take the 3,200 kept real rows plus the 800 synthetic replacements, replace only `<think>`, and **require** its own G3 PASS, kind `C27_TRAIN_RENDER_DERIVED_TRACE_V1`, `arm_note=S6`. Selection and slotting must be computed from the **registered parent** data sha (original d50 TRAIN render), then the derived file consumed as final — otherwise `c27-s6-slot:{data_sha}` and the `:synthetic` draw would shift or apply twice. The 3,200 kept rows must be a byte-identical subset of the R0/RT 4k selection (assert before accepting a build). How `<think>` is produced for synthetic rows (c27gen has no real gold-trace to rewrite; `trace_v1` can still be mined from the synthetic table+gold, as in d67) must be stated in the pin/build decision. B\*=32768, draw 0, 193 DEV, no TEST. Secondaries: S6−R0 (mix+format), S6−base, D065 including vs base.

This derived file is **not** a new mix. It cannot be built until the 800 synthetic source rows are pinned.

## 4. Blocker: no pinned S6 synthetic TRAIN source

Checked 2026-11-10 ~09:05 CET, Hub + repo (evidence, not a new policy):

- `~/c27_data/train_render/` listed at 2026-11-10 ~09:04 CET via Hub `ls -la ~/c27_data/train_render/`: only `d50/` (original real TRAIN render), `d67_trace_v1/` (RT 4k), `d70_s3_trace_v1/` (S3 8k). **No S6 or c27gen TRAIN render.**
- No `C27_SYNTHETIC_DATA` pin in `launch_train_real.sh`, WORKSTATE, or a decision file.
- The only c27gen jsonl found is repo/pilot `data/c27gen_pilot_train.jsonl` (also under `~/c27_pilot/` and co2): **3,000** rows; each row’s `label` field is **“PROVISIONAL synthetic c27gen pilot data”** (file sha256 `afe17e0b5816f7c9beb063d3281be2b4570f4c0ae12278cb7628120907cfdfcb`). `src/c27/gen.py` lines 1 and 5 still head the generator **“DRAFT v0”** (“Rendering/answer format are DRAFTS until frozen at G1”).
- That provisional 3k file is **not** hereby adopted as S6 TRAIN. Doing so would be a new dataset decision, which this authority does not grant.

**S6 cannot be launched, and a trace_v1 S6 render cannot be honestly built, until a c27gen TRAIN source is identified or frozen under a reviewed decision.** Generating a new corpus in this step would invent the missing pin.

Lawful next actions (for formal review / later, **after S5 scores**, not now):

1. If a previously frozen c27gen TRAIN file exists that this search missed, use that pin (sha + G3) and only then build the derived trace_v1 render.
2. If none exists, a **separate** reviewed pin of a c27gen TRAIN set is required before S6. That pin must include generator version (G1 freeze status or an explicit reason it is not needed, plus `src/c27/gen.py` sha), seed, n, G3, path, and confirmation of instance/template disjointness from DEV and from `c27gen-b` TEST-STRESS. That is filling a registered-plan implementation gap, not a new star arm, but it is **not** done in this document and is **not** silently filled from the provisional 3k pilot file.

**Model-blindness:** pin parameters must **not** depend on S5 scores. The pin decision is CPU/paper and may be taken before S5 results are read; **no GPU or training-host work** (no c27gen generation on the S5 host, no S6 train/eval) until S5 has finished train, DEV eval, and `d72_score.py`.

## 5. Estimands (pre-specified for when data exists; not run)

- Primary (format held): S6_s1 − RT_s1. One factor = 20% synthetic replacement vs all-real 4k trace_v1.
- Secondary: S6_s1 − R0_s1 (mix + format); S6_s1 − base.
- D065 sensitivity on all three, including vs base.
- Registered kill vs R0 mean (PLAN_FINAL_v4 §5: “star arm > 2 SE below R0 after its first evaluation”), with the same D011-72 disclosures (format-confounded if R0 is scratch).
- No auto-license of TEST, extra seeds, or token-matched controls.

## 6. What this decision does *not* do

- No GPU job, no S6 trainer, no change to the pinned S5 run or co2 `64a9386`.
- No `arm_data_kind_ok` enablement of S6 yet (still refused for derived kinds, as intended until the render exists).
- No use of TEST, Day-22, or 249.
- H1-solve remains outstanding and still does not block star training (D011-38/50).

## 7. Relation to the running S5 slot

S5_s1 must finish train → DEV eval → registered `d72_score.py` before any S6 GPU work. This prerequisite write-up is CPU-only and independent of S5 outputs.


## 8. Formal review

- Haiku draft-check: `audit/consult/d073_s6_haiku_20261110.md` (NEEDS_EDITS; applied).
- Sonnet `d073_s6_sonnet_20261110` (claude-sonnet-5-5, high, one call): **APPROVE_WITH_CHANGES**, no pre-spec blockers. Applied: format-held primary labelled as D011-70/72 precedent; mix wording; full pilot sha; model-blind pin; generator-freeze and disjointness requirements; derived-render parent-sha / no double-swap / synthetic `<think>` semantics.
- Verdict on build/launch: **no** S6 data build (including derived trace_v1 or c27gen generation) and **no** S6 launch until a reviewed, outcome-blind synthetic TRAIN pin exists; even then no GPU work before S5 is scored. Read-only search for an existing frozen file remains allowed.
