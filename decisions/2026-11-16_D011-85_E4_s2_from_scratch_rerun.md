# D011-85: E4 seed-2 from-scratch rerun (identical 16k mix, 4 epochs, seed 2 only)

Exploratory post-plan A/B under the 13:30 CET 10 Nov 2026 widget ("Start new A/B experiments to try to beat the base model"). Not a star arm and not R* selection. No TEST.

## 0. Authority, crash disclosure, and outcome-aware disclosure

**Crash (D011-83).** Run `E4_s2_20261113_043928` failed mid-training at step 917/924 (last metrics 17:49:54 CET 13 Nov). Kind `TRAINING_FAILED_INFRA_SUSPECTED`, official addendum commit `b73dc32ed5ab8094c52a50997848f7eecd62f46d`. No `ended_ok`, no eval, no scores. Likely cause: Jupyter user-server restart at 17:49:59 CET; GPU OOM not ruled out. The 17:21:34 CET checkpoint corresponds to step 884 and was left untouched. Under the standing campaign rule, training failures are not auto-rerun.

**Oliver’s instruction.** At 17:09 CET 15 Nov 2026 he answered the D011-83 widget in chat: “Rerun the E4 seed-2 run from scratch and note the crash in the write-up.” This package executes that direct decision. It is a **from-scratch rerun in a new rundir**, not a checkpoint resume and not an auto-retry under the standing no-retry rule. The failed rundir `E4_s2_20261113_043928` and its step-884 checkpoint must not be written to, loaded, resumed, scored, or deleted. No pplx-decider call was made (not a genuine fork; see `audit/decision_model/d085_e4s2_rerun_no_pplx_rationale.md`). The key was not read or printed.

This remains **outcome-aware**: the original E4_s2 was launched because E4_s1 beat E6_s1, and this rerun exists because that job crashed and Oliver ordered it restarted from scratch. E8_s1 has since scored 163/193 and did not beat E4_s1 (official D84 addendum `2058c69…`); that result does not change this authorized rerun.

**Lock clearance (ops, after the D011-84 addendum FF-push):** at 05:49:39 CET 16 Nov a stale `~/c27_runs/train_slot.lock` from trainer pid 641992 was still present (payload `{"arm": "E8", "pid": 641992, "seed": 1}`), as were empty `orchestrate.lock` files under `~/c27_ops/d80`, `d81`, `d82`, and `d84`. After the scores record was FF-pushed (05:52:13 CET, tip `2058c69…`), a live recheck at 05:52:29 CET confirmed pids 641829 and 641992 gone, no C27 train/orch/eval process, GPU2 idle at 0 MiB / 0% util, GPU0/1 untouched (foreign ollama on GPU0 not touched), lsof/fuser none, and `flock LOCK_EX|LOCK_NB` succeeded on all five files. They were then unlinked. The E4_s2 checkpoint was still 346,294,736 bytes, mtime 17:21:33 CET 13 Nov, after clearance. A read-only recheck at 06:00:16 CET 16 Nov recorded sha256 `6713fe19555c74e0893073ee7f69c2ee9b9e6d48ebf42daf1fa7cd846e756969`, same size and mtime; the launch wrapper will refuse if that identity has changed. Disk headroom at that check was 880 G free on `/home` (two E4_s2 adapters plus checkpoints are well inside that). `d83/orchestrate.lock` was already absent. This package does not launch until a fresh idle check at launch time.

**Chosen arm: E4_s2 from scratch = identical D011-83 / E4 pin, seed 2, new rundir.** Config: n=16000, 20% c27gen, lr 2e-4, 4 epochs, `--max_len 24576`, LoRA r=32, parent `35117a0d…`, pool `7fd19850…`, mix `24db6264…`. Expected ~924–925 steps, ~13.2 h train plus ~20 min eval. No further arm is built or launched in this package.

## 1. Arm (one factor = training seed, from-scratch rerun)

Identical to E4_s1 and to the registered D011-83 config: n=16000, 20% c27gen, lr 2e-4, **4 epochs**, `--max_len 24576`, trace_v1, parent sha `35117a0d…`, pool sha `7fd19850…`, mix sha `24db6264…`. The only registered change vs E4_s1 is **seed 2**. This is not a new mix, not a data-size factor, and not a new epoch or LoRA search. The D011-78 disclosures and the D011-82 schedule caveats still apply and were not used to drop or retune.

`hub/train_real.py` is unchanged in this package (sha `1d2dd42b7ed0cbbd19e0f509cdcbf38e2e1cac03bc58009b99782e67044ab8fc`). E4 seeds 1 and 2 are already registered; seed 3 is refused even with `--allow-extra-seed`. The launch does not pass `--allow-extra-seed`. This trainer is **not byte-identical** to the D011-83 trainer (`1a24d166…`); the only intervening change is the later E8 hooks. The E4 path, mix pin, and epochs==4 guard are unchanged and remain covered by `test_e4_guards_fail_closed` and `test_e4_seed2_registered`. `launch_train_real.sh` is unchanged: the E6||E4||E8 pin block already applies for E4 seed 2 and tags a new rundir `E4_s2_YYYYMMDD_HHMMSS`.

Because the failed rundir already occupies one `E4_s2_*` path, the D011-85 orchestrator and score script **exclude** `E4_s2_20261113_043928` from `onlyone` / `rundir` / scoring globs. A second new `E4_s2_*` directory is allowed (exactly one). The failed directory must still exist, must not be `ended_ok`, and must keep its 17:21 checkpoint.

## 2. Pins

- Parent `--data`: `35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db`
- Pool `C27_SYNTHETIC_DATA`: `7fd1985006570dba2f2114e988a977e44eeda659bd9831ee78925faf9508a8ab`
- Mix `C27_S6_MIX_SHA256`: `24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd`
- `hub/train_real.py`: `1d2dd42b7ed0cbbd19e0f509cdcbf38e2e1cac03bc58009b99782e67044ab8fc`
- Ancestry base (E8_s1 scores record): `2058c690b4fd48edabc8013609be3b6c4d167969`
- Official D82_SCORES sha: `342b9db697b59348e8f6e132613a4cf3759c2edc57f23340b3d169f0f2405a12`
- Official D84_SCORES sha: `da474c1711f37b059be1e6ec456ca18eec1d1d2ff4bb35caf3d1d02de0d80e2b`
- E4_s1 rundir (pinned comparator): `E4_s1_20261112_143748`
- E8_s1 rundir (pinned completed neighbour, not a primary comparator): `E8_s1_20261115_092200`
- E7_s1 / E7_s2 / E6_s1 / E6_s2: `E7_s1_20261111_104432`, `E7_s2_20261112_004127`, `E6_s1_20261110_202755`, `E6_s2_20261111_033917`
- GPU2: `GPU-25d67594-bd8b-e300-d3e1-2f603942aad9`
- Failed rundir (must exist, must not be used): `E4_s2_20261113_043928`
- Failed checkpoint identity (launch-time check): size 346294736, mtime 17:21:33 CET 13 Nov, sha256 `6713fe19555c74e0893073ee7f69c2ee9b9e6d48ebf42daf1fa7cd846e756969`
- Trainer diff vs D011-83 (`1a24d166…` → `1d2dd42b…`): `audit/d050/trace/d85_train_real_1a24d166_to_1d2dd42b.diff` (E8 hooks only)
- No new G3 / disjoint / length work: the D011-78 mix pin is reused as-is.

## 3. Estimands

- **Primary:** E4_s2 − base at B*=32768, DEV draw 0, 193 cases. One-sided “greater”. This mirrors the E6_s2 / E7_s2 seed-2 vs-base primary. A positive result is expected given that E4_s1 and both E6 seeds already beat base on this draw; **do not claim a new “beats base” finding from the primary alone.**
- **Pooled with E4_s1 (E6/E7 pooling rule):** E4_pooled − base, one-sided “greater”, where E4_pooled is the case-level mean of E4_s1 and this new E4_s2. Not independent of outcome-aware E4_s1, and **never headlined if E4_s2 − base fails to show a gain in the same direction.** If reported it is descriptive of the two-seed E4 mean versus base, not a confirmation interval.
- **Secondary:** E4_s2 − E6_s2, one-sided “greater”. This is the seed-2 training-duration contrast at the frozen 16k mix, the discriminating replicate of the registered D011-82 primary (E4_s1 − E6_s1).
- **Additional:** E4_pooled − E6_pooled, one-sided “greater”. Never headlined if E4_s2 − E6_s2 fails to show a gain in the same direction.
- **Descriptive only:** E4_s2 − E4_s1, two-sided. A seed difference, not a one-factor improvement claim. This contrast also confounds seed with the later E8 trainer hooks (`1d2dd42b…` vs the E4_s1 trainer `431523ff…` and the D011-83 trainer `1a24d166…`), any environment or package-version drift since 13 Nov, and ordinary training nondeterminism; it is not a pure seed contrast.
- **Additional, two-sided:** E7_s2 − E4_s2. Still carries the D011-80 pool/slot confounds; call it approximately step-matched only if the recorded `observed_steps` support that (E4_s1 was 925 vs E7 928).
- **D065 sensitivity** (27 excluded, n=166) on all of the above.
- There is no multiplicity adjustment. CIs cover case sampling only. Two seeds do not estimate a full seed-variance component. Outcome-aware. No TEST. The failed rundir is not in the score file. Step count is recorded from `metrics.jsonl`, not asserted: E4_s2 need not match E4_s1 (925) or E6_s2, and E7_s2 − E4_s2 is only approximately step-matched if the recorded counts support it, with the D011-80 pool/slot confounds remaining. No later arm is launched from this package.

**Estimand change (disclose, do not hide):** E4_s2 − E6_s2 was the registered D011-83 primary (the seed-2 duration contrast at the frozen 16k mix). The 05:49 CET 16 Nov executor brief — not Oliver's 17:09 instruction, which did not address estimands — moved that contrast to secondary and made E4_s2 − base the official primary, with E4 pooling under the E6/E7 seed-2 vs-base rule. This change was registered before launch, but it was made after E4_s1, E6, E7, and E8 scores were already known. Oliver authorized the from-scratch rerun and the crash note; he did not separately authorize the estimand swap.

**Reading rule:** the official primary is E4_s2 − base (one-sided greater, expected-positive disclosure). The primary p-value is read against the campaign's usual one-sided α = 0.05 (paired bootstrap, same procedure as D82/D84). A positive vs-base result is close to uninformative on this draw (E4_s1 is already 168/193 vs base 124/193, and both E6 seeds already beat base). The informative contrast is the secondary, E4_s2 − E6_s2. In the write-up, report the secondary with its CI and p-value with equal prominence regardless of direction. “Never headlined” gates govern headlines only, not whether a result is shown. The pooled-vs-base contrast, gated on the primary's direction, is nearly vacuous given E4_s1 already beats base; it is still shown and is labelled uninformative / descriptive. Pooled E4 − E6 remains gated on the secondary's direction for headlines, and is also always shown. The pooled, secondary, additional, descriptive, and D065 contrasts are not multiplicity-adjusted confirmatory tests.

## 4. Launch path

Orchestrator: `audit/d050/trace/d85_orchestrate.sh`. Score: `audit/d050/trace/d85_score.py` → `~/c27_ops/d85/D85_SCORES.json`. Ops dir: `~/c27_ops/d85`.

After FF-push, if GPU2 is idle and foreign jobs are untouched:

```
git -C ~/c27_ops/d50/co2 status --porcelain --untracked-files=no
git -C ~/c27_ops/d50/co2 fetch origin research/day0
git -C ~/c27_ops/d50/co2 merge-base --is-ancestor 2058c690b4fd48edabc8013609be3b6c4d167969 <reviewed-full-sha>
git -C ~/c27_ops/d50/co2 checkout --detach <reviewed-full-sha>
bash ~/c27_ops/d50/co2/audit/d050/trace/d85_orchestrate.sh <short-or-full-head-prefix>
```

The orch refuses unless it is that checkout copy, the argument is a ≥7-character prefix of HEAD, `hub/train_real.py` sha is `1d2dd42b…`, HEAD descends from `2058c69`, official D82 scores sha is `342b9db6…` (E4_s1 = 168/193 and the usual comparator means), and official D84 scores sha is `da474c17…` with E8_s1 = 163/193. Preflight also pins the E4_s1 / E8_s1 / E7 / E6 rundirs (`ended_ok`), requires the failed rundir to exist and **not** be `ended_ok`, requires the 17:21 checkpoint to still be 346,294,736 bytes, and `python3 -m py_compile` of `d85_score.py`. It refuses if d84/d83/d82/… orch, `train_real.py`, `d68_ft_eval.sh`, or a live score script is running. `onlyone` / `rundir` for E4 seed 2 ignore `E4_s2_20261113_043928` and allow exactly one new `E4_s2_*` directory. After `ended_ok` it requires `launch.txt` mix_sha=`24db6264…`, arm=E4, seed=2, epochs=4, and `run_spec.json` seed 2 / lr 2e-4 / n=16000 / synth 0.20 / epochs=4 / max_len 24576. Eval uses `d68_ft_eval.sh` (GPU2 pin checked). A mid-train second orch is refused (flock, plus an explicit refuse if a non-failed E4_s2 already exists and is not `ended_ok`, including a partial leftover). A train-bound or chain-bound timeout does not kill the trainer: the orchestrator keeps the d85 flock until the trainer pid is gone, then writes STATE “blocked time (trainer exited after bound; no eval, no retry)” and exits 7. It does not proceed to eval even if the trainer later reaches `ended_ok`. A later *manual* orch start may then skip train and start eval if the new rundir is `ended_ok`; the write-up must record that the original orch hit the time bound. Unlink any leftover lock only after a live recheck. The orch refuses with no retry if a non-failed new rundir is partial. Never retry a failed train. The orch does not train, eval, resume, or delete the failed rundir.

The launch wrapper must start the orchestrator detached from the Jupyter user-server process tree (setsid/nohup or the same equivalent used for E4_s1 and E8), because a Jupyter restart is the suspected cause of the D011-83 crash. A second infrastructure failure of this rerun is recorded as TRAINING_FAILED and goes back to Oliver; it is not auto-retried and is not resumed from the new rundir or from the 17:21 checkpoint.

E4_s1 recorded **925 steps** in ≈13 h 12 min plus a DEV eval of ~17 min, at ≈51.4 s/step. The D011-83 attempt scheduled 924 steps. The orch and score script do **not** assert 924 or 925. Train bound is **18 h**; chain bound is **20 h** (same as D011-82/83). The launcher tags a new `E4_s2_YYYYMMDD_HHMMSS` rundir. Per-step memory is the same as E4_s1.

The 13:30 CET 10 Nov 2026 widget standing authority, plus Oliver’s 17:09 CET 15 Nov instruction to rerun E4 seed 2 from scratch and note the crash, and this reviewed package, are the launch authorization.

## 5. Review and push

Routine construction: Haiku 5.5, id `d085_e4s2_rerun_haiku_20261116`, verdict APPROVE with minor notes. Applied, without changing `hub/train_real.py` (sha remains `1d2dd42b…`): (1) timeout holds the d85 flock until the trainer exits, then exits 7 with no eval; (2) hard refusal of a leftover non-failed E4_s2 dir that is not `ended_ok`, and no mid-train attach; (3) pipefail-safe failed-dir exclusion, found by the dry mock when only the failed dir existed; (4) trainer-hash disclosure strengthened (not byte-identical to D011-83); (5) official primary α = 0.05, other contrasts descriptive / sensitivity; (6) observed-steps wording tightened. Dry mock `audit/d050/trace/d85_preflight_drytest.sh` passed. Focused tests (7) passed: `test_e4_spec_matches_e6_except_epochs`, `test_e4_uses_parent_render`, `test_e4_guards_fail_closed`, `test_e4_seed2_registered`, `test_s6_launch_script_pins_and_scope`, `test_e8_spec_matches_e4_except_epochs`, `test_e8_seed2_refused`.

Formal review: Sonnet 5.5, id `d085_e4s2_rerun_launch_sonnet_20261116`, verdict APPROVE_WITH_CHANGES (no blockers; text-only, no script/pin/hook change required for launch). Applied in this memo, without changing orch or score scripts: Major 1, the D011-83 primary demotion is disclosed (executor brief, not Oliver; after E4/E6/E7/E8 were known; secondary reported with equal prominence; “never headlined” gates headlines only); Major 2, detached launch is required and a second infra failure goes back to Oliver. Cheap minors applied in the memo: failed-checkpoint sha256/mtime recorded for a launch-time identity check (`6713fe19…`, 17:21:33 CET 13 Nov); trainer diff stored at `audit/d050/trace/d85_train_real_1a24d166_to_1d2dd42b.diff` (E8 hooks only: +22/−2); pooled-vs-base labelled nearly vacuous / uninformative; timeout-then-manual-eval path stated; Result section names both rundirs; disk headroom 880 G at 06:00 CET; s2−s1 confounds listed. Environment or package-version drift since 13 Nov, if any, will be noted at launch if the live stack can be compared; it is not assumed to be identical.

Launch HEAD is the commit that adds this package, recorded in RUNLOG and at `origin/research/day0` after the FF push.

## 6. Result (pointer; does not rewrite this package)

Official scores: addendum `decisions/2026-11-16_ADDENDUM_D011-85_E4_s2_rerun_result.md` and `audit/d050/trace/D85_SCORES.json` (sha256 `aa882028f8e8ca3b8861b0d80642497b6207540984e66ef5f58d94bf1c057b9d`). New rundir `E4_s2_20261116_060321` scored 0.86528 (167/193), 924 observed steps, warmup 28. The failed rundir `E4_s2_20261113_043928` remains unscored and untouched (addendum `b73dc32`). Official primary E4_s2−base +0.22280, 95% CI [+0.15544, +0.29016] (expected-positive; not a new “beats base” finding). Originally registered D011-83 primary, reported with equal prominence: E4_s2−E6_s2 +0.04663, 95% CI [+0.01036, +0.08290], p=0.01705. E4_s2−E4_s1 −0.00518, equivalent at SESOI. E4_pooled 0.86788: vs base +0.22539; vs E6_pooled +0.06477, p=0.00009. Crash of the prior attempt and Oliver’s 17:09 CET 15 Nov instruction are recorded in the addendum. Outcome-aware; DEV only; no TEST; CIs cover case sampling only.
