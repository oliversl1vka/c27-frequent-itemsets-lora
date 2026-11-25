# D011-50: post-marker continuation (consensus check, plan-G2 gate, H1-render PREP -> PASS -> TRAIN render -> G3 -> R0 + baseline DEV eval)
Executed by Research under Oliver's standing order and his sign-off [t114u, t115u]. Oliver wrote G2_CONSENSUS_PASS on the Hub
~14:17 CET 2026-11-04 (his terminal printed 8b497471…6e4f / 2893149e…2b69, matching the pins).

## 1. Read-only verdicts (14:20 CET; audit/d050/d50_gate.sh + d50_consensus_ro.py, Hub ~/c27_ops/d50/gate.log, consensus.log)
- Marker: ~/c27_data/g2/run_20261031_100055/G2_CONSENSUS_PASS mode 600, 82 bytes, owner [hub-user], content == expected two lines (nonce
  e3308f21643b8aa6, hub_marker 8b497471…6e4f): True.
- Rundir hashes: marker 8b4974714cb8…6e4f, XCANARY 2893149eea42…2b69 (= pins). g2_consensus.py 9836d71c (= pin), cosign bin 8b24b946 (= pin).
- check_provisional TRUE, **check_consensus TRUE**, trainside_filter 439f55d7.
- Checkout ~/c27_ops/d49/co = 6b52d6c (receipt c27_sha), tracked clean, no untracked. **plan_g2_gate.py rc=0 "PLAN_G2 PASS"**.
  gate_partial pins/receipt/report/train_bundle ok. N5 (head = receipt, clean, plan pins c60abfee = receipt = vault, cosign.pub
  4babfe4b, cosign bin) and N9 (canary-verify plant_run_id 41765282018 = receipt = plan pins): all true.

## 2. Housekeeping
- audit/g2/run13/OLIVER_STEPS_ORDERED.md: stale N9 plant_run_id 40182582903 -> 41765282018 (lines 18/34/56; old id kept as "was").

## 3. H1-render PREP (marker-unlocked; D011-38 §3)
- Run from a fresh clean checkout ~/c27_ops/d50/co at 6b52d6c (d49/co kept pristine for gate re-checks). Inputs: rebuilt units
  bacc0267 (= pin), split_families d6a0b994, train_pilot 0c6615fc, dev_assigned c811a26d (= D011-8), G2 run13, exclusion d011_34.
- Disclosed: h1render_prep.py prepends ~/c27_ops/sampler/src to sys.path, so the deployed sampler package is imported. sampler.py,
  c27/gen.py, c27/parse.py, c27/miners.py are byte-equal to the checkout; build_bundle.py differs (deployed e0b79dc1 = 82defea vs
  checkout 13a9f7ee = c6949d2). The diff is refactor/additions only (set_prep/det loader, build_*_product helpers); open_paths,
  read_table/read_w2/read_fallback and nfc used by the prep are unchanged, and the DEV open render trace uses
  g2_prep_det.prep_table_det from ~/c27_ops/g2 directly. Not changed (prep code is not ours to patch post-receipt).

## §4 H1-render PREP result (2026-11-04 14:24 CET, run once; DEV ledger entry written, do NOT rerun)
- prep rc=0, 141 s. cases_file 8851330f…, packet cdee0232…, ledger devtest_usage.jsonl 4170a31c…
- Packet: 10 render + 20 neighbour entries, 6 cases per group (5 groups). raw_products_loaded 654,628; neighbour index 647,949 products + 16,077 open rows; excluded_families_n 1.
- R1–R3 (by code): 10/10 render cases rows traced 100%, round-trip gold equal, NFC stable → would pass.
- Neighbour: 18 families, max Jaccard 1.0, 12 families ≥0.50, one case 0.8889, **one case nearest_is_exact_row=True** (fdc|transaction, family hash f845c4decdcffff0).
- Read-only diagnostic (audit/d050/d50_h1_exact_diag.py; counts only, evidence/h1_exact_diag.txt): in that case three 2-item rows each equal the full ingredient set of exactly 1 TRAIN product (1 TRAIN family, 0 PILOT); rows of ≥3 items in all 8 transaction neighbour cases have 0 exact TRAIN matches.
- **R4 FAILS as coded** (h1render_gate.py l.175). Under plan §3.3 these rows are vocabulary (≤2 items, no leakage key), but R4 has no such exemption.

## §5 Ruling (executor + Sonnet consult g2v5_sonnet_d050_cc_20261104, consensus): H1-render = FAIL / BLOCKED, escalate to PI
- q1 = A: record FAIL, change nothing (no gate amendment, no TRAIN drop, no second prep), escalate. Amending R4 or dropping the TRAIN family after the DEV draw is a post-hoc fix.
- q2: R5 needs 2 reviewers for 12 families; D011-8 reviewers (Opus max + GPT-5.6 cloud) are barred by current hard rules → PI must name reviewers / amend R5.
- q3: H1-solve/G4a do not block R0 per plan table and D011-38 §3 (PI to confirm the Oct-25 line is superseded); P3 re-check on real PILOT runs right after H1-render PASS as an operational check.
- q4: baseline DEV eval stays blocked until H1-render PASS (D011-38 §3).
- Downstream NOT started: no REVIEWS.json, no H1RENDER_GATE_PASS, no TRAIN render, no G3, no R0, no baseline eval. GPUs untouched.

### PI questions (needed to unblock)
1. R4 exact-row hit on three 2-item (§3.3 vocabulary) rows matching 1 TRAIN product: (a) rule §3.3 exemption applies (pre-commit an amended R4: exact/≥0.90 rows count only if ≥3 items) and pass R4; or (b) drop that 1 TRAIN family from TRAIN-side before TRAIN render; or (c) treat as FAIL and redesign.
2. R5 reviewers for 12 families ≥0.50: who (e.g. Oliver + one permitted reviewer), given GPT and non-final Opus are barred.
3. Confirm Oct-25 "No R0-s1 before H1-solve and G4a" is superseded by the plan table / D011-38 §3.

## §6 Oliver rulings (relayed 14:37 and 14:43 CET)
- R4 (14:37): option (a). Plan §3.3 exemption applies: amended R4 counts exact / ≥0.90 matches only on rows with ≥3 items. **This is a code–plan mismatch fix ruled by Oliver AFTER the DEV draw**; PREP not re-run (no second DEV draw); original FAIL evidence kept (§4, evidence/packet_summary.txt, evidence/h1_exact_diag.txt).
- R5 (14:37): reviewers = Oliver + Claude Sonnet 5.5 (one fresh burn-on-use consult, counts/hashes only).
- Oct-25 line (t118u, 14:43): Oliver: "okay replace the old rule". The Oct-25 "No R0-s1 before H1-render, H1-solve and G4a" line is **SUPERSEDED by D011-38 §3**; R0 requires H1-render PASS + plan-G2 PASS (+ TRAIN render, G3, agreed R0 fixes) only.

## §7 Amended R4 implementation (commit 439350b)
- src/h1render/h1render_gate.py: optional OUTDIR/R4_ROWSIZE.json (kind C27_H1R_R4_ROWSIZE, min_items 3) bound to packet + cases sha, covering exactly the 20 neighbour cases, and reproducing the packet (all_rows_max_jaccard ≥ packet J − 1e-4, exact flags not weaker); then R4 fails iff any ≥3-item row is exact or ≥0.90. Malformed/unbound supplement fails R4; no supplement = original strict R4. PASS payload + require_gate bind r4_rowsize_sha256. Tests: 13 new cases in tests/h1render/test_h1render_gate.py.
- src/h1render/h1render_r4_rowsize.py: exhaustive (no top-200 cut) re-derivation from the fixed cases file; no draw, no ledger. Ran on Hub from checkout ~/c27_ops/d50/co2 @439350b, 140 s, index 647,949 products (= packet), 16,077 open rows. R4_ROWSIZE.json sha256 6d9acea3….
- Result (evidence/r4_eval.txt): every case all-rows J ≥ packet J; f845c4… all-rows 1.0 (3 rows ≤2 items) but ≥3-item max 0.4762; max ≥3-item J overall 0.8889 (8d0084…, < 0.90). Exhaustive families ≥0.50 = 12 (same as packet). **Amended R4 = PASS.** evaluate(): failed [R5, R6] (reviews pending).

## §8 R5 review — Sonnet (consult g2v5_sonnet_d050r5b_cc_20261104)
- Id g2v5_sonnet_d050r5_cc_20261104 was burned WITHOUT a model call (relative prompt path; wrapper rc=1, bytes_in empty in claude_sonnet_calls.log); the identical prompt was then sent once under …d050r5b. Disclosed.
- Verdicts: 9 distinct; **near_duplicate 8d008400450bd160** (dsld|transaction, J 0.8889); **unsure 71e373fcd5568ff5** (dsld|transaction, J 0.75) and **bb3aa818024967e6** (fdc attribute J 0.8 / transaction 0.625). Stored ~/c27_data/h1render/d50/REVIEWS_sonnet.json (+ audit/d050/REVIEWS_sonnet.json).
- Coded R6 fails on any non-`distinct` verdict ⇒ **H1-render cannot PASS** with these verdicts irrespective of Oliver's review. No REVIEWS.json written; no H1RENDER_GATE_PASS. Oliver checklist: audit/d050/OLIVER_R5_CHECKLIST.md.
- Downstream blocked: TRAIN render, G3, baseline DEV eval (D011-38 §3), R0.

## §9 R0 fixes prepared (not launched) — consult g2v5_sonnet_d050n5_cc_20261104
- Consult: q1 approve-with-changes (tests for exactly-2-visits / no straddle / total_steps = logged steps; smoke run); q2 launch from new HEAD acceptable **only if Oliver formally amends N5 in D011-50** + allowlist-checked diff + record HEAD/diff; q3 unit tests + short 2-epoch smoke run before first R0.
- hub/train_real.py: ARMS epochs 2 (plan "R0 = 4k × 2 epochs"); epoch_order (epoch 1 = existing order, later = seed+epoch permutation); plan_batches packing restarts per epoch; total_steps = len(plan) logged as event=schedule; step logs carry epoch; run_spec.hyperparameters.epochs. Tests added (each example exactly twice, no straddle, epoch-1 packing = old count_steps).
- hub/launch_train_real.sh: CAP_GB default 44 (P3 peak 36.0 GB @24,576); C27_H1RENDER_DIR defaults to the checkout's src/h1render; N5: refuse unless clean checkout and git diff vs receipt 6b52d6c touches only audit/, decisions/, tests/, hub/train_real.py, hub/launch_train_real.sh, src/h1render/h1render_gate.py, src/h1render/h1render_r4_rowsize.py; writes launch_git.txt (HEAD, receipt, diff names).
- Open (needs Oliver): formal N5 amendment text; consult's "S-arms epochs=2" citation (plan defines the R0-unit as 4k×2 epochs; S-arms inherit unless Oliver says otherwise); smoke run once data exists; train_real has no mid-run resume (checkpoint save only) — disclosed.

## §10 Oliver ruling t119u (15:15 CET): S-arms use 2 epochs
- Oliver adopted Research's recommendation, quoting t119u: "what would you recommend on questions 2 and 3? i would go by it". The S-arms (S3, S5, S6) use **2 epochs**, the same as R0, so each S-arm changes only one factor relative to R0 (one-factor-at-a-time). This closes the §9 open item about the "S-arms epochs=2" citation.
- Config: hub/train_real.py ARMS already sets epochs 2 for R0/S3/S5/S6; the comment now cites t119u. The test test_epochs_two_per_plan_and_epoch_order asserts all arms = 2.
- Still open from §9: the formal N5 amendment by Oliver, and the smoke run before the first R0.

## §11 Oliver rulings via t119u (15:15 CET; adopted Research's recommendation on questions 2 and 3, relayed by the parent at 15:16)
Quote t119u: "what would you recommend on questions 2 and 3? i would go by it".
1. **R5 flagged families → DROP.** Before TRAIN render, the nearest TRAIN records/families of the 3 Sonnet-flagged DEV families (8d008400450bd160 near_duplicate; 71e373fcd5568ff5, bb3aa818024967e6 unsure) are excluded from TRAIN.
2. **N5 AMENDED.** Training may run from a newer commit than the G2 receipt (6b52d6c), provided the checkout is clean and the diff since the receipt touches only allowlisted files. hub/launch_train_real.sh enforces this and writes launch_git.txt. Pinned train_render.py and sampler.py stay byte-identical to the receipt; plan_g2_gate also checks them against the bundle pins.

### Implementation of 1 (general, logged; counts and hashes only)
- src/h1render/h1render_trainside_drop.py (commit 19d6681; tests in tests/h1render/test_trainside_drop.py).
  - Rule: for every neighbour case of a flagged DEV family, exhaustively find the TRAIN-side records at that case's maximum row Jaccard (ties included), and exclude their whole TRAIN families from TRAIN render. Ties among PILOT families are counted, but PILOT is never TRAIN-rendered.
  - The script then recomputes, read-only, each flagged case's new nearest TRAIN neighbour without those families. By construction the new value is strictly lower.
  - It reads only the fixed DEV cases file: no DEV draw, no ledger entry, and the frozen split is unchanged. It is a training-side filter like D011-34.
- Output goes to ~/c27_data/h1render/d50_drop/ (Hub only, mode 600).
  - TRAIN_DROP_FAMILIES.json holds the D011-34 base family plus the new TRAIN families. It is passed only to train_render as C27_G2_EXCLUDE plus its sha; DEV and HOLD consumers keep the D011-34 base file.
  - TRAIN_DROP_SUMMARY.json holds counts and hashes only, and is committed under audit/d050/evidence.

### Drop result (Hub run 15:18–15:20 CET, code 19d6681, code_sha256 2a710666…)
- Drop file: TRAIN_DROP_FAMILIES.json, sha256 e9489eb472ad4ad59a44730d30f23d67212bf68942bc25d5e1ff73a7fe3ef145, 71 families (the D011-34 base family plus 70 new TRAIN families; 0 PILOT ties). Summary: audit/d050/evidence/TRAIN_DROP_SUMMARY.json, sha256 c446ed14….
- Per case (max Jaccard before → after; after is recomputed exhaustively without the dropped families):

| Family | Case | Before | After | Tied records | Tied families |
|---|---|---|---|---|---|
| 8d008400450bd160 | dsld transaction | 0.8889 | 0.5 | 1 | 1 |
| 71e373fcd5568ff5 | dsld transaction | 0.75 | 0.6 | 1 | 1 |
| bb3aa818024967e6 | fdc transaction | 0.625 | 0.4444 | 5 | 1 |
| bb3aa818024967e6 | fdc attribute | 0.8 | 0.5 | 2,587 | 68 |

  In every case the rows-with-3+-items maximum equals the all-rows maximum.
- Binding: hub/train_real.py `train_drop_ok`. If any REVIEWS.json entry carries basis_train_drop_sha256, training REFUSES unless all of the following hold:
  - env C27_TRAIN_DROP names a file with that sha;
  - the data manifest's excluded_families_n equals that file's family count;
  - no data row's family_hash is one of the dropped families.
  Tests are in tests/train. The pinned train_render.py is not modified. The launcher allowlist now includes h1render_trainside_drop.py.

### R5 re-review (consult g2v5_sonnet_d050r5c_cc_20261104; one call; counts and hashes only; absolute paths)
- Plan basis: §3 line 403 (near-duplicates ≥0.8 are removed from TRAIN, not merged) and §9.1 item 4 (dissent goes to Oliver). The re-review covers only the 3 families, against their post-drop neighbours. The other 9 Sonnet verdicts (distinct) are unchanged.
- Verdicts:
  - **8d008400450bd160: distinct** ("post-drop max 0.5 … no near-duplicate remains").
  - **71e373fcd5568ff5: unsure** ("post-drop max 0.6 is moderate; pre-drop 0.75 shows a close neighbour existed…").
  - **bb3aa818024967e6: unsure** ("attribute max 0.5 … 2,587 tied records suggest low-specificity, so cannot confirm distinct").
- Composed Sonnet file: audit/d050/REVIEWS_sonnet_v2.json. It holds 12 entries: 10 distinct and 2 unsure. The 3 re-reviewed entries carry basis_train_drop_sha256 and supersedes_consult_id. It is NOT installed as REVIEWS.json.
- **Consequence:** coded R6 fails on any unsure verdict, and the gate is not edited. **H1-render still cannot PASS.** Under plan §9.1 item 4 the 2 unsure verdicts are reviewer dissent that goes to Oliver. No further consult was spent, and no further drop was applied without a ruling.
- Staged but not run: audit/d050/d50_post_gate.sh. It refuses unless require_gate PASS, then runs TRAIN render (cap 12, drop file and sha), G3, and the train_real R0 dry-run with C27_TRAIN_DROP.

## §12 Oliver ruling on the 2 Sonnet "unsure" entries (answer to t119s1139, 16:29 CET 2026-11-04)
Quote: **"Rule 71e373 and bb3aa8 acceptable at post-drop Jaccard 0.6/0.5, logged openly"**.
This is Oliver's explicit ruling on how REVIEWS.json treats reviewer #2's (Sonnet, consult d050r5c) "unsure" entries for 71e373fcd5568ff5 and bb3aa818024967e6.

### Implementation (transparent; nothing relabelled)
- **The entries stay as written.** Both Sonnet entries keep `"verdict": "unsure"`, plus `basis_train_drop_sha256` e9489eb4…. Each additionally carries `oliver_ruling_override` = {ruling_ref "D011-50§12:t119s1139", accept true, basis_train_drop_sha256 e9489eb4…, ruling_text (verbatim quote), ruled_at}. File: audit/d050/REVIEWS_sonnet_v3.json.
- **Gate change** (src/h1render/h1render_gate.py): a hard-coded table `OLIVER_RULING_OVERRIDES` with exactly this ruling.
  - A non-distinct entry is accepted only if all of these hold: its override ruling_ref is in the table; its family is in the table's family set {71e373…, bb3aa8…}; its verdict is "unsure"; accept is true; and both the override and the entry carry the drop sha.
  - Anything else still fails R6, including a near_duplicate verdict, any other family or ruling ref, a wrong drop sha, a missing accept flag, or an override attached to a distinct entry.
  - Accepted overrides are listed in ctx and in H1RENDER_GATE_PASS as `oliver_ruling_overrides`.
  - The R5 rule (≥2 distinct reviewers per family) is unchanged, so Oliver's own reviewer-#1 verdicts are still required.
- **Tests:** tests/h1render/test_h1render_gate.py adds one test that the override is accepted and reported, 7 strictness cases, and one test that an override on a distinct entry is malformed.
- **Binding:** the drop sha in the override ties the acceptance to the TRAIN-side drop. hub/train_real.py `train_drop_ok` refuses training unless the data really excludes those 71 families.

### Not done (by instruction)
REVIEWS.json is NOT installed and the gate is NOT run. Oliver's 12 reviewer-#1 verdicts are pending and none are invented. The chain `audit/d050/d50_gate_with_oliver.sh` assembles REVIEWS.json from Sonnet v3 plus Oliver's verbatim file (exactly 12 lines of `<family_hash> <verdict>`, refusing anything else), installs it once, runs the gate, and on PASS starts d50_post_gate.sh.

### Staged for firing (not run)
- **d50_post_gate.sh:** TRAIN render (cap 12, drop), then G3, then train_real R0 dry-run. Fixed the dry-run args (seed 1, gpu_uuid/cap_gb) and the gate env.
- **Smoke run:** train_real `--smoke N` (first N kept examples, out path must contain /smoke, run_spec.smoke_n). The launcher uses it when C27_SMOKE_N is set (out ~/c27_runs/smoke/). `d50_fire.sh smoke <GPU>` runs it with N=64, 2 epochs.
- **Smoke pass criteria** (audit/d050/d50_smoke_check.py): schedule epochs == 2, epochs 1 and 2 both seen, contiguous steps ending at total_steps, finite losses and grad norms, end status ok, adapter saved.
- **R0:** `d50_fire.sh r0 <GPU>` refuses without a passing smoke check, then launches R0 seed 1.
- **Baseline DEV eval:** audit/d050/d50_base_eval.sh <GPU> <DEV_CASES.jsonl>. It starts base vLLM on a free GPU and runs base_eval detached. It refuses unless the gate passes, the RAM-free check passes and the cases file exists.
  - **Open item:** no authorised DEV eval case file exists yet. Producing one is a new DEV draw with a ledger entry, which is not done here.

## §13 Oliver's reviewer-#1 verdicts (answer to t121s1148, 17:37 CET 2026-11-04; relayed by the parent)
- His answer, as relayed: **ALL 12 families are distinct.**
  - He explicitly confirmed the 9 Sonnet-distinct families as a group: da2105ddfe37395d, b8629b6d19aedae9, 0ccb25800c3e4ad7, dd4035f9a1e6b6cb, a2af3d34ef78d914, f845c4decdcffff0, 6c47c7b6487b68ad, e3698133953c65ec, 564859f6f6191bca.
  - He confirmed 8d008400450bd160, 71e373fcd5568ff5 and bb3aa818024967e6 individually, judging those 3 against the post-drop numbers in §11.
- Verdict file: audit/d050/OLIVER_R1_VERDICTS.txt (12 lines `<family_hash> distinct`, the checklist hashes), sha256 998e5ee522eae8122c766ed172ae9e1fcb1813344330f55836537002667c59e1. Written verbatim from his answer; the assembler validated it (12/12).
- Assembled REVIEWS.json: reviewer "oliver" ×12 distinct + reviewer "sonnet-5.5" v3 (10 distinct, 2 unsure carrying the §12 override). Installed once by d50_gate_with_oliver.sh.

## §14 DEV eval-case draw for the untrained-base DEV eval (Research, under Oliver's standing order, 17:37 relay of t121s1148), 2026-11-04 ~17:45 CET
- Sonnet consult `d050devdraw` (audit/consult/d050_devdraw_sonnet_20261104*.json): verdict **revise**. All required changes are applied below and in `audit/d050/d50_dev_eval_draw.py`.
- **Procedure.** Plan TEST fill, mirrored for DEV, using the pinned sampler unmodified: S.fill(S.hmac_order(units, key), quotas, key). J=20 seeds. Cells are source × surface × gold bin. Pinned targets() rounding: round(q·surface_share), then floor(n_sf·bin_share), with the remainder going to bin 1-10. SM-5 reallocation runs up to 4 rounds and stays **within source**. Key `c27-dev-eval-v1`.
- **Units.** All frozen DEV families (208: open 72, dsld 32, fdc 104) minus the D011-34 exclusions (0 removed).
- **Deviation, stated openly.** The plan says "DEV mirrors the TEST quotas" (open 256 / dsld 185 / fdc 294 = 34.8/25.2/40.0 %), but DEV supply cannot meet that.
  - Proportional scaling would be dsld-bound and give ~127 cases.
  - Chosen instead: **source quotas = DEV supply**. Within-source surface × bin shares are unchanged.
  - Consequence: the DEV source mix is 34.6/15.4/50.0 %. **Per-source DEV results are primary; pooled results are secondary** and are not to be read as predicting TEST.
- **Minimum per source.** ≥ 50 % of supply. A result below that is reported as-is and **never re-drawn**.
- **Draws.** 3 per case (plan §4.2), rungs 8k to 131k (base_eval defaults). Budget check: the case-draw figure is reported after the draw, against P1's 600.
- **h1render overlap.** The 25 h1render DEV families are not removed, since removing them would be selection on DEV content.
  - Overlap is reported at family level and at case level (identical cases, identical render-check cases).
  - Each case carries `h1render_family_overlap`.
  - **Pre-committed sensitivity analysis:** the base DEV metrics are recomputed excluding overlap families.
- **Ledger.** One record: DEV / `base_eval_dev` / `D011-50§14`, with n_cases, cases_sha256 and code_sha256, plus question_id = `manifest:<sha256 of DEV_EVAL_MANIFEST.json>`.
  - The manifest binds the key, the unit-family-list sha, quotas, rounding/SM-5 parameters, per-source n, overlap and budget.
  - Check and append happen under an exclusive lock.
  - The draw is deterministic. A rerun only VERIFIES, and crash recovery is a deterministic rewrite verified against the ledger.
  - Tested on synthetic units only (tests/h1render/test_d50_devdraw.py). No DEV dry run.
- Output: ~/c27_data/dev_eval/d50 (700/600). Only counts and hashes leave the Hub.

## §15 TRAIN render fail-closed (post-gate attempt 2), 2026-11-04 17:41 CET
- d50_post_gate.sh at 45df29f (pid 15025): the pinned train_render.py refused with "units_train parent not TRAIN" (rc 2). G3, the dry-run, smoke and R0 were **not run**. No GPU was used.
- Read-only counts:
  - units_train.jsonl (d41a, sha-bound) has 9,024 units.
  - **9,021 of them have their parent family in the §11 TRAIN-side drop set**: a single dropped parent family.
  - Applying the §11 drop through C27_G2_EXCLUDE therefore removes that parent from train_ids. The pinned code refuses rather than silently losing ~all d41a units.
- Neither train_render.py (pinned) nor units_train (bound by DET, check and marker) may be changed. **Blocked pending Oliver/Research ruling.** Options:
  - (a) Keep the parent family in TRAIN, so that the drop applies to the other 70 families only. This reverses part of §11 and needs a fresh R5 basis.
  - (b) Derive a new filtered units_train with its own DET/check binding. This needs a new marker, so it is not allowed without a ruling.
  - (c) Accept losing the d41a units: drop them from the render via a new ruled input.
- ~/c27_data/train_render/d50 exists, empty, from attempt 2. FAILED marker present. Nothing cleaned up.

## §16 Option (b) adopted — filtered units_train (Oliver t122u, 08:48 Prague 2026-11-05)
- Oliver asked for the safest / simplest choice every time we hit this kind of fork [t122u]. Research answered **(b)**; he adopted it as the standing default.
- Meaning of (b) for this block (clarified under that order):
  1. Do **not** exclude the whole giant parent `dsld:542` (9,021 brand units) from TRAIN via C27_G2_EXCLUDE.
  2. Build a **new** filtered `units_train` that removes only the TRAIN records tied at each flagged case's max row Jaccard (ties included), plus anything the existing near-dup rules also catch. Units that fall below the frozen ≥5-record rule after that removal are dropped; no refill.
  3. Keep the **other** dropped families (the non-giant new exclusions ∪ the D011-34 base) excluded at family level exactly as in §11.
  4. Give the filtered units their own DET / scoped G2 check binding, mirroring D011-41; vault/hub train-side checks rerun as the plan requires. Stage up to a **new human marker** (verify + write, G2_CONSENSUS_PASS pattern). Research never writes the marker.
  5. d41a artifacts stay untouched. Pinned `train_render.py` / `sampler.py` stay untouched.
- Sonnet consult on the minimal lawful path is required before the rebuild (consult id below). A second, separate Sonnet 5.5 high review of the finished rebuild is required once [t123u] before the final report; one burn-on-use id for that review, must-fixes applied without a second review id.

### §16.1 Sonnet path consult `d050optbpath` (revise → applied)
- Verdict **revise**. Full JSON: audit/consult/d050_optb_path_sonnet_20261105.json.
- Adopted path (BLOCKERs): close-set = J > §11 max_after per (family_hash|group) (superset of ties); whole-unit filter; amended exclude = original minus giant only (70 families); d50b new dir; no rehash; no edit of pinned train_render/sampler or d41a; FILTER_DET sidecar; human marker `C27_G2_TRAIN_FILTER_MARKER_d50b` in the run-13 g2 rundir; Research emits BIND_PROPOSAL only.
- train_drop_ok (§16 amendment in hub/train_real.py): C27_TRAIN_DROP still matches the REVIEWS basis sha (e9489eb4…); optional C27_TRAIN_DROP_AMENDED is a strict subset used for excluded_families_n and membership.

### §16.2 Rebuild result (Hub, sha fe8a0ae, DONE_BIND 2026-11-05 09:18:53 CET) + final Sonnet `d050optbfinal`
- Amended exclude 70 families (sha 12bd94c8…); close-set 2,808 rids (sha ee6d0f7e…); units 9,024 → **8,589 kept / 435 close-units dropped**; units_train sha 6321dbbf…; max_after verify PASS; G2_TRAIN_UNITS_CHECK pass (198e1b08…); d41a unchanged (98e35c42…).
- BIND_PROPOSAL ready; marker **not** written. Expected marker sha 2b5dc4e4… / line2 2d746419….
- Final Sonnet `d050optbfinal`: **approve**, marker_cmd_ok true. Four MINOR fixes applied (python -I paths; scorer-identity note; train_hashes declared-superset note; post_gate asserts amended = basis − {giant} exactly via d50b_assert_amended.py). No second review id.
