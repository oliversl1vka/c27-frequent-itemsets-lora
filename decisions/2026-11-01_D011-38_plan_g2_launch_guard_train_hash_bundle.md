# D011-38 — Plan-G2 launch guard (Opus BEFORE_MARKER #1), TRAIN hash bundle + shared canon, plan-ordering resolution

Date: 2026-11-01 (CET). Decided by Research under Oliver's standing order; executed by the executor (builds by Composer `composer-2.5`, reviewed and amended by the executor). No GPU, no marker, nothing pushed.

## 1. Launch guard (Opus BEFORE_MARKER #1)
New `src/h1render/plan_g2_gate.py::require_plan_g2()` — fails closed (any exception → refuse), CLI exit 0/2. Order of checks:
1. `manifests/plan_g2_pins.json` (kind `C27_PLAN_G2_PINS`): g2_consensus sha `9836d71c…a8ba8d`, Hub marker `8b497471…6c4f`, XCANARY `2893149e…2b69`, cosign pub sha + cosign binary sha (placeholders `REPLACE_*` → refuse), `required_zero_checks` (11 names).
2. `~/c27_ops/g2/g2_consensus.py` sha == pin; marker, XCANARY_RESULT.json, G2_CONSENSUS_PASS present; marker/XCANARY sha == pins; `check_consensus(rundir, det, ver, fsha, code_dir, rundir) is True`.
3. `~/c27_data/plan_g2/g2g3_report.json`: kind C27_G2G3_REPORT, mode pretrain, pass true, every must-be-zero count an int == 0, every pinned required check present with must_be_zero true.
4. `receipt.json` (kind C27_G2_RECEIPT, scope G2, marker/xcanary/report sha/c27_sha bound) + `receipt.sig` verified by the pinned cosign binary against `cosign.pub` (sha pinned): `verify-blob --key --signature --insecure-ignore-tlog=true`.
5. `train_hashes.jsonl.gz` sha == report `inputs_sha256.train_hashes`; header kind; header marker sha == pinned Hub marker and header c27_sha == report `producer_c27_sha` (executor addition); footer `n_lines` matches.
6. Optional `gate_dir` → `h1render_gate.require_gate` (H1-render PASS).
7. Optional `data_path` → every `case_sha256` of TRAIN data ∈ bundle `rs` set.

Callers: `hub/train_real.py` (after the existing H1-render gate/data binding; gate_dir + data), `src/pstack/base_eval.py` (real-cases branch; gate_dir), `src/h1render/train_render.py` (after H1-render gate), `src/h1render/h1render_gate.py::run_gate` (before writing H1RENDER_GATE_PASS), `hub/launch_train_real.sh`, `hub/run_pcad_v4.sh`, `hub/run_pcad_v5.sh` (CLI before any GPU step). Executor fix: `h1render_gate.py` lacked `import importlib.util` (default hook would have crashed → fail closed but unusable).
Not guarded: untracked `hub/run_pcad.sh` (cannot be committed under standing rule); base_eval `--synthetic` mode (no real data); vLLM serve-only launchers.

## 2. TRAIN hash bundle + shared canon
- `src/g2/g2g3_canon.py` (CANON_VERSION `c27-g2g3-canon-1`): one canonicalisation imported by the Hub producer AND the vault gate (vault verifies `code_sha256` of CODE_FILES against its c27 checkout). Per case: family key, case hash, label-free struct hash, render sha (`rs`), row keys, value-row keys (info only), MinHash 126 perms / LSH 42×3, J≥0.8 near-dup, C26 canon (reimplements `src/c26/sig` canon; unit-tested equal), DSLD h16 = sha256("dsld:<int>")[:16]; transaction universe key for normalised ingredient sets ≥3 items (rows ≤2 items = vocabulary).
- `src/g2/g2g3_train_hashes.py`: mirrors train_render family selection (pilot, drop_open_families, drop_products, exclusion, forced-non-TRAIN refuse, rid mismatch → STOP.json exit 3), draws j < j_max with no per-family cap → a deterministic SUPERSET of every case TRAIN render can emit; writes gzip (mtime 0) JSONL header/hold_fam/dsld_train/utx/cases/footer, mode 600, plus manifest and optional escrow (`c26_canon.json`, `dsld_purge_h16.json`). Counts and hashes only — no row text. Executor fix: `dsld_train` excludes products dropped by the G2 filter.
- Vault `g2g3_test.py` rewritten to compute TEST fields from the raw test-sample cases (run 40181879863, 735 cases) with the same canon — no test-sample re-run. Must-be-zero: shared family keys, case hashes, render sha, row keys, universe tx keys, near-dup cases, C26 matches (TEST and TRAIN), shared DSLD labels, purged DSLD (TRAIN and TEST). Info only: cross-family struct collisions, shared value-row keys, vocab rows. Executor additions: hold_fam validation/dup refusal, broader malformed-case catch, 7 more tests (19 total), C27 checkout discovery fix.

## 3. Plan-ordering conflict and resolution
D011-37's line "the marker unlocks H1-render prep + TRAIN render only" conflicts with PLAN_FINAL_v4: gate table (H1-render blocks TRAIN rendering and all real-data training), timeline "sampler → G2/G3 → H1-render + neighbour review → TRAIN rendering", and g2g3-test scheduled before training. **Resolved (supersedes that D011-37 line):**
- Marker (G2_CONSENSUS_PASS + check_consensus) unlocks **H1-render PREP only** (DEV render + neighbour packet; `h1render_prep.g2_guard`).
- Writing H1RENDER_GATE_PASS requires plan-G2 PASS (run_gate).
- TRAIN render requires H1-render PASS **and** plan-G2 PASS.
- No cycle: the TRAIN bundle is hashed pre-render from the candidate superset (no rendered text needed); train_real then binds data ⊆ bundle `rs`. This bridges Opus #11 ("bundle from the exact rendered artifact"), which is impossible before TRAIN render.

## 4. Disclosures
C26 check in g2g3 is exact case-canon only (family-level near-copy H1a already done). Value-row keys info only. G3 not covered (`g3: not_run_pretrain`). Chain tests in `tests/g2/test_chain_d011_31.py` are timing-sensitive (flaked once under load; 75/75 on rerun, also 75/75 on HEAD).

## 5. Independent review (Sonnet, one call)
Id `g2v5_sonnet_d038b_cc_20261101` (served by claude-sonnet-5-5, effort high): **AGREE_WITH_CHANGES, PUSH_READY_FOR_STEP4: NO**; ordering resolution: YES (with caveats: pretrain g2g3 is an extension of the plan's TEST-mode g2g3 + ctl 1% re-hash, and the pretrain receipt does not discharge TEST-mode G2 at G4b). Id `g2v5_sonnet_d038_cc_20261101` was burned without a model call (the consult script cd's to a temp dir and the relative prompt path failed; log shows bytes_in empty) — disclosed, not a retry.
Applied in this commit: #1 BLOCKER gate footer off-by-one (gate now counts header like producer/vault; real-producer integration test); #2 column-free value case hash `vch` → must-be-zero `shared_value_case_hashes` (CANON_VERSION bumped to `c27-g2g3-canon-2`); #8 partial: gate binds bundle header units_sha256 (pinned bacc0267…) and filter_sha256 (run's trainside_filter.json); #9 partial: train_render passes its own g2_rundir to the guard; #12: vault exits 2 on internal error, dead buffer removed; #13 partial: `gh run list --limit 1000`, key-file trap; #14: v4 refusal documented.
Open (need Research disposition before step 2): #3 exact Jaccard verification of LSH candidates; #4 capped-row transaction keys; #5 FDC/GTIN leakage keys; #6 vault-side code-sha pin; #7 canary binding to c27_sha / in-job canary; #8 ctl 1% re-hash + gate code_sha256 check; #9 pins/env overrides agent-writable; #10 C26 row-level escrow; #11 second implementation; #15 end-to-end sha fixture; #16 G3 gate; #17 chain test flake; DEV/DEV2/RESERVE not checked against TRAIN.
