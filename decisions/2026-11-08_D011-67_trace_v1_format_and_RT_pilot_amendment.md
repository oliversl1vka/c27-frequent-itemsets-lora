# D011-67: trace_v1 training-trace format, and the RT small-pilot amendment

Status: format DECIDED (owner); pilot amendment PRE-REGISTERED here, before any RT training or RT eval output exists.
Recorded: 2026-11-08 17:30 CET.

## 1. Authority and scope (G1)
- Owner chat t146u asked about answer-only training plus our own recomputation for validation. The agent recommended a
  pruned step-by-step trace with the same final structured JSON answer and a small pilot before S3. It recommended
  against a tool-augmented system.
- Owner chat **t147u (2026-11-08 17:08 CET): "approved and support just as you recommend please proceed"**.
- Scope of this approval (G1): (a) replace the training-side `<think>` content with trace_v1 for ONE new pilot arm (RT);
  (b) run one small pilot as pre-registered below. It does NOT cover: changing R0/S3/S5/S6, the frozen B*=32768 (D011-61),
  the DEV draw, the eval prompt, or the answer schema; any tool use at inference; any claim of reasoning ability.

## 2. Format: trace_v1 ("R-scratch-compact v1"), src/c27/trace_v1.py
- Content: for each itemset size k, the trace lists Apriori candidate generation (join, then prune by infrequent subset,
  with counts). Each evidence line has the form `<items joined by " && ">: <row ids> = <n> keep|drop`. Infrequent
  singletons and zero-support candidates are summarized as counts (compact variant). Each size ends with an `Lk:` line.
  The trace closes with `Total frequent itemsets: N.` The final answer after `</think>` is the unchanged structured JSON.
- Joiner " && " occurs in no TRAIN item (" + " occurred in 302 records). trace() refuses items containing the joiner or a newline.
- Decider (perplexity/pplx-decider-v1.2, audit/decision_model/pplxdec_20261108T1735_*):
  - compact variant: p .58, low confidence (adopted, because full max seq is 7306 vs 5400 and p99 is higher);
  - change separator: p .90;
  - match R0 4000x2 seed1: p .96.
- **Construction is gold-derived**: the trace is computed deterministically from the prompt table by the reference miner.
  It demonstrates a procedure, NOT evidence that a model reasons. No claim is made that steps improve accuracy.

## 3. Formal checks (TRAIN only; no DEV/TEST text read)
- Correctness: verify() recounts by brute force, independently of Apriori. It checks every evidence line (row ids, n,
  keep/drop, size equals its section), that the keep set per size equals the brute-force frequent set, the L-lines, the
  hidden-count summaries, and the candidate and pruned counts against an independent definition. It also checks the stop
  line, the total, and final == gold == brute. Tests: tests/trace (14), including 5 tamper-detection tests.
- All 52,123 TRAIN records: verify OK in both variants (audit/d050/trace/d67_train_trace_check.py; re-check with " && " below).
- Leakage: the think text is a function of the prompt table only (item names, row ids, counts). There is no file access
  beyond the TRAIN render, and no gold JSON in the think text (test).
- Token budget (Qwen tokenizer, compact): trace p50 372, p99 2478, max 3759 tokens; sequence max 5400 (R0 render 2931).
  Nothing exceeds the 24,576 training cap.
- Loss masking: unchanged train_real (assistant tokens only, no packing). The trace is trained on; the prompt is not.
- Train/eval prompt alignment: the user prompt is byte-identical to the G3-gated parent. The eval prompt is unchanged. G3
  `template_train_vs_inference` is re-run on the derived file.
- Gate binding: the derived render manifest has kind C27_TRAIN_RENDER_DERIVED_TRACE_V1, `derived_from_gate_parent: true`
  and the parent sha. It inherits gate_pass_sha256 only because prompt and gold are unchanged. It must have its OWN G3
  report (.g3.json, src/h1render/g3_check.py) and pass plan-G2 (case shas in the hashed TRAIN set, code/bundle shas).
  train_real refuses arm RT without this manifest kind and a G3 PASS for that exact file, and refuses this kind for any
  other arm.

## 4. Pilot amendment (pre-registered; owner-approved scope t147u)
- Arm RT: identical to R0 (LoRA r32/a32, lr 1e-4, 2 epochs, eff. batch 64k tokens, assistant-only loss), **seed 1 only**,
  the same 4000 cases R0-s1 trained on (train_real.select_examples with the parent sha, asserted). Only the `<think>`
  content differs. The example order differs because train_real re-ranks by the new file sha; this is logged in the
  manifest as a pilot-only confound.
- Size: 1 run. No seed 2/3, no HP search, no pick-best. The last checkpoint is the only one evaluated.
- Stopping: a single run to completion. Any refusal, NaN or OOM fails closed (no silent retry with altered settings;
  any rerun needs a new record). Only one fine-tune on GPU at a time. It starts only after the D011-65 contamination
  probe has finished and GPU2 is free.
- Eval: B*=32768, frozen section-14 193-case DEV draw, `--draw-index 0`, paired with R0_s1 and base (same seed), the same
  merged-serving path as D011-62.
- Pre-declared readouts (descriptive; the pilot cannot confirm anything):
  1. paired exact-all vs R0_s1 and vs base (counts, McNemar discordant pairs);
  2. trace adherence (fraction of outputs whose think text parses as trace_v1);
  3. truncation rate at 32768;
  4. median think tokens.
  "Promising" = RT exact-all > R0_s1 exact-all on the paired draw AND truncation <= 5%. That only licenses a proposal to
  the owner for a replicated RT arm. It does NOT change S3 or claim H1.
- R0, its negative results (exact-all about .171 vs base .642) and the source-heterogeneity disclosures stay as reported
  and are NOT relabelled. The "answer-shortcut" mechanism (D011-66) remains a HYPOTHESIS. RT outputs go to a new run dir;
  nothing overwrites R0/S3 artifacts.

## 5. Models used
- Sonnet 5.5 (formal review d067: REVISE, then fixes); composer-2.5 (construction); Decider v1.2.
- Routine Haiku 5.5 wrapper verified but not needed here.

## 6. Launch gating as implemented (appended 2026-11-08, before any RT training)
- Format PASS:
  - structural verify OK on all 52,123 TRAIN records;
  - derived render 324b8d8e… 4000/4000;
  - own G3 report PASS (max-seq 24576, stricter than the parent's 221184);
  - post-build read-back PASS (R0-s1 run_spec data_sha256 35117a0d… == parent);
  - plan-G2 PASS with the R0 launch env;
  - Sonnet d067 re-review b CLEAR.
- D011-65 probe: it outputs status OK/INCONCLUSIVE plus flagged groups, not PASS/FAIL. It is an analysis input. RT must use
  exactly R0-s1's data for pairing, so the probe outcome cannot change RT's data. Gate = the probe job ended cleanly
  (`probe rc=0`, status OK|INCONCLUSIVE, no probe process) and GPU2 <= 1500 MiB. That keeps one GPU job at a time.
  Waiter: audit/d050/trace/d67_rt_wait_launch.sh (max 6 h, no launch on any failure, refuses if an RT_s1 run exists).
- N5 launcher allowlist extended by exact path for 11 files not on the train path (Sonnet d067_n5: import claim verified;
  its one REVISE item was refuted by evidence, see note in the review file).
- Pilot confound (logged): R0-s1 trained on GPU1 (L40S, now foreign/off-limits), RT on GPU2 (L40S). The example order
  differs (new data sha). Step count to be reported next to R0-s1's.
