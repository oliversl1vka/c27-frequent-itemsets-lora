# D011-76: Exploratory post-plan A/B series; first arm E1 (S6 mix + lr 2e-4)

Recorded 2026-11-10 ~13:36 CET. **Exploratory / post-plan. Outcome-aware.** This is not a star arm, not formal R* selection, and not a continuation of the trimmed-star training order (that order finished when S6 scored).

## 0. Authority

At 13:30 CET on 10 Nov 2026 Oliver answered the next-step widget: **"Start new A/B experiments to try to beat the base model."** That is explicit authorization for a new post-plan exploratory A/B fine-tune series. It supersedes the recommended write-up-only default in the S6 result report, and it does **not** do formal R* selection or DEV2 confirmation.

t159u had mentioned later A/B work to try to beat base; t160u required finishing the registered plan and format first. That plan (R0×3 → S3 → S5 → S6, trace_v1) is now finished and scored. This document opens a **new** labelled exploratory series under the 13:30 authorization.

## 1. Series rules

- **Baseline** = the scored S6 config: trace_v1, pinned 20% c27gen mix (mix sha `516aea3d…`), lr 1e-4, n=4000, 2 epochs, LoRA r=32, default 64k batch tokens, seed 1.
- **Change exactly one factor per arm.** No stacked untested changes in a single arm.
- One GPU2 job at a time (foreign GPUs are not used). About one fine-tune per day, or faster if GPU2 time allows, still one at a time.
- Same DEV 193 × draw 0, B*=32768. Paired comparison vs **S6_s1** (primary, the one-factor contrast) **plus vs base** (secondary). D065 sensitivity on both. CIs are case-sampling only, single seed pair, not training-seed variance.
- **No TEST.** No Hugging Face access outside the sandbox (`HF_HUB_OFFLINE=1`, existing local Qwen snapshot only). Day-22 and 249 remain held.
- Results are **descriptive and DEV-only**. The series is **outcome-aware**: later arms may be scheduled with earlier DEV scores in view. That is disclosed here and is not selection-clean in the SAP-A star sense. No “promising” threshold auto-licenses extra seeds, TEST, or informal R* declaration. The series reuses the same DEV 193 × draw 0 across arms with no multiplicity adjustment; a “beats base” claim would need fresh confirmation data, not further reads of this DEV draw.
- Never retry failed training. Never launch a duplicate of a live or already-ended-ok run. Fail-closed on pin mismatch.
- Formal star-selection / DEV2 confirmation is **not** started by this package.
- The 13:30 widget answer is the series authorization, including the first exploratory fine-tune. This package does not invent a second per-launch personal sign-off, and it does not skip one if Oliver later requires it. Launch still waits for formal review, FF push, GPU2 idle, and the orch gates below.


## 2. First arm, and why

**E1** = S6 mix held, **lr 2e-4** (vs S6’s 1e-4). Everything else matches S6: same parent `--data`, same D074 pool/mix pins, same `--max_len 24576`, 4k, 2 epochs, seed 1, trace_v1 rewrite in the existing S6 hook.

Why this is the first arm (plain words):

- The gap to close is large: S6 is 92/193 = 0.4767, base is 124/193 = 0.6425, about **16.6 points**.
- E1 is chosen for **readiness and one-factor cleanliness**, not because it has the strongest prior. It reuses the already-validated S6 mix pin, changes only lr, and needs no new dataset or pin review. That is why it can launch in this package.
- On evidence alone, scale has the stronger precedent: S3 (8k, no synth) reached 0.487 vs RT 0.389. That is why **E2 (8k, S6 mix)** is first in the later queue, but E2 cannot launch until a new 8k mix is pinned and reviewed.
- Learning rate is a previously tried lever: S5 (lr 2e-4, no synth) was +4.1 pp vs RT (lr 1e-4, no synth), but that 95% CI included 0, so the gain is uncertain. E1 asks whether the same lr change stacks on the S6 mix. A stacked “S5 gain plus S6 gain” arithmetic (~0.52) would still leave a double-digit gap to base, and is only a prior, not a result.
- E4 (more epochs) and E5 (LoRA rank) also need no new mix; they are later in the queue because they have weaker or no campaign evidence, and E4 has a real overfitting risk (S6 ended at loss ≈0.006).

This is a genuine one-factor arm, but the **choice to start here is outcome-aware** (made after S5, S3, and S6 scores). It is not a hidden second S5, and it is not claimed to be token-matched or to close the base gap by itself.

No model-decider call was used: E1 is the first arm that is both one-factor and immediately launchable from the existing pin, not the unique strongest scientific bet.

## 3. Ordered queue (not launched in this package)

These are draft next arms, each still one factor vs the S6 baseline unless a later reviewed amendment says otherwise. None is built or launched here. The queue may be revised after E1 scores, with disclosure.

1. **E2 — more data (8k), otherwise S6 baseline** (20% synth, lr 1e-4, 2 epochs). Strongest remaining precedent: S3 (8k, no synth) reached 0.487 vs RT 0.389. Needs a new 8k mix pin and review before launch.
2. **E3 — higher synthetic share (40%) at fixed 4k**, otherwise S6 baseline. Tests whether more c27gen helps or dilutes real coverage. Needs a new 4k mix pin. More speculative than E2.
3. **E4 — 4 epochs, otherwise S6 baseline** (same 4k mix, lr 1e-4). Easy later launch (no new mix), but overfitting risk given S6’s final loss ≈0.006, so it sits after the data/mix levers.
4. **E5 — LoRA rank 64** (vs 32), otherwise S6 baseline. Untested capacity lever; last in this short queue.

## 4. Pins, length disclosure, ancestry

Same D074 pins as S6 (unchanged; not chosen from DEV):

| Pin | Value |
|---|---|
| `--data` (parent) | `~/c27_data/train_render/d50/train_render.jsonl` sha `35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db` |
| `C27_SYNTHETIC_DATA` (pool) | `~/c27_data/train_render/d74_s6_c27gen/s6_c27gen_pool.jsonl` sha `f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8` |
| `C27_S6_MIX_SHA256` (mix) | `516aea3dd5a1284c499fc0ea13b7d4e7cbc859680df1ad8f9d77b785d6c82c5b` |
| `--max_len` | 24576 (G3 cap; refuse if any row would drop) |
| `hub/train_real.py` (this package) | sha256 `5cd9337ec4c07efcded3710d3aac62095a776e314c17faa757dc23c20d64bb08` |
| GPU | GPU2 only, uuid `GPU-25d67594-bd8b-e300-d3e1-2f603942aad9` |
| Ancestry base | `10933023dee24e2c87b76d9514bb806aa14b528c` (S6 scores recorded; descendant of the S6 launch pin `66b9df1`) |

**Length composition (already measured 10:49 CET, same mix, pins unchanged):** RT 4k max=4729, n>4729=0; S6/E1 mix n=4000, max=6102, n>4729=**8** (all c27gen), n>24576=0. Those 8 rows are kept under 24576 and would have been dropped under RT’s inferred 4729 cap. Disclosed before causal reading; not a reason to drop rows or retune. E1 does not change the mix, so this disclosure is reused, not re-chosen from DEV.

`max_len` is only a length filter; packing uses actual token lengths at 64k batch tokens. E1 may therefore have a similar step count to S6 (115), not S5’s 104. That is packing, not a setting change.

## 5. Launch path

`hub/launch_train_real.sh` already carried the S6 mix pins. It now applies the same pre-mkdir sha checks, env exports, and `--max_len 24576` when `ARM=S6` **or** `ARM=E1`. Other arms are unchanged. `--data` remains the parent (plan-G2/N5 unchanged). The S6 hook in `train_real.py` (`apply_s6_synthetic` + `finalize_s6_mix`) is keyed on `synthetic_frac>0`, not on the arm name, so E1 takes the same mix path; E1 additionally refuses if its n/synth/epochs ever drift from S6. Length-filter drops are refused for any synthetic_frac>0 arm. Eval uses the existing `d68_ft_eval.sh`, which pins GPU2 and refuses if GPU2 is above 1500 MiB. The orch unsets `C27_SMOKE_N` so a leftover smoke env cannot divert the rundir.

N5: `hub/train_real.py` and `hub/launch_train_real.sh` remain whole-file allowlisted paths. This package also adds only `audit/`, `decisions/`, `tests/`, and `RUNLOG.md`. No plan-G2 amendment. No new clone, cloud, or Mac.

**Start command (after review + FF push, GPU2 idle, no live train/eval):**

```
git -C ~/c27_ops/d50/co2 status --porcelain --untracked-files=no   # must be empty
git -C ~/c27_ops/d50/co2 fetch origin research/day0
git -C ~/c27_ops/d50/co2 merge-base --is-ancestor 10933023dee24e2c87b76d9514bb806aa14b528c <reviewed-full-sha>
git -C ~/c27_ops/d50/co2 checkout --detach <reviewed-full-sha>
bash ~/c27_ops/d50/co2/audit/d050/trace/d76_orchestrate.sh <short-head>
```

The orch refuses unless it is that checkout copy, the argument is a ≥7-character prefix of `HEAD`, `hub/train_real.py` sha is `5cd9337e…`, and `HEAD` is a descendant of `1093302`. After training `ended_ok`, it requires `launch.txt` to contain `mix_sha=516aea3d…` and `arm=E1`. Score is `$CO/audit/d050/trace/d76_score.py`. Children start with `8>&-` so the lock is not inherited. A mid-train second orch is refused at the top-of-script `pgrep` (fail-safe; it does not attach). After `ended_ok`, a rerun skips train and starts eval if needed. Never retry a failed train. After `ended_ok` the orch also requires `run_spec.json` to record arm=E1, lr 2e-4, and synthetic_frac 0.20. Primary scores go to `~/c27_ops/d76/D76_SCORES.json`.

## 6. Estimands

- **Primary:** E1_s1 − S6_s1 at B*=32768, DEV draw 0, 193 cases. One registered change: lr 2e-4 vs 1e-4. Same mix, format, n, epochs, seed.
- **Secondary:** E1_s1 − base (draw 0). This is the “gap to base” read; it is not one-factor.
- **D065 sensitivity** (n=166) on both.
- Plan §5 star kill is **not** applied: E1 is not a star arm.

## 7. Review and push

- Routine construction check: Haiku 5.5 via `claude_haiku.sh` (id `d076_e1_haiku_20261110`), VERDICT NEEDS_EDITS, applied before Sonnet (C27_SMOKE_N unset; `$(id -un)`; d68 GPU2 pin cited; docstring; authorization wording).
- Formal review: one Sonnet 5.5 call, id `d076_e1_launch_sonnet_20261110`, APPROVE_WITH_CHANGES, no blockers. Applied before push: M1 (§5 sha `5cd9337e…`), M2 (E1 first for readiness, not strongest prior), plus cheap minors (attach wording; HEAD prefix check; `merge-base -C`; unset `C27_RECEIPT_SHA` and HF tokens; `HF_HUB_OFFLINE=1`; d68 GPU2 grep; `run_spec.json` lr/mix assert; DEV multiplicity caveat). No retry of that id. `train_real.py` sha was not changed after the Sonnet call.
- Launch HEAD is the git commit that adds this package. Recorded in RUNLOG and at `origin/research/day0` after the FF push.

## 8. E1 result

Recorded in `decisions/2026-11-10_ADDENDUM_D011-76_E1_result.md` and `audit/d050/trace/D76_SCORES.json` (sha `7e6c6933…`). E1 109/193 = 0.5648; primary E1−S6 +0.08808, 95% CI [+0.03109, +0.14508], p=0.00335. E1−base −0.07772, 95% CI [−0.15544, 0.0]. See the addendum for the plain reading. Official file, not the watchdog paraphrase.
