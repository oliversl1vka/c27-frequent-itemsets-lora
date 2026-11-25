# D011-75: S6_s1 launch package (registered 20% synthetic replacement, trace_v1) — no GPU until S5 is scored

Recorded 2026-11-10 ~09:52 CET. **Does not move co2 or touch the live S5 job.** No S6 GPU job in this document; launch is allowed only after S5 train + DEV eval + scoring are complete (193/193 paired).

## 1. Authority and relation to prior decisions

Owner t159u/t160u: finish the registered plan in order, keep trace_v1. D011-74 pinned the outcome-blind c27gen TRAIN pool and validated 4k/20% trace_v1 mix (Sonnet `d074_s6_synth_pin_sonnet_20261110`, G3 PASS) and deferred launcher exports and the launch itself to a **separate launch package**. This is that package. It does not repeat the d074 (or d073) review id.

No new mix, seed, dataset, or token-matched control is introduced. TEST, Day-22/249, and H1-solve are unchanged and unused.

## 2. Registered arm and pins (D011-74, not re-chosen)

`ARMS["S6"]`: n=4000, lr=1e-4, synthetic_frac=0.20, epochs=2, seed 1 only.

| Item | Pin |
|---|---|
| `--data` (parent, plan-G2) | Hub `~/c27_data/train_render/d50/train_render.jsonl` sha `35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db` |
| `C27_SYNTHETIC_DATA` (pool) | `~/c27_data/train_render/d74_s6_c27gen/s6_c27gen_pool.jsonl` sha `f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8` |
| `C27_S6_MIX_SHA256` (fail-closed mix) | `516aea3dd5a1284c499fc0ea13b7d4e7cbc859680df1ad8f9d77b785d6c82c5b` (file `.../train_render_trace_v1_S6mix.jsonl`, G3 PASS, max-seq 24576) |
| `--max_len` | **24576** (explicit; same cap as the mix G3). If `length_filter` would drop a row, `train_real` refuses. |
| GPU | GPU2 only, and only after S5 is fully off the card |

`--data` stays the **parent**. The swap (`apply_s6_synthetic` on the parent sha) and the trace_v1 rewrite (`finalize_s6_mix`) run after plan-G2, which is why the mixed file is not used as `--data` (its 800 synth `case_sha256` values are not in the hashed TRAIN set; plan-G2 is not amended).

## 3. Estimands (pre-specified; do not overclaim)

- **Primary (format held):** S6_s1 − RT_s1 at B\*=32768, DEV draw 0, 193 cases. Both arms are trace_v1, n=4000, lr=1e-4, 2 epochs, seed 1. The **one registered intervention** is the 20% c27gen replacement (800 c27gen rows in, 800 real rows out). That also changes content source and token composition; it is not token-matched.
  Provenance (not a new SAP-A registration): D011-73 (Sonnet d073 applied) already recorded “The **SAP-A registered** contrast is S6 vs R0 in the original format; S6_s1 − RT_s1 as primary is the D011-70/72 owner-approved format-held precedent, not a new registration.” D011-72 used the same shape for S5: “Primary (one-factor, format held): S5_s1 − RT_s1 … an **owner-approved format-held contrast**, not the SAP-A registered star comparison.” D011-70 introduced the format-held vs RT contrast as co-primary B for S3. This package does not re-register the star contrast; it follows that already-reviewed S6 pre-spec.
- **max_len vs RT (disclosed, not a registered factor):** RT_s1 (`RT_s1_20261108_190124`) used inferred `max_len=4729` with `n_after_length_filter=4000` (no drops). `max_len` in `train_real.py` is only a length filter; packing still uses actual token lengths at 64k effective batch tokens. S6 sets `--max_len 24576` as the G3 fail-closed cap (refuse if any row would drop). That is a looser cap than RT's inferred 4729. Whether any S6 row is longer than 4729 tokens is not measured in this package (G3 passed all 4000 at 24576). RT and S6 share the same non-S6 `train_real.py` path except for the reviewed S6 hook. The 3,200 kept real rows are the R0/RT 4k selection (parent-sha `select_examples`); after the common `trace_v1` compact rewrite they match that path on user/gold/think, as already checked in D011-74 against the R0 selection (pre-rewrite) plus the shared rewriter. A fresh byte-compare to the RT file is not re-run here.
- **SAP-A registered star contrast** remains S6 vs R0 (original format). S6_s1 − R0_s1 is therefore **mix + format** (two factors) and is reported as a secondary, not as a one-factor mix effect.
- Other secondaries: S6_s1 − base; D065 contamination sensitivity on all three contrasts.
- **Plan §5 kill flag** (star arm > 2 SE below the mean of R0’s three seeds after first eval) is computed against R0, so a trip or non-trip is **not** attributable to the mix alone. Flag only; never deletes outputs or retries training.
- CIs cover case sampling only, not training-seed variance. Single seed pair. No TEST.

## 4. Launcher and orchestrator (N5 path-allowlisted files only)

`hub/launch_train_real.sh` is already on the D011-50 N5 path allowlist (`hub/train_real.py` and `hub/launch_train_real.sh` as whole files). When `ARM=S6` it now: verifies parent/pool/mix shas, exports the two env pins (refuses if a different value is already set), and passes `--max_len 24576`. Other arms are unchanged (`EXTRA_ARGS` empty).

`hub/train_real.py` is **not changed in this package** (sha256 `f0dabf9705b15cd222bf22f9c271cef2fadffa8dd682fa11bc11f30c77faff6f`, as committed in D011-74). The S6 hook (`finalize_s6_mix`, required `C27_S6_MIX_SHA256`) was reviewed under `d074_s6_synth_pin_sonnet_20261110`.

`audit/d050/trace/d75_orchestrate.sh` + `d75_score.py`: same train→eval draw 0→score chain as d72, **separate lock** (`~/c27_ops/d75/orchestrate.lock`). It **refuses to start** if the d72 orch, S5 `train_real`, ft_eval, or d72_score is still running, or if S5 is not already scored at 193/193 (`ft_eval` summary *and* `D72_SCORES.json` kind + `primary_S5_vs_RT.n==193`). It does not retry a failed training. Never start a second orch.

**Start command (after S5 is off GPU2, not now).** co2 is today detached at `64a9386` and must stay there while S5 runs. When S5 train+eval+score are done and no S5/d72 process remains:

```
# confirm no S5/d72 process, GPU2 used <= 1500 MiB, D72_SCORES.json present
git -C ~/c27_ops/d50/co2 status --porcelain --untracked-files=no   # must be empty
git -C ~/c27_ops/d50/co2 fetch origin research/day0
git merge-base --is-ancestor 64a93860eb11362321dfbffa46ab0b76f83f2410 <reviewed-full-sha>   # must be true
git -C ~/c27_ops/d50/co2 checkout --detach <reviewed-full-sha>    # FF only
git -C ~/c27_ops/d50/co2 rev-parse --short HEAD                  # must equal the orch argument
bash ~/c27_ops/d50/co2/audit/d050/trace/d75_orchestrate.sh <short-head>
```

The orch refuses unless it is that checkout copy (`readlink` match), co2 short HEAD equals the argument, `hub/train_real.py` sha is `f0dabf97…`, and `HEAD` is a descendant of `64a9386`. After training `ended_ok`, it requires `launch.txt` to contain `mix_sha=516aea3d…` before eval. Score output copies those pins into `D75_SCORES.json`. Score is run from the same tree (`$CO/audit/d050/trace/d75_score.py`), not from a stale `~/c27_ops/d75/` copy. The launcher and ft_eval children are started with `8>&-` so the orch lock is not inherited; a rerun can attach if train is still running, skip train if `ended_ok`, and start eval. S6 sha checks in the launcher run **before** `mkdir $OUT`, so a pre-training refusal does not leave an empty `S6_s1_*` rundir.

## 5. What this package does *not* do

- No S6 GPU job until the review of **this** package passes **and** S5 train+eval+score are complete.
- Does not move co2 or read/write live S5 run files while S5 is in progress.
- Does not amend plan-G2 or the N5 allowlist. Does not adopt the provisional 3k pilot. Does not touch TEST or held sources. Does not invent a new experiment.

## 6. Review and push

- Review id: `d075_s6_launch_sonnet_20261110` (Claude Sonnet 5.5, APPROVE_WITH_CHANGES, no blockers). M1–M2 and cheap minors applied before push (train_real sha + mix_sha in orch; estimand wording; RT max_len disclosure; lock fd not inherited; sha checks before mkdir; score-note wording).
- Authority: standing owner t159u/t160u to finish the registered plan in order, keep trace_v1. No separate per-launch GPU sign-off is recorded as required; S6 still may not start until S5 is scored 193/193 and off GPU2. This package does not invent that sign-off, and it does not skip one if Oliver later requires it.
- Launch HEAD is the git commit that adds this package (launcher, orch, score, this decision). Recorded in RUNLOG and at `origin/research/day0` after the FF push. No S6 GPU job in this step if S5 is not yet scored.
