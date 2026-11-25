# D011-90: single held-out TEST evaluation, pre-registration (frozen before any TEST output exists)

Authority: Oliver, t165u 21:06 CET 22 Nov 2026 ("first update the results then do the final test"); unlock route chosen by
Oliver 22:23 CET 22 Nov ("Follow the plan, prepare the vault step and tell me what to click"). DEV report: e709b40, §6.
This file is written and pushed before any TEST prompt is decrypted anywhere outside the vault, and before any TEST inference.
Training is over; nothing here trains, merges or touches the failed rundir `E4_s2_20261113_043928`.

## 1. Arms (no new training)
| Arm | Weights served (vLLM, GPU2 only) | Identity |
|---|---|---|
| base | `~/c27_pilot/hf/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a` (untuned Qwen3.5-9B) | shards 1–4 sha256 `db6f444b…380e`, `31c7d7e2…0330`, `7ec36ba3…adec`, `b62b0c4c…d0c6`; index `26d3539b…e516` |
| E4_s1 | `~/c27_runs/merged/E4_s1_20261112_143748/model.safetensors` (merged at DEV time, D011-82) | sha256 `bca41c088ee1778129c63aec06192cb0e35ed1e908ce571cd03bfd7085693559` |
| E4_s2 | `~/c27_runs/merged/E4_s2_20261116_060321/model.safetensors` (merged at DEV time, D011-85) | sha256 `dbee644d1dc483b5d6f5933fd85f0dd4956817bdc221544d2e87e7f9f77d3e91` |
Full per-file hashes: `audit/d090/model_hashes.txt`. The runner refuses to merge; it serves exactly these files.
The base TEST inference is new (the DEV base eval `d50_20261104_174758` is not reused).

## 2. Cases
n = 735, the frozen TEST sample (release `test-sample-41765002631`): `cases_sha256` `01a60d24c9da6ee22efb9f14a0a41e25716c4847ee449ac9045b8bf7ce9a290b`
(manifests/test_sample_summary.json), ciphertext `test_cases.age` sha256 `0120642b…4aca87`, plaintext `test_cases.jsonl` sha256
`4d3d34c4…2d002d` (vault pins/handoff_pins.json). Fill 185 DSLD / 294 FDC / 256 open. All 735 cases are kept (no TEST contamination
mask; the D011-65 DEV mask does not transfer). Day-22 and the 249 items stay held and are not part of this package.

## 3. Generation config (identical to DEV)
`src/pstack/base_eval.py` unchanged (sampling temperature 0.6, top-p 0.95, top-k 20, presence 0, repetition 1.0; independent
per-rung ladder; answer cap 4096; conc 32), `--rungs 32768 --draws 3 --draw-index 0` (B* = 32768, draw 0; per-rung seeds derive
from case_id/draw/rung only, so running one rung is the same trace as in a multi-rung run), served by
`hub/launch_vllm_gpub_base.sh` (bf16, max-model-len 262144, seed 0, prefix caching), same H1-render gate dir and plan-G2 check.
Case id on TEST = the sampler's `sha256` of the rendered table (TEST cases have no `case_id`).
`base_eval.normalize_case` keeps only `{case_id, surface, rendered}` and `prompt_text` uses only `surface` and `rendered`
(plus the fixed KMAX/MINSUP template), so the stripped TEST prompts produce the same prompt bytes as a full case record would;
prompt order (sorted by sha) affects only batching, not per-case seeds.
Pinned Hub code (sha256; `d90_run_all.sh` refuses on mismatch): `d90_test_eval.sh` `367cf427…7521`, `src/pstack/base_eval.py`
`55764b03…65de`, `hub/launch_vllm_gpub_base.sh` `8218da6a…481a`, `src/c27/gen.py` `6d2ccb0a…4eff`; every line of
`audit/d090/model_hashes.txt` (weights, index, configs, tokenizer) is re-verified at start and end of the run. Other worker scripts:
`d90_fetch_decrypt.sh` `ca870e6a…d81e`, `d90_run_all.sh` `aa6643a0…903c`, `d90_seal.sh` `a3f90a87…0827`. vLLM request logging is
not enabled by the launcher (no `--enable-log-requests`); the seal step scans Hub text files for prompt fragments before deletion.
Hub runner: `audit/d090/d90_test_eval.sh`, a fork of `audit/d050/trace/d68_ft_eval.sh` that changes only cases path, output
path, arm table, n=735 and removes merging (diff: `audit/d090/DIFFS.md`). Order base → E4_s1 → E4_s2, one job at a time on GPU2,
started only when GPU2 is idle (≤1500 MiB) and no other C27 eval/train runs. Foreign jobs (e.g. ollama on GPU0) are never touched.

## 4. Decrypt and key procedure (PLAN_FINAL_v4 §7.4)
1. TEST-worker age keypair generated on the Hub 22:26 CET 22 Nov (`~/.c27/testmode_worker_age.txt`, mode 600, dir 700; never
   printed, logged or committed). Public key `age1gew4werzn9t9xgldg2se0rkk5hq89w6rtclz20qsyzl26hztf4zqjgmvl7`, recipient-file
   sha256 `8c52e4006641bb64d97bd1048d674c30336d1dab1ba32065bc8af2b52a102c61`.
2. Oliver pins it by merging the c27-vault PR (branch `testmode-d090`) that adds `escrow/testmode_worker_recipient.txt`,
   `pins/testmode_pins.json`, `.github/workflows/materialise-test.yml` and `.github/workflows/score-test.yml`.
3. Oliver dispatches `materialise-test` (once-only). Inside CI it decrypts `test_cases.age` with VAULT_AGE_KEY, verifies the plaintext
   and cases hashes, strips gold and every field except `{case_id, surface, rendered}`, and encrypts that to the worker key only
   (release `materialise-test-<run id>`). Gold never leaves CI.
4. Hub worker (`audit/d090/d90_fetch_decrypt.sh <run id> <cipher sha from the run log>`) verifies the run, handoff and asset hashes
   with the vault's own `handoff.py fetch` (sha `f05431d5…0d04`), checks the cipher sha against the run log, then decrypts the prompts into RAM
   (`/dev/shm/c27_test/test_eval/test_prompts.jsonl`, mode 600). Raw outputs go to `~/c27_runs/test_eval` (mode 700). Agents see only
   counts, timings and summary aggregates; no prompt, answer or gold text is printed or committed.
5. `audit/d090/d90_seal.sh` refuses unless every arm has n_expected 735, n_missing ≤ 36 and raw files = 735 − n_missing; tars the
   three arms' raw outputs + summaries, encrypts to the VAULT recipient only (`audit/d090/sealed/test_outputs.vault.age` + hashes-only
   manifest, committed to c27), scans Hub text files for prompt fragments, then deletes every TEST plaintext on the Hub (prompts in
   /dev/shm, raw dirs and every eval side file except summary.json, the worker ciphertext) and shreds the worker key. The outputs
   cipher sha256 is written to the RUNLOG before Oliver dispatches score-test.
6. Oliver dispatches `score-test` with that c27 commit and the outputs cipher sha256 from the RUNLOG. It refuses if any other
   score-test run is queued/running, succeeded, or produced an artifact, or if a score-test release exists. Inside CI it decrypts gold
   and outputs with VAULT_AGE_KEY and deletes the key file before any data is parsed; a key-free step validates the tar (regular files
   only, names `test_eval/{base,E4_s1,E4_s2}/{summary.json,raw/<16 hex>_0.json}`), extracts it with the `data` filter, copies only the
   five sha-pinned scorer files into a clean tree and runs them with `python3 -I`. The job log carries no result-bearing numbers;
   results exist only in the released `TEST_SCORES.json` (aggregates and per-case 0/1 keyed by hashes only).
Deviations from §7.4, disclosed: outputs ciphertext is committed to c27 (not only its hash to c27-ops); raw outputs sit on Hub disk
(mode 700) during the run for resumability rather than worker-key-encrypted checkpoints; the Hub token stays in agent reach (the §7.4
step-1 revocation was never set up in this campaign); "agents see no text" is policy-enforced (scripts print counts/hashes only),
not technically enforced: the same Unix user could read the RAM prompts and raw outputs during the run; agents can read the Actions
logs and the TEST_SCORES release; no RFC-3161 timestamp (git history of this commit is the timestamp); no G7 sample check.

## 5. Scoring (identical to DEV)
`audit/d090/test_extract.py` = `audit/d050/sapa/dev_dryrun.py` with only the path guard inverted (require `test_eval`, refuse DEV
locations), the repo-root depth, and the `sha256` case-key fallback changed (diff in DIFFS.md). Exact-all via `src/sapa/primary_analysis.py`
(`parse_answer` + set equality on (sorted items, support)). Missing / crashed / unparsable generation = 0.
Driver `audit/d090/test_score.py` (mirrors d85_score.py).

## 6. Analysis and decision rule (one look)
- **Primary (confirmatory):** case-level E4_pooled (mean of E4_s1 and E4_s2 per case) − base, one-sided greater, n = 735,
  SAP-A `contrast`: paired sign-flip p (B = 100,000, seed 0) and source×surface×gold-bin cluster bootstrap 95% CI (10,000, seed 0).
- **Decision:** reject H0 iff p < 0.05 **and** the 95% CI lower bound > 0. Otherwise: "TEST does not show E4 beating base"; a CI that
  includes 0 is not a confirmed deficit.
- **Secondary (descriptive, not multiplicity-adjusted):** E4_s1 − base and E4_s2 − base (one-sided greater); E4_s2 − E4_s1 (two-sided);
  per-cell breakdown by source type, surface and gold bin (means per arm, n).
- **Incomplete rule:** if any arm misses > 5% of raw outputs, scoring stops (status INCOMPLETE, no analysis). An infrastructure crash
  before scores may be resumed or rerun with the identical config; every such event is logged in the RUNLOG and the addendum.
- The decision rule is deliberately conjunctive (one-sided p < 0.05 and two-sided 95% CI lower bound > 0), i.e. somewhat stricter
  than one-sided α = 0.05 alone. Clusters: source × surface × gold bin (at most 20 cells; 5 source×surface combinations × 4 bins).
  Rough sensitivity: with n = 735 paired cases and a DEV-like discordance rate, a pooled difference of roughly 4–6 pp would be detectable at 80% power;
  this is an approximation, not a power analysis.
- **Infra crash** = vLLM/HTTP/OOM/Hub cull/runner failure that is not a content-dependent choice. Allowed: resume the same arm with
  the identical config, at most 2 resumes per arm, each logged; after that, stop and ask Oliver. A failed `score-test` that produced
  no artifact may be re-dispatched unchanged; the scorer code and pins are never changed after this commit (a scorer bug means stop
  and report to Oliver).
- No setting, arm, threshold or analysis changes after any TEST output exists. No E7/E9/E5/E8 on TEST.

## 7. Confounds to disclose in the addendum
E4 was selected on DEV (outcome-aware; DEV E4 pooled .868 is winner's-curse biased and not the expected TEST value). E9 had the higher
DEV point estimate and is not in TEST. The base TEST inference is new (vLLM batching non-determinism vs. DEV). Two seeds do not estimate
full seed variance. CIs cover case sampling only. E4_s2 trainer differs from E4_s1 by later hooks (D011-85). Leakage: TRAIN and TEST are family-disjoint by the salted assign-split,
and the vault g2g3-test leakage check (release `g2g3-test-41789911309`, pretrain mode) compared TEST against the train-hash bundle of
that time; the later E-series mixes were drawn from the same TRAIN split but were not re-checked against TEST in this package (any
residual overlap would favour E4 over base).

## 8. Reviews
Routine construction: Haiku not used. Formal review (one call): Sonnet 5.5, id `d090_test_prereg_sonnet_20261122`
(`audit/consult/`), verdict **APPROVE_WITH_CHANGES**, 3 blockers / 8 majors. Applied: B1 key removed before data parsing, tar
allow-list + `data` filter, clean pinned scorer tree, `python3 -I`; B2 one-look guard covers any prior non-failed run or any artifact,
no results in logs; B3 seal completeness bound; M1 `handoff.py fetch` + cipher sha argument + rendered/case_id check; M2 outputs
cipher sha as a required score-test input; M3 Hub code/weights/config pins; M4 full cleanup, leak scan, worker key shredded;
M5 prompt-field argument above; M6 synthetic end-to-end rehearsal on the box (dummy age keys: materialise core step, seal, score-test
decrypt/validate/score — all passed); M7 leakage, infra-crash, rerun cap and decision-rule notes; M8 actor `oliversl1vka` confirmed
as the Hub gh login. Not applied: network egress control in CI (not available without extra actions); RFC-3161 timestamp.

## Deviation 1 (23:05 Nov 22, Europe/Prague; before any decryption or TEST output)

Vault run 45075285003 (materialise-test, dispatched by Oliver) failed at the handoff fetch. `handoff.py` checks provenance by looking up the producing run 41765002631, and that run record is no longer in the GitHub Actions history. Nothing was decrypted. The once-only guard counts successful runs only, so our one look is intact.

Fix (vault PR #2, branch `testmode-d090-fix`, merged by Oliver): both vault workflows now download `test_cases.age` and `sample_summary.json` from the release `test-sample-41765002631`. Provenance is checked by the pinned hashes in `pins/handoff_pins.json` (ciphertext and summary, plus the plaintext hash, `cases_sha256` and n=735 after decryption), instead of by run id. The live assets matched the pins on 22 Nov. Arms, cases, scorer, generation config and analysis are unchanged. Sonnet check: `audit/consult/d090_fix_sonnet_20261122.md` (APPROVE_WITH_CHANGES; all changes applied).
