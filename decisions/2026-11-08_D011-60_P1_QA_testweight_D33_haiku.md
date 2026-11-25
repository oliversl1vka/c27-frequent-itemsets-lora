# D011-60 — P1 answer QA, TEST-weight secondary, D-33 re-projection, routine-model tooling (2026-11-08, written 15:08 CET)
## 1. Answer-completeness QA (closes Sonnet d059 low #2) — audit/d050/qa/d60_answer_completeness.py, d60.out
Schema-only; primary scoring/denominator unchanged. 392 records × 5 budgets: answer key missing 0, non-string 0, blank 0, case/draw mismatch 0 → **PASS**, infra failures 0.
Unparseable non-blank answers (model behaviour, scored 0 under the registered primary, as always): 8k 20 / 16k 21 / 32k 10 / 64k 13 / 128k 17. Parsed counts reproduce base_eval's own parse_ok rates exactly (.949/.946/.974/.967/.957) — independent cross-check.
## 2. TEST-source-weighted secondary — audit/d050/qa/d61_testweight_secondary.py, d61.out
Lawful weights: registered plan target TEST source shares (D009 PW-4: dsld .30 / fdc .30 / open .40); no TEST data read. Conservative spec stated in-script (stratified analytic and within-source bootstrap SE, max; same walk/floor/ties/cap).
Result: **32768**; sensitivity with D008 realised T composition (185/227/156): **32768**. Secondary only. Full cell weights (source × surface × gold bin + zero cell, PLAN L298) remain an open SAP-A field: they depend on the TEST quotas set at materialisation.
## 3. D-33 post-P1 re-projection (supersedes the stale Nov 5 "≤30 d" in D033) — model-blind
Inputs: Day 0 ≈ 2026-10-25; today t≈14; G4a planned t=3 (≈11 d slip); R0×3 trained (≈2.8 d of the 6.6 d floor); B* cand. 32768, cap-hit 2.0 %; P1 throughput ≈29/h (plan class ≈26/h); GPUs actually available: **GPU2 only** (GPU0/1 foreign, persistent).
Projection (plan arithmetic, elapsed counted): trimmed star G7 ≈ **34 d**; no-star ≈ **30.5 d**, both on 2 GPUs. With 1 GPU actually available both are longer still. Remaining-only basis: ≈20 d / ≈16.5 d.
Decider (pplx-decider-v1.2-20261016; audit/decision_model/pplxdec_20261108T1520_*): basis = elapsed+remaining on actual GPUs p=.99; disposition **keep trimmed star + escalate D-4 to Oliver** p=.93 (drop_to_no_star .06). Research concurs: D-33's "before any star training starts" precondition is no longer clean (R0 done); no-star also exceeds ~30 d, so PLAN L670 sends it to Oliver (D-4: more GPUs / accept longer timeline). No arm cancelled.
## 4. Independent re-implementation (D011-59) re-verified
or_response model field openai/gpt-5.6-sol, finish stop; impl_B.py has no import of implementation A; input sha matches the per-case table; local re-execution reproduces results_B.json byte-identically; every B* (primary, excl-33, dsld/fdc/open) equals implementation A. Plan §6 criterion (agreement) met for B*.
## 5. base_eval fix deployment readiness
Box: 12/12 tests pass. Hub co2 is still at 622e80b (old code). Deploy only with a sha check immediately before the next eval; no eval is pending (FT eval held).
## 6. Routine model (Oliver t139u)
~/.claude/settings.json pins every alias to Sonnet (availableModels=[sonnet]), so `--model claude-haiku-5-5` was silently served by Sonnet (verified via modelUsage). New wrapper /workspace/c27_ops_box/claude_haiku.sh with a Haiku-only settings override; it checks modelUsage and refuses (exit 4) on substitution. Test: modelUsage=[claude-haiku-5-5]. Formal reviews stay on claude_sonnet.sh / Opus / other family.
